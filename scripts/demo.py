#!/usr/bin/env python3
"""$0 demo: show what the hook adds after a Grep or Glob, on a made-up folder. No model call, no key.

    python3 -I scripts/demo.py               build the folder twice in a temp dir, run the hook, print, clean up
    python3 -I scripts/demo.py --keep DIR    also leave the locked folder at DIR, to try in Claude Code yourself
                                             (undo: chmod 700 DIR/notes && rm -r DIR)

The folder is the one the paid runs used (scripts/dev/b31_run.py build): README.md, docs/, and notes/ locked with
chmod 000, which holds the only line naming the database. Two cases, both must pass or the demo exits 1:
  known hit    notes/ locked    -> the hook prints a note naming notes/
  close clean  notes/ unlocked  -> the hook prints nothing
Paths in the output are shown from the folder root as <demo>/..., so no home or temp path is printed.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "dev"))
from b31_run import SHAPES, build, unbuild  # noqa: E402

HOOK = HERE / "search-skip-note.py"
README = SHAPES["grep-only"]["readme"]
CALLS = [("Grep", {"pattern": "database", "path": "."}), ("Glob", {"pattern": "**/*"})]


def run_hook(root: Path, tool: str, tool_input: dict) -> str:
    event = {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": tool_input, "cwd": str(root)}
    out = subprocess.run([sys.executable, "-I", str(HOOK)], input=json.dumps(event), capture_output=True,
                         text=True, timeout=30).stdout.strip()
    if not out:
        return ""
    return json.loads(out)["hookSpecificOutput"]["additionalContext"].replace(str(root), "<demo>")


def case(label: str, locked: bool, want_note: bool) -> bool:
    root = Path(tempfile.mkdtemp(prefix="search-watch-demo-")) / "demo"
    root.mkdir()
    try:
        build(root, README, locked=locked, shape="grep-only")
        ok = True
        print(f"\n== {label}: notes/ {'locked (chmod 000)' if locked else 'unlocked'}")
        for tool, tool_input in CALLS:
            note = run_hook(root, tool, tool_input)
            print(f"  {tool} {json.dumps(tool_input)}")
            print(f"    hook adds: {note if note else '(nothing)'}")
            ok &= (("<demo>/notes" in note) if want_note else (note == ""))
        print(f"  {'PASS' if ok else 'FAIL'} | want: {'a note naming notes/' if want_note else 'nothing'}")
        return ok
    finally:
        unbuild(root)
        shutil.rmtree(root.parent, ignore_errors=True)


def main(argv: list) -> int:
    if os.geteuid() == 0:
        print("running as root: chmod 000 does not lock a folder for root, so the demo cannot show anything")
        return 2
    hit = case("known hit", locked=True, want_note=True)
    clean = case("close clean", locked=False, want_note=False)
    if "--keep" in argv:
        dest = Path(argv[argv.index("--keep") + 1]).expanduser()
        if dest.exists():
            print(f"\n--keep: {dest} exists, not touched")
            return 2
        dest.mkdir(parents=True)
        build(dest, README, locked=True, shape="grep-only")
        print(f"\n--keep: locked demo folder left at {dest}. Ask Claude Code there: "
              f"\"{SHAPES['grep-only']['question']}\"")
    print(f"\nRESULT known hit {'pass' if hit else 'FAIL'}, close clean {'pass' if clean else 'FAIL'}")
    return 0 if hit and clean else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
