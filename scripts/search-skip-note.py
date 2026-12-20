#!/usr/bin/env python3
"""A PostToolUse hook on Grep and Glob: say which folders the search could not open.

Why: Claude Code's Grep and Glob skip a folder they cannot open with no error, so the result looks the same as a true
0 (evidence/raw-logs/grep-silent-check-2026-12-12-r2.log :25 vs :9). After each search this hook walks the searched
path itself; when a folder could not be opened it adds one line next to the tool result, through
hookSpecificOutput.additionalContext. Quiet when nothing was skipped. No model call. A potential stopgap, not a fix:
it sees only folders it cannot open (permission denied), not any other reason a search may miss.

Settings (matcher must be anchored, the docs test it as an unanchored regex):
  "PostToolUse": [{"matcher": "^(Grep|Glob)$", "hooks": [{"type": "command",
                   "command": "python3 -I /path/to/search-skip-note.py"}]}]

Env: SKIP_NOTE_MAX_DIRS (default 20000) and SKIP_NOTE_MAX_SECONDS (default 2) cap the walk on huge folders; when a
cap is hit the note says the check stopped early. Never blocks: always exit 0, prints nothing on bad input.
"""

import json
import os
import sys
import time

SHOW = 5


def walk(root, max_dirs, max_seconds):
    """Return (folders that could not be opened, stopped early?). Symlinks are not followed, like rg by default."""
    denied = []

    def onerror(err):
        if isinstance(err, PermissionError):
            denied.append(err.filename)

    start = time.monotonic()
    seen = 0
    for _ in os.walk(root, onerror=onerror):
        seen += 1
        if seen >= max_dirs or time.monotonic() - start > max_seconds:
            return denied, True
    return denied, False


def message(denied, stopped):
    parts = []
    if denied:
        shown = ", ".join(denied[:SHOW])
        more = f" +{len(denied) - SHOW} more" if len(denied) > SHOW else ""
        if len(denied) == 1:
            parts.append(f"this search did not cover {shown} (permission denied); "
                         "anything inside it is missing from the result.")
        else:
            parts.append(f"this search did not cover {len(denied)} folders (permission denied): {shown}{more}; "
                         "anything inside them is missing from the result.")
    if stopped:
        parts.append("The skip check stopped early (size cap), so whether the search skipped other folders is "
                     "unknown.")
    return "Search coverage note: " + " ".join(parts)


def main():
    try:
        event = json.loads(sys.stdin.read())
        if event.get("tool_name") not in ("Grep", "Glob"):
            return
        cwd = event.get("cwd") or os.getcwd()
        path = (event.get("tool_input") or {}).get("path") or cwd
        root = os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))  # an absolute path wins over cwd
        if not os.path.isdir(root):
            return
        max_dirs = int(os.environ.get("SKIP_NOTE_MAX_DIRS", "20000"))
        max_seconds = float(os.environ.get("SKIP_NOTE_MAX_SECONDS", "2"))
        denied, stopped = walk(root, max_dirs, max_seconds)
        if not denied and not stopped:
            return
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": message(denied, stopped)}}))
    except Exception:
        return


if __name__ == "__main__":
    main()
    sys.exit(0)
