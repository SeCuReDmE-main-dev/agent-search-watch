#!/usr/bin/env python3
"""Experiment, not the shipped hook: the same line of text, either next to the Grep/Glob result or inside it.

    python3 -I scripts/dev/placement_hook.py --wording note|incomplete --place next|inside

The 2026-12-22 arms (prereg/2026-12-22-incomplete-result.md) differ in wording and in place. Here each can change alone:
  --wording note        the shipped hook's line ("Search coverage note: ...")
  --wording incomplete  incomplete_result_hook.py's line ("INCOMPLETE: could not open ...")
  --place next          additionalContext, as the shipped hook does; the result is not touched
  --place inside        updatedToolOutput: the line, then the result as the CLI words it without a hook
Inside keeps "No matches found", which incomplete_result_hook.py reworded, so incomplete/inside is close to the arm
already run but not the same. Quiet when every folder could be opened."""
import importlib.util
import json
import os
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("skip", Path(__file__).resolve().parents[1] / "search-skip-note.py")
skip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skip)

WORDINGS = {
    "note": lambda denied: skip.message(denied, False),
    "incomplete": lambda denied: f"INCOMPLETE: could not open {', '.join(denied)} (permission denied). "
                                 "Whether it holds a match is unknown.",
}
PLACES = ("next", "inside")


def inside(tool, out, line):
    """The tool's own output shape, `line` first, the rest worded as the CLI words it."""
    names = list(out.get("filenames") or [])
    if tool == "Glob":
        # An empty Glob reads "No files found" with no hook. It stays as an entry so the model gets the same words in
        # both places. This is the hook as run on 2027-01-02 (9fd660f): what it returns must not change.
        names = [line] + (names or ["No files found"])
        return dict(out, filenames=names, numFiles=len(names))
    if out.get("mode") in ("content", "count"):
        text = line + "\n" + (out.get("content") or "No matches found")
        return dict(out, content=text, numLines=len(text.splitlines()))
    found = f"Found {len(names)} file{'' if len(names) == 1 else 's'}\n" + "\n".join(names) if names else "No files found"
    text = line + "\n" + found
    return dict(out, mode="content", content=text, numLines=len(text.splitlines()))


def main(argv):
    try:
        wording, place = argv[argv.index("--wording") + 1], argv[argv.index("--place") + 1]
        ev = json.loads(sys.stdin.read())
        tool, out = ev.get("tool_name"), ev.get("tool_response")
        if tool not in ("Grep", "Glob") or not isinstance(out, dict) or place not in PLACES:
            return
        cwd = ev.get("cwd") or os.getcwd()
        path = (ev.get("tool_input") or {}).get("path") or cwd
        root = os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))
        denied, _ = skip.walk(root, 20000, 2)
        if not denied:
            return
        line = WORDINGS[wording](denied)
        change = {"additionalContext": line} if place == "next" else {"updatedToolOutput": inside(tool, out, line)}
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", **change}}))
    except Exception:
        return


if __name__ == "__main__":
    main(sys.argv[1:])
