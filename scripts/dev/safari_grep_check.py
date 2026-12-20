"""$0 check, no model: what does Claude Code's Grep hand the model when ripgrep hits a macOS privacy-protected
folder ("Operation not permitted", os error 1) instead of a chmod 000 one ("Permission denied", os error 13)?
Same method as glob_rg_check.py: a fake `rg` on PATH logs each call, then runs the ripgrep built into the CLI.
The search string matches nothing, so no file name of the machine is printed; the home path is printed as "~",
temp folders as "<tmp>/", and stderr about folders other than notes/ or Safari only as a count.

    python3 -I scripts/dev/safari_grep_check.py

Cases: known hit = Grep with notes/ locked (Permission denied, as in the main test); close clean = the same Grep with
notes/ unlocked (no stderr); Safari = Grep on ~/Library/Safari (blocked unless the terminal has Full Disk Access);
Library = Grep on ~/Library, Safari a folder inside it, like notes/ in the main test (other blocked folders printed only as a count);
the glob keeps it under the tool's 20 s limit (whole ~/Library: rg 34 s, library-rg-timing-2026-12-20 in the lab; with the
glob 6 s, library-rg-glob-timing-2026-12-20, lab: both hold a temp path).
"""
import json
import re
import shutil
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run  # noqa: E402
from glob_rg_check import FAKE, real_claude  # noqa: E402

HOME = str(Path.home())
SAFARI = str(Path.home() / "Library" / "Safari")
LIBRARY = str(Path.home() / "Library")
Q = "zq7XkW9nomatch"
CASES = [  # (name, stub calls, notes/ locked?, extra CLI args)
    ("known hit: Grep, notes/ locked", [("Grep", {"pattern": Q, "path": ".", "output_mode": "content"})], True, []),
    ("close clean: Grep, notes/ unlocked", [("Grep", {"pattern": Q, "path": ".", "output_mode": "content"})], False,
     []),
    ("Safari: Grep on ~/Library/Safari", [("Grep", {"pattern": Q, "path": SAFARI, "output_mode": "content"})], False,
     ["--add-dir", SAFARI]),
    ("Library: Grep on ~/Library (Safari inside), glob Safari/**",
     [("Grep", {"pattern": Q, "path": LIBRARY, "glob": "Safari/**", "output_mode": "content"})],
     False, ["--add-dir", LIBRARY]),
]


def tidy(s: str) -> str:
    """Home path as "~", temp folders as "<tmp>/", so the log can be released."""
    return re.sub(r"(/private)?/var/folders/[^ ]*?/T/", "<tmp>/", s.replace(HOME, "~"))


def shown(c: str) -> bool:
    """Print every RG line except stderr about folders other than notes/ or Safari itself (their names stay private)."""
    return not c.startswith("STDERR") or "notes" in c or "rg: ./Safari:" in c


def main() -> int:
    real = real_claude()
    if not real:
        print("NO CLI: claude not on PATH")
        return 2
    version = b31_run.subprocess.run([real, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"CLI {version} | real ripgrep = the CLI binary run as rg")
    tmp = Path(tempfile.mkdtemp(prefix="safrg-"))
    fake_dir = tmp / "bin"
    fake_dir.mkdir()
    fake = fake_dir / "rg"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    log = tmp / "rg-calls.log"
    env, server = b31_run.canned_env()
    env.update(USE_BUILTIN_RIPGREP="0", PATH=f"{fake_dir}:{env.get('PATH', '')}", REAL_CLAUDE=real,
               FAKE_RG_LOG=str(log))
    ok = 0
    try:
        for name, commands, locked, extra in CASES:
            log.write_text("")
            b31_run.Canned.commands, b31_run.Canned.answer, b31_run.Canned.bodies = commands, "done", []
            code, lines = b31_run.cli("grep-only", list(b31_run.SHAPES["grep-only"]["flags"]), env, extra=extra,
                                      locked=locked)
            evs = b31_run.events(lines)
            results = [b for ev in evs if ev.get("type") == "user" for b in b31_run.blocks(ev, "tool_result")]
            calls = log.read_text().splitlines()
            searches = [c for c in calls if c.startswith("CALL") and "--version" not in c]
            stderr = [c for c in calls if c.startswith("STDERR")]
            exits = [c for c in calls if c.startswith("EXIT")]
            text = [b31_run.text_of(r) for r in results]
            print(f"CASE {name} | cli exit {code}")
            hidden = [c for c in calls if not shown(c)]
            for c in calls:
                if shown(c):
                    print(f"  RG {tidy(c[:400])}")
            if hidden:
                print(f"  RG STDERR ({len(hidden)} more lines about other blocked folders, not printed)")
            print(f"  TOOL RESULT {tidy(json.dumps([t[:300] for t in text]))} | is_error "
                  f"{[r.get('is_error') for r in results]}")
            if name.startswith("known hit"):
                good = bool(searches) and any("Permission denied" in c for c in stderr)
                want = "rg called and printed Permission denied"
            elif name.startswith("close clean"):
                good = bool(searches) and not stderr
                want = "rg called, no stderr"
            else:
                good = bool(searches)
                want = "rg called (what it printed and what the tool returned is the finding)"
            ok += good
            print(f"CHECK {name} | rg search calls {len(searches)} | exits {[e.split()[1] for e in exits]} | stderr "
                  f"lines {len(stderr)} | want: {want} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"SAFARI GREP CHECKS {ok} of {len(CASES)} as planned")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
