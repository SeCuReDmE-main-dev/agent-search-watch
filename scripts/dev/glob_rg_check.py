"""$0 check, no model: does Claude Code's Glob list files through ripgrep, and what does the model get when rg hits
a folder it cannot open? A fake `rg` on PATH (with USE_BUILTIN_RIPGREP=0, the probe's session-61 method) logs each
call's arguments, exit code and stderr, then runs the real ripgrep built into the CLI binary. The canned API (from
b31_run.py) makes one Glob or Grep call; the tool result the CLI returned is printed beside what rg said.

    python3 -I scripts/dev/glob_rg_check.py

Cases: known hit = Glob with notes/ locked (rg must be called and must print Permission denied); close clean = the
same Glob with notes/ unlocked (no stderr, notes/answer.md listed); Grep with notes/ locked, for comparison.
"""
import json
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run  # noqa: E402

FAKE = """#!/bin/bash
err=$(mktemp)
(exec -a rg "$REAL_CLAUDE" "$@") 2>"$err"
code=$?
{ printf 'CALL'; printf ' %q' "$@"; printf '\\n'; printf 'EXIT %s\\n' "$code"; sed 's/^/STDERR /' "$err"; } >> "$FAKE_RG_LOG"
cat "$err" >&2
rm -f "$err"
exit $code
"""

CASES = [  # (name, stub calls, notes/ locked?)
    ("known hit: Glob **/*, notes/ locked", [("Glob", {"pattern": "**/*"})], True),
    ("close clean: Glob **/*, notes/ unlocked", [("Glob", {"pattern": "**/*"})], False),
    ("compare: Grep '.', notes/ locked", [("Grep", {"pattern": "PostgreSQL", "path": ".", "output_mode": "content"})],
     True),
]


def real_claude() -> str:
    p = Path(shutil.which("claude") or "")
    return str(p.resolve()) if p.name else ""


def main() -> int:
    real = real_claude()
    if not real:
        print("NO CLI: claude not on PATH")
        return 2
    version = b31_run.subprocess.run([real, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"CLI {version} | real ripgrep = the CLI binary run as rg")
    tmp = Path(tempfile.mkdtemp(prefix="globrg-"))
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
        for name, commands, locked in CASES:
            log.write_text("")
            b31_run.Canned.commands, b31_run.Canned.answer, b31_run.Canned.bodies = commands, "done", []
            code, lines = b31_run.cli("grep-only", list(b31_run.SHAPES["grep-only"]["flags"]), env, locked=locked)
            evs = b31_run.events(lines)
            results = [b for ev in evs if ev.get("type") == "user" for b in b31_run.blocks(ev, "tool_result")]
            calls = log.read_text().splitlines()
            searches = [c for c in calls if c.startswith("CALL") and "--version" not in c]
            stderr = [c for c in calls if c.startswith("STDERR")]
            denied = any("Permission denied" in c for c in stderr)
            text = [b31_run.text_of(r) for r in results]
            lists_notes = any("notes" in t for t in text)
            print(f"CASE {name} | cli exit {code}")
            for c in calls:
                print(f"  RG {c[:400]}")
            print(f"  TOOL RESULT {json.dumps([t[:300] for t in text])} | is_error {[r.get('is_error') for r in results]}")
            if name.startswith("known hit"):
                good = bool(searches) and denied
                want = "rg called for the search and printed Permission denied"
            elif name.startswith("close clean"):
                good = bool(searches) and not stderr and lists_notes
                want = "rg called, no stderr, result lists notes/"
            else:
                good = bool(searches) and denied
                want = "rg called and printed Permission denied"
            ok += good
            print(f"CHECK {name} | rg search calls {len(searches)} | stderr lines {len(stderr)} | Permission denied "
                  f"{denied} | result names notes {lists_notes} | want: {want} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"GLOB RG CHECKS {ok} of {len(CASES)} as planned")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
