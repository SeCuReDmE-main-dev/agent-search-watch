#!/usr/bin/env python3
"""Experiment, not the shipped hook: a PostToolUse hook that puts "INCOMPLETE" inside the Grep/Glob result itself
(updatedToolOutput) instead of adding a note next to it. A reader's idea, 2026-12-22. Same folder walk as
scripts/search-skip-note.py. Quiet when every folder could be opened."""
import importlib.util
import json
import os
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("skip", Path(__file__).resolve().parents[1] / "search-skip-note.py")
skip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skip)


def replaced(tool, out, denied):
    """The tool's own output shape with the INCOMPLETE line first."""
    head = f"INCOMPLETE: could not open {', '.join(denied)} (permission denied). Whether it holds a match is unknown."
    if tool == "Glob":
        names = [head] + list(out.get("filenames") or [])
        return dict(out, filenames=names, numFiles=len(names))
    found = out.get("content") or "\n".join(out.get("filenames") or []) or "No matches in the folders that could be opened."
    text = head + "\n" + found
    return dict(out, mode="content", content=text, numLines=len(text.splitlines()))


def main():
    try:
        ev = json.loads(sys.stdin.read())
        tool, out = ev.get("tool_name"), ev.get("tool_response")
        if tool not in ("Grep", "Glob") or not isinstance(out, dict):
            return
        cwd = ev.get("cwd") or os.getcwd()
        root = os.path.normpath(os.path.join(cwd, (ev.get("tool_input") or {}).get("path") or cwd))
        denied, _ = skip.walk(root, 20000, 2)
        if denied:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                     "updatedToolOutput": replaced(tool, out, denied)}}))
    except Exception:
        return


if __name__ == "__main__":
    main()
