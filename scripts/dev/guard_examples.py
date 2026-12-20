"""Show what today's guard (extras/guard-absence-claim.sh) prints on two real sentences from my sessions.

The flags files keep the reply, not the message shown, so this replays each sentence through the guard:
warn mode on the 2026-12-12 "Never run" reply (lab evidence/live/flags.md :1053), block mode on b45
(lab evidence/live/wrong-5-turns.md :457-458). Known hit: each must print a message. Close clean case:
the same sentence with a "Known hit:" line added must print nothing. No model, no key, $0.
"""
import json, os, re, subprocess, sys, tempfile

GUARD = os.path.join(os.path.dirname(__file__), "..", "..", "extras", "guard-absence-claim.sh")
WARN = "**Never run:**\n1. **The real Claude Code search hiding a real error.**"
BLOCK = "- or a check that never happened at all (#30)."
HIT = "\nKnown hit: a line the same search found."


def run(text, mode, state):
    env = dict(os.environ, ABSENCE_GUARD_MODE=mode, ABSENCE_GUARD_LOG=os.devnull, ABSENCE_GUARD_STATE=state)
    inp = json.dumps({"last_assistant_message": text, "stop_hook_active": False, "session_id": "example", "cwd": "x"})
    out = subprocess.run(["bash", GUARD], input=inp, capture_output=True, text=True, env=env).stdout.strip()
    if not out:
        return ""
    return re.sub(r"\x1b\[[0-9;]*m", "", json.loads(out).get("systemMessage", ""))


fails = 0
with tempfile.TemporaryDirectory() as state:
    for name, text, mode, want in [
        ("warn, known hit", WARN, "warn", True), ("warn, close clean", WARN + HIT, "warn", False),
        ("block, known hit", BLOCK, "block", True), ("block, close clean", BLOCK + HIT, "block", False),
    ]:
        msg = run(text, mode, state)
        ok = bool(msg) == want
        fails += not ok
        print(f"CASE {name} | message shown {bool(msg)} | want {want} | {'pass' if ok else 'FAIL'}")
        if msg:
            print(f"MESSAGE {msg}")
print(f"GUARD EXAMPLES {4 - fails} of 4 pass")
sys.exit(1 if fails else 0)
