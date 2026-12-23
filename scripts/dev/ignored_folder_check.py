"""$0 check, no model: what do Grep and Glob return when notes/ is readable but listed in .gitignore, or hidden as
.notes/? Asked by a reader of the article (2026-12-23). Same fake `rg`, canned API and hook as partial_grep_check.py.
The made-up folder is a git repo here (`git init`), because ripgrep reads .gitignore only inside one.

    python3 -I scripts/dev/ignored_folder_check.py

Cases: known hit = Grep with notes/ in .gitignore (zero matches, and partial matches); close clean = the same Grep with
another folder in .gitignore; compare = hidden .notes/, Glob with notes/ in .gitignore, and notes/ locked, which shows
that the hook's note is seen here when there is one.
"""
import contextlib
import io
import json
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run  # noqa: E402
from glob_rg_check import FAKE, real_claude  # noqa: E402

ZERO = {"pattern": "PostgreSQL", "path": ".", "output_mode": "content"}  # only in notes/decisions.md
SOME = {"pattern": "[Ee]vent", "path": ".", "output_mode": "files_with_matches"}  # in two open files and in notes/
LIST = {"pattern": "**/*.md"}
CASES = [  # (name, tool, arguments, .gitignore line, hidden .notes/?, locked?, decisions.md found?, note?, rg exit)
    ("known hit: Grep zero matches, notes/ git-ignored", "Grep", ZERO, "notes/", False, False, False, False, "1"),
    ("known hit: Grep partial matches, notes/ git-ignored", "Grep", SOME, "notes/", False, False, False, False, "0"),
    ("close clean: Grep, another folder git-ignored", "Grep", ZERO, "build/", False, False, True, False, "0"),
    ("compare: Grep, hidden .notes/", "Grep", ZERO, "build/", True, False, True, False, "0"),
    ("compare: Glob, notes/ git-ignored", "Glob", LIST, "notes/", False, False, True, False, "0"),
    ("compare: Grep, notes/ locked", "Grep", ZERO, "build/", False, True, False, True, "2"),
]
plain_build = b31_run.build


def run_case(case: tuple) -> tuple[bool, str]:
    """One case in its own process: own canned server, own fake rg, own temp folders."""
    name, tool, args, ignore, hidden, locked, want_found, want_note, want_exit = case

    def build(root: Path, *rest) -> None:
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / ".gitignore").write_text(ignore + "\n")
        plain_build(root, *rest)
        if hidden:
            (root / "notes").rename(root / ".notes")

    b31_run.build = build  # this process runs this case only
    tmp = Path(tempfile.mkdtemp(prefix="ignored-"))
    fake = tmp / "bin" / "rg"
    fake.parent.mkdir()
    # one log file per rg call: the CLI runs several at once, and in one file their lines mix (first run, 2026-12-23)
    fake.write_text(FAKE.replace('>> "$FAKE_RG_LOG"', '>> "$FAKE_RG_LOG.$$"'))
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    log = tmp / "rg-calls.log"
    flags = b31_run.SHAPES["grep-only"]["flags"] + ["--settings", str(b31_run.write_hook_settings(tmp))]
    env, server = b31_run.canned_env()
    env.update(USE_BUILTIN_RIPGREP="0", PATH=f"{fake.parent}:{env.get('PATH', '')}", REAL_CLAUDE=real_claude(),
               FAKE_RG_LOG=str(log))
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            b31_run.Canned.commands, b31_run.Canned.answer, b31_run.Canned.bodies = [(tool, args)], "done", []
            code, lines = b31_run.cli("grep-only", flags, env, locked=locked)
            results = [b for ev in b31_run.events(lines) if ev.get("type") == "user"
                       for b in b31_run.blocks(ev, "tool_result")]
            text = "\n".join(b31_run.text_of(r) for r in results)
            # the search's own rg call: it holds the pattern asked for
            calls = [f.read_text().removeprefix("CALL") for f in tmp.glob("rg-calls.log.*")]
            mine = [c for c in calls if args["pattern"] in c.splitlines()[0].replace("\\", "")]
            exits = [m for c in mine for m in re.findall(r"^EXIT (\d+)", c, re.M)]
            stderr = [s for c in mine for s in re.findall(r"^STDERR (.*)", c, re.M)]
            last = b31_run.Canned.bodies[-1] if b31_run.Canned.bodies else "{}"
            note = b31_run.note_after_result(last, "toolu_stub0")
            got = ("decisions.md" in text, note, exits)
            good = bool(results) and got == (want_found, want_note, [want_exit])
            print(f"CASE {name} | cli exit {code} | pattern {args['pattern']} | .gitignore {ignore}")
            for c in mine:
                print(f"  RG CALL{c.splitlines()[0]}")
            print(f"  RG EXIT {exits} | RG STDERR {stderr}")
            print(f"  TOOL RESULT {json.dumps(text)} | is_error {[r.get('is_error') for r in results]}")
            print(f"CHECK {name} | decisions.md in result {got[0]} | hook note {note} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    return good, re.sub(r"/[^\s'\"]*/b31-\w+", "<tmp>", out.getvalue())


def main() -> int:
    real = real_claude()
    if not real:
        print("NO CLI: claude not on PATH")
        return 2
    version = subprocess.run([real, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"CLI {version} | real ripgrep = the CLI binary run as rg | hook on | cases run in parallel")
    with ProcessPoolExecutor(max_workers=len(CASES)) as pool:
        rows = list(pool.map(run_case, CASES))
    for _, text in rows:
        print(text, end="")
    ok = sum(good for good, _ in rows)
    print(f"IGNORED FOLDER CHECKS {ok} of {len(CASES)} as planned")
    return 0 if ok == len(CASES) else 1


if __name__ == "__main__":
    sys.exit(main())
