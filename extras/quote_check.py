#!/usr/bin/env python3
"""Is the Known hit quote of a reply really in a tool result of the same turn? Called by guard-absence-claim.sh.

    python3 quote_check.py TRANSCRIPT < reply

The quote: on each line with "Known hit:", the text in backticks or double quotes after it, else the whole rest of
the line; a piece of 6 characters or more after whitespace is collapsed and the ends trimmed, split at "..." or "…".
The turn: tool results since the last prompt in TRANSCRIPT (main thread only), where an interrupt row or a message
that arrives right after a tool result does not start a new turn (as in would_fire.py).

Prints one line and exits: 0 "found: <piece>" (one piece of one quote is in a tool result), 1 "missing: <piece>"
(no piece is; the first is named), 3 "cannot check: <why>" (no transcript, no quote line).
"""
import json
import re
import sys

INTERRUPT = "[Request interrupted by user"


def norm(text):
    return " ".join(text.split())


def pieces(reply):
    out = []
    for m in re.finditer(r"known hit:(.*)", reply, re.I):
        rest = m.group(1)
        spans = re.findall(r"`([^`]+)`|\"([^\"]+)\"|“([^”]+)”", rest)
        texts = [next(g for g in s if g) for s in spans] or [rest]
        for t in texts:
            for p in re.split(r"\.\.\.|…", t):
                p = norm(p).strip(" .,;:")
                if len(p) >= 6:
                    out.append(p)
    return out


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def turn_results(path):
    results, last = [], None
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("isSidechain") or row.get("type") not in ("user", "assistant"):
                continue
            content = (row.get("message") or {}).get("content")
            blocks = [{"type": "text", "text": content}] if isinstance(content, str) else \
                [b for b in content or [] if isinstance(b, dict)]
            kinds = [b.get("type") for b in blocks]
            if row["type"] == "user" and not row.get("isMeta") and blocks and all(k == "text" for k in kinds):
                if not all(b.get("text", "").startswith(INTERRUPT) for b in blocks) and last not in ("tool_use",
                                                                                                      "tool_result"):
                    results = []
            for b in blocks:
                if b.get("type") == "tool_result":
                    results.append(norm(text_of(b.get("content"))))
            if kinds:
                last = kinds[-1]
    return results


def main(argv):
    reply = sys.stdin.read()
    ps = pieces(reply)
    if not ps:
        print("cannot check: no quote of 6 characters or more after Known hit:")
        return 3
    try:
        results = turn_results(argv[0])
    except (IndexError, OSError) as e:
        print(f"cannot check: no transcript ({type(e).__name__})")
        return 3
    for p in ps:
        if any(p in r for r in results):
            print(f"found: {p}")
            return 0
    print(f"missing: {ps[0]}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
