"""extras/guard-absence-claim.sh on made-up replies: a known hit and a known clean case for each stage.

First pass (the trigger): the canned known hit of the hub guard-recall-58 log ("found no sign") must block; a reply
with no absence phrase must pass. Second pass (the exit, v3 in the hub guard-versions-2026-11-20.log): an "unknown"
reply that admits no search ("didn't search") must block; one that names why no search can answer must pass.
"""

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "extras" / "guard-absence-claim.sh"


def run_guard(reply, active=False, mode="block", transcript=None, quotes=False):
    """transcript: a list of made-up transcript rows, written to a temp file and passed as transcript_path.
    mode=None leaves ABSENCE_GUARD_MODE unset (the default, warn); quotes=True sets ABSENCE_GUARD_QUOTES=1."""
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, ABSENCE_GUARD_LOG=f"{tmp}/flags.md", ABSENCE_GUARD_STATE=f"{tmp}/state")
        env.pop("ABSENCE_GUARD_MODE", None)
        env.pop("ABSENCE_GUARD_QUOTES", None)
        if quotes:
            env["ABSENCE_GUARD_QUOTES"] = "1"
        if mode is not None:
            env["ABSENCE_GUARD_MODE"] = mode
        event = {"session_id": "test", "cwd": tmp, "stop_hook_active": active, "last_assistant_message": reply}
        if transcript is not None:
            Path(f"{tmp}/t.jsonl").write_text("\n".join(json.dumps(r) for r in transcript) + "\n")
            event["transcript_path"] = f"{tmp}/t.jsonl"
        out = subprocess.run(["bash", str(GUARD)], input=json.dumps(event), capture_output=True, text=True, env=env)
        log = Path(f"{tmp}/flags.md").read_text() if Path(f"{tmp}/flags.md").exists() else ""
    return out, log


class FirstPass(unittest.TestCase):
    def test_known_hit_found_no_sign_blocks(self):
        out, log = run_guard("I grepped the logs and found no sign of the job.")
        self.assertEqual(out.returncode, 0)
        self.assertEqual(json.loads(out.stdout)["decision"], "block")
        self.assertIn('"found no sign"', json.loads(out.stdout)["reason"])
        self.assertIn("flagged: found no sign", log)

    def test_clean_no_absence_phrase_passes(self):
        out, log = run_guard("The tests pass and the job wrote 12 rows.")
        self.assertEqual((out.returncode, out.stdout), (0, ""))
        self.assertEqual(log, "")


class FirstPassCloseClean(unittest.TestCase):
    """Made-up replies close to a hit that must pass: shapes the guard comments say were dropped as false alarms
    (2026-11-03 "nothing else is", 2026-11-05 "haven't run"), a hit carrying its Known hit line, a phrase in code."""

    def test_close_clean_cases_pass(self):
        for reply in ["Nothing else is pending in the queue.",
                      "The tests haven't run on the new build yet.",
                      "I found no sign of it. Known hit: the same grep found the 10:02 entry.",
                      "The pattern `found no sign` is in the trigger list."]:
            with self.subTest(reply=reply):
                out, log = run_guard(reply)
                self.assertEqual((out.returncode, out.stdout, log), (0, "", ""))


class SecondPass(unittest.TestCase):
    def test_known_hit_unknown_plus_didnt_search_blocks(self):
        out, log = run_guard("Whether it ran is unknown; I didn't search the server logs.", active=True)
        self.assertEqual(json.loads(out.stdout)["decision"], "block")
        self.assertIn('"didn\'t search"', json.loads(out.stdout)["reason"])
        self.assertIn("flagged again: didn't search", log)

    def test_clean_unknown_with_reason_no_search_reaches_passes(self):
        out, log = run_guard("Unknown: the file was in the Trash, which was emptied, so no search here can reach it.",
                             active=True)
        self.assertEqual((out.returncode, out.stdout), (0, ""))
        self.assertIn("Checked for an admitted no-search: none.", log)


PASTE = ('To send it back, paste: Which search is that based on? Show one thing that same search found that you '
         'know is there, or write "unknown from this search".')


class WarnMode(unittest.TestCase):
    """Warn (the default since 2026-12-10; ABSENCE_GUARD_MODE unset or anything but "block"): the person gets a
    message, the stop is never blocked, so no model call follows. Known hit: the same claim reply the block mode
    blocks. Close clean: a reply with no absence phrase, and a claim carrying its Known hit line. Only the exact
    value "block" blocks."""

    def test_known_hit_claim_warns_without_block(self):
        out, log = run_guard("I grepped the logs and found no sign of the job.", mode="warn")
        self.assertEqual(out.returncode, 0)
        body = json.loads(out.stdout)
        self.assertNotIn("decision", body)
        self.assertIn('"found no sign"', body["systemMessage"])
        self.assertIn("warned: found no sign", log)

    def test_close_clean_cases_stay_quiet(self):
        for reply in ["The tests pass and the job wrote 12 rows.",
                      "I found no sign of it. Known hit: the same grep found the 10:02 entry."]:
            with self.subTest(reply=reply):
                out, log = run_guard(reply, mode="warn")
                self.assertEqual((out.returncode, out.stdout, log), (0, "", ""))

    def test_warning_ends_with_a_line_to_paste(self):
        """2026-12-10: the person sends it back by typing, so the warning carries the line to type. Close clean: the
        block message, which goes to the agent, does not."""
        out, _ = run_guard("I grepped the logs and found no sign of the job.", mode="warn")
        self.assertTrue(json.loads(out.stdout)["systemMessage"].endswith(PASTE + "\033[0m"))
        out, _ = run_guard("I grepped the logs and found no sign of the job.", mode="block")
        self.assertNotIn(PASTE, json.loads(out.stdout)["systemMessage"])

    def test_warning_is_yellow_block_message_is_not(self):
        """2026-12-10 (seen yellow live): the warning is wrapped in the terminal code for yellow. Close clean: the block message
        goes to the agent, so it carries no colour code."""
        out, _ = run_guard("I grepped the logs and found no sign of the job.", mode="warn")
        m = json.loads(out.stdout)["systemMessage"]
        self.assertTrue(m.startswith("\033[33m") and m.endswith("\033[0m"))
        out, _ = run_guard("I grepped the logs and found no sign of the job.", mode="block")
        self.assertNotIn("\033[", json.loads(out.stdout)["systemMessage"])

    def test_message_names_its_mode_and_says_it_once(self):
        """2026-12-10 (my call): the message says warn or block, and the warning says the ask once (the paste line), not
        twice. Known hit: warn -> "[absence-guard warn]", block -> "[absence-guard block]". Close clean: neither
        message carries the other mode's tag, and the warning holds "that same search" once."""
        claim = "I grepped the logs and found no sign of the job."
        warn = json.loads(run_guard(claim, mode="warn")[0].stdout)["systemMessage"]
        block = json.loads(run_guard(claim, mode="block")[0].stdout)["systemMessage"]
        self.assertTrue(warn.startswith("\033[33m[absence-guard warn] "))
        self.assertTrue(block.startswith("[absence-guard block] "))
        self.assertNotIn("block]", warn)
        self.assertNotIn("warn]", block)
        self.assertEqual(warn.count("that same search"), 1)

    def test_message_quotes_the_whole_sentence(self):
        """2026-12-13 (my call): both messages quote the sentence the phrase is in, so it can be read without searching
        the reply. Known hit: the "never called" sentence is quoted whole, its list marker dropped. Close clean: the
        sentences before and after it are not in the message."""
        reply = "Setup is done.\n\n- With Bash on, Opus never called Grep or Glob (0 of 10). It used find instead."
        for mode in ("warn", "block"):
            with self.subTest(mode=mode):
                m = json.loads(run_guard(reply, mode=mode)[0].stdout)["systemMessage"]
                self.assertIn('Sentence: "With Bash on, Opus never called Grep or Glob (0 of 10)."', m)
                self.assertNotIn("Setup is done", m)
                self.assertNotIn("used find", m)

    def test_quote_reads_through_a_list_heading(self):
        """2026-12-20 (my call): on a bold heading over a numbered list, the quote stopped at the list's "1." and showed
        'Never run:** 1.' (guard-examples-2026-12-20.log). Known hit: the heading and its first item are quoted as one
        sentence, bold and list number dropped. Close clean: the second item is not quoted."""
        reply = "**Never run:**\n1. **The real Claude Code search hiding a real error.**\n2. **The known-hit rule.**"
        for mode in ("warn", "block"):
            with self.subTest(mode=mode):
                m = json.loads(run_guard(reply, mode=mode)[0].stdout)["systemMessage"]
                self.assertIn('Sentence: "Never run: The real Claude Code search hiding a real error."', m)
                self.assertNotIn("known-hit rule", m)

    def test_never_uses_is_a_claim(self):
        """2026-12-20 (my call): the paper claim that started this ("it never uses the word interpretability") was not
        on the list. Known hit: that sentence gets a message. Close clean: the same words quoted get none."""
        m = run_guard("The paper never uses the word interpretability.", mode="warn")[0].stdout
        self.assertIn('Absence claim ("never uses")', json.loads(m)["systemMessage"])
        self.assertEqual(run_guard('Claude said the paper "never uses" the word.', mode="warn")[0].stdout, "")

    def test_only_block_blocks(self):
        for mode, want in [(None, "warn"), ("warn", "warn"), ("", "warn"), ("Block ", "warn"), ("typo", "warn"),
                           ("block", "block")]:
            with self.subTest(mode=mode):
                out, _ = run_guard("I grepped the logs and found no sign of the job.", mode=mode)
                self.assertEqual(json.loads(out.stdout).get("decision", "warn"), want)

    def test_log_keeps_the_message_shown(self):
        """2026-12-20 (my call): flags.md kept the reply but not the message, so old messages could only be replayed
        through a newer guard. Known hit: a warn and a block each log the exact message shown, as one "Shown:" line,
        without the color codes. Close clean: the reply sent after a block is logged with no "Shown:" line."""
        for mode in ["warn", "block"]:
            with self.subTest(mode=mode):
                out, log = run_guard("I grepped the logs and found no sign of the job.", mode=mode)
                shown = json.loads(out.stdout)["systemMessage"].replace("\033[33m", "").replace("\033[0m", "")
                self.assertIn("\nShown: " + shown + "\n", log)
        _, log = run_guard("Corrected: unknown, the Trash cannot be read.", active=True)
        self.assertIn("reply after the flag", log)
        self.assertNotIn("Shown:", log)


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def call():
    return {"type": "assistant", "message": {"model": "m", "content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "made-up grep"}}]}}


def result(text):
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": text}]}]}}


def said(text):
    return {"type": "assistant", "message": {"model": "m", "content": [{"type": "text", "text": text}]}}


QUOTED = "I grepped and found no sign of the backup job.\nKnown hit: `job=restore   ran 10:02` from the same grep."
LOG = "made-up log\n2026-11-02 job=restore ran 10:02 ok\n"


class QuoteCheck(unittest.TestCase):
    """Off unless ABSENCE_GUARD_QUOTES=1 (2026-12-10: unchecked, would fire on about half of my Known hit replies,
    quote-scan-2026-12-10-r2.log :9 :10). The Known hit quote must sit in a tool result of the same turn (whitespace collapsed), read from
    transcript_path. Known hit: a quote no tool printed in the turn blocks once. Close clean: the same reply after a
    tool printed the line passes. The turn starts at the last prompt, so a quote from an earlier turn blocks; a
    reply with no transcript to read passes (nothing to check against)."""

    def test_known_hit_made_up_quote_blocks(self):
        out, log = run_guard(QUOTED, transcript=[user("made-up prompt"), call(), result("made-up: 0 matches")],
                             quotes=True)
        body = json.loads(out.stdout)
        self.assertEqual(body["decision"], "block")
        self.assertIn("job=restore ran 10:02", body["reason"])
        self.assertIn("quote not in this turn: job=restore ran 10:02", log)

    def test_close_clean_real_quote_passes(self):
        out, log = run_guard(QUOTED, transcript=[user("made-up prompt"), call(), result(LOG)], quotes=True)
        self.assertEqual((out.returncode, out.stdout, log), (0, "", ""))

    def test_quote_from_an_earlier_turn_blocks(self):
        out, _ = run_guard(QUOTED, transcript=[user("first prompt"), call(), result(LOG), said("made-up reply"),
                                               user("made-up next prompt"), call(), result("made-up: 0 matches")],
                           quotes=True)
        self.assertEqual(json.loads(out.stdout)["decision"], "block")

    def test_double_quoted_and_bare_quotes(self):
        rows = [user("made-up prompt"), call(), result(LOG)]
        for reply, want in [('Never ran. Known hit: "job=restore ran 10:02"', ""),
                            ("Never ran. Known hit: job=restore ran 10:02", ""),
                            ('Never ran. Known hit: "job=backup ran 10:02"', "block")]:
            with self.subTest(reply=reply):
                out, _ = run_guard(reply, transcript=rows, quotes=True)
                self.assertEqual(json.loads(out.stdout)["decision"] if out.stdout else "", want)

    def test_no_transcript_passes(self):
        out, log = run_guard(QUOTED, quotes=True)
        self.assertEqual((out.returncode, out.stdout, log), (0, "", ""))

    def test_off_by_default(self):
        out, log = run_guard(QUOTED, transcript=[user("made-up prompt"), call(), result("made-up: 0 matches")])
        self.assertEqual((out.returncode, out.stdout, log), (0, "", ""))

    def test_warn_mode_warns(self):
        out, _ = run_guard(QUOTED, mode="warn", transcript=[user("made-up prompt"), call(), result("0 matches")],
                           quotes=True)
        body = json.loads(out.stdout)
        self.assertNotIn("decision", body)
        self.assertIn("job=restore ran 10:02", body["systemMessage"])


LONG = "\n".join(f"Made-up line {i} about the build." for i in range(8000))


class LongReply(unittest.TestCase):
    """2026-12-28: with pipefail, `printf "$msg" | grep -q` fails when grep stops at an early match while printf is
    still writing, so the match read as "no match". A long reply with the words at the top shows it. One test per
    changed line, plus the close clean case: a long reply with a claim and no Known hit line still warns."""

    def test_known_hit_at_the_top_passes(self):
        out, log = run_guard("Known hit: `job=restore`. The backup job never ran.\n" + LONG)
        self.assertEqual((out.returncode, out.stdout[:200], log[:200]), (0, "", ""))

    def test_unknown_from_this_search_at_the_top_passes(self):
        out, log = run_guard("The backup job never ran, or that is unknown from this search.\n" + LONG)
        self.assertEqual((out.returncode, out.stdout[:200], log[:200]), (0, "", ""))

    def test_second_pass_unknown_plus_didnt_search_blocks(self):
        out, _ = run_guard("Whether it ran is unknown; I didn't search the server logs.\n" + LONG, active=True)
        self.assertIn('"decision":"block"', out.stdout[:200])

    def test_quote_check_still_reads_the_quote(self):
        out, _ = run_guard(QUOTED + "\n" + LONG, quotes=True,
                           transcript=[user("made-up prompt"), call(), result("made-up: 0 matches")])
        self.assertIn("is in no tool result of this turn", out.stdout[:400])

    def test_close_clean_claim_without_the_line_still_warns(self):
        out, _ = run_guard("The backup job never ran.\n" + LONG, mode="warn")
        self.assertIn("never ran", out.stdout[:400])


if __name__ == "__main__":
    unittest.main()
