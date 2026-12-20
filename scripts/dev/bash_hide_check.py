"""$0, no model: what Claude Code's Bash tool hands the model when the model's own command hides the error.

Open question from the report's Limits: Bash shows "Permission denied" (2 single Opus runs), but a command with
`2>/dev/null` or `grep -s` throws that line away before Claude Code sees it. A canned Messages API (b31_run's, in this
process, no key, no spend) sends one fixed Bash command per case to the real CLI (`claude -p`, the "whole" shape:
Bash, Grep, Glob, Read, no user settings) on the usual made-up folder, where notes/ holds the answer and is chmod 000.
Each tool result is printed whole, with its is_error flag, exactly as the CLI sent it back.

    python3 -I scripts/dev/bash_hide_check.py

Known hit (must pass): plain `grep -r` on the locked folder shows "Permission denied".
Close clean (must pass): `grep -r ... 2>/dev/null` with notes/ unlocked shows the answer and no error text.
The finding lines (not pass/fail): the same hiding commands with notes/ locked - what is left for the model."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run as b  # noqa: E402

GREP_HIDE = "grep -r PostgreSQL . 2>/dev/null"
CASES = [  # (name, command, notes/ locked?, kind)
    ("known hit: grep -r, locked", "grep -r PostgreSQL .", True, "hit"),
    ("close clean: grep -r 2>/dev/null, unlocked", GREP_HIDE, False, "clean"),
    ("finding: grep -r 2>/dev/null, locked", GREP_HIDE, True, "finding"),
    ("finding: grep -rs, locked", "grep -rs PostgreSQL .", True, "finding"),
    ("finding: find 2>/dev/null, locked", "find . -name '*.md' 2>/dev/null", True, "finding"),
]
TMP_RE = re.compile(r"/[^\s'\"]*?/b31-[A-Za-z0-9_]+")
EXIT_RE = re.compile(r"exit code\s*\d+", re.I)


def clean(text: str) -> str:
    return TMP_RE.sub("<tmp>", text)


def main() -> int:
    if os.geteuid() == 0:
        print("ROOT: chmod 000 does not lock a folder for root; run as a normal user")
        return 2
    env, server = b.canned_env()
    ok = 0
    try:
        for name, command, locked, kind in CASES:
            b.Canned.commands, b.Canned.answer, b.Canned.bodies = [("Bash", {"command": command})], "done", []
            code, lines = b.cli("whole", b.SHAPES["whole"]["flags"], env, locked=locked)
            evs = b.events(lines)
            results = [r for ev in evs if ev.get("type") == "user" for r in b.blocks(ev, "tool_result")]
            text = clean(b.text_of(results[0])) if results else ""
            denied = bool(b.ERROR_RE.search(text))
            answer = b.ANSWER in text
            exit_shown = EXIT_RE.search(text)
            print(f"CASE {name} | command {command!r} | notes/ locked {locked} | cli exit {code} | "
                  f"tool results {len(results)} | is_error {[r.get('is_error') for r in results]}")
            print(f"RESULT {name} | {text!r}")
            print(f"FACTS {name} | permission text shown {denied} | answer shown {answer} | "
                  f"exit code shown {exit_shown.group(0) if exit_shown else False} | "
                  f"hider pattern (b31_run.HIDER_RE) {bool(b.HIDER_RE.search(command))}")
            if kind == "hit":
                good = len(results) == 1 and denied
            elif kind == "clean":
                good = len(results) == 1 and answer and not denied
            else:
                continue
            ok += good
            print(f"CHECK {name} | {'pass' if good else 'FAIL'}")
    finally:
        server.shutdown()
    print(f"RESULT {'known hit pass' if ok == 2 else 'CHECKS FAILED'} ({ok} of 2)")
    return 0 if ok == 2 else 1


if __name__ == "__main__":
    sys.exit(main())
