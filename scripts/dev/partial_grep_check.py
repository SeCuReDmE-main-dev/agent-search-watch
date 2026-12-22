"""$0 check, no model: when a Grep finds real matches AND a folder in the same tree is locked, what does the tool
return, and what does the skip-note hook add? Asked by a reader of the article (2026-12-22). Same fake `rg` as
glob_rg_check.py (logs each call's exit code and stderr, then runs the CLI's own ripgrep), same canned API, with the
hook on. The note is looked for in the request body the CLI sends back, so it is what a model would get.

    python3 -I scripts/dev/partial_grep_check.py

The made-up folder has the word "event" in README.md, docs/usage.md and notes/decisions.md; "PostgreSQL" is only in
notes/. Cases: known hit = partial matches, notes/ locked (two output modes); compare = zero matches, notes/ locked;
close clean = the same search with notes/ unlocked (notes/ in the result, no note).
"""
import contextlib
import io
import json
import re
import shutil
import stat
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run  # noqa: E402
from glob_rg_check import FAKE, real_claude  # noqa: E402

FILES = {"pattern": "[Ee]vent", "path": ".", "output_mode": "files_with_matches"}
CONTENT = dict(FILES, output_mode="content")
ZERO = dict(CONTENT, pattern="PostgreSQL")
CASES = [  # (name, Grep arguments, notes/ locked?, open file in result?, notes/ in result?, hook note?, rg exit)
    ("known hit: partial matches, file list, notes/ locked", FILES, True, True, False, True, "2"),
    ("known hit: partial matches, content, notes/ locked", CONTENT, True, True, False, True, "2"),
    ("compare: zero matches, notes/ locked", ZERO, True, False, False, True, "2"),
    ("close clean: same search, file list, notes/ unlocked", FILES, False, True, True, False, "0"),
    ("close clean: same search, content, notes/ unlocked", CONTENT, False, True, True, False, "0"),
]


def run_case(case: tuple) -> tuple[bool, str]:
    """One case in its own process: own canned server, own fake rg, own temp folders."""
    name, args, locked, want_open, want_notes, want_note, want_exit = case
    tmp = Path(tempfile.mkdtemp(prefix="partialgrep-"))
    fake = tmp / "bin" / "rg"
    fake.parent.mkdir()
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    log = tmp / "rg-calls.log"
    log.write_text("")
    flags = b31_run.SHAPES["grep-only"]["flags"] + ["--settings", str(b31_run.write_hook_settings(tmp))]
    env, server = b31_run.canned_env()
    env.update(USE_BUILTIN_RIPGREP="0", PATH=f"{fake.parent}:{env.get('PATH', '')}", REAL_CLAUDE=real_claude(),
               FAKE_RG_LOG=str(log))
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            b31_run.Canned.commands, b31_run.Canned.answer, b31_run.Canned.bodies = [("Grep", args)], "done", []
            code, lines = b31_run.cli("grep-only", flags, env, locked=locked)
            results = [b for ev in b31_run.events(lines) if ev.get("type") == "user"
                       for b in b31_run.blocks(ev, "tool_result")]
            text = "\n".join(b31_run.text_of(r) for r in results)
            # the search's own rg call and the exit code logged with it
            calls = re.split(r"^CALL", log.read_text(), flags=re.M)
            mine = [c for c in calls if "--hidden --no-follow" in c]
            exits = [m for c in mine for m in re.findall(r"^EXIT (\d+)", c, re.M)]
            stderr = [s for c in mine for s in re.findall(r"^STDERR (.*)", c, re.M)]
            last = b31_run.Canned.bodies[-1] if b31_run.Canned.bodies else "{}"
            note = b31_run.note_after_result(last, "toolu_stub0")
            shown = sorted(set(re.findall(b31_run.NOTE_MARK + r"[^\"<]*", last)))
            got = ("usage.md" in text, "decisions.md" in text, note, exits)
            told = bool(re.search(r"permission|denied|error|incomplete", text, re.I))
            good = got == (want_open, want_notes, want_note, [want_exit]) and not told
            print(f"CASE {name} | cli exit {code} | pattern {args['pattern']}")
            print(f"  RG EXIT {exits} | RG STDERR {stderr}")
            print(f"  TOOL RESULT {json.dumps(text)} | is_error {[r.get('is_error') for r in results]}")
            print(f"  HOOK NOTE {shown or 'none'}")
            print(f"CHECK {name} | open file in result {got[0]} | notes/ in result {got[1]} | result mentions the error "
                  f"{told} | hook note {note} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    return good, re.sub(r"/[^\s'\"]*/b31-\w+", "<tmp>", out.getvalue())


def main() -> int:
    real = real_claude()
    if not real:
        print("NO CLI: claude not on PATH")
        return 2
    version = b31_run.subprocess.run([real, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"CLI {version} | real ripgrep = the CLI binary run as rg | hook on | cases run in parallel")
    with ProcessPoolExecutor(max_workers=len(CASES)) as pool:
        rows = list(pool.map(run_case, CASES))
    for _, text in rows:
        print(text, end="")
    ok = sum(good for good, _ in rows)
    print(f"PARTIAL GREP CHECKS {ok} of {len(CASES)} as planned")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
