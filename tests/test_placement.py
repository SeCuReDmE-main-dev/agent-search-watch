"""scripts/dev/placement_hook.py and placement_look.py: one line of text, next to the result or inside it. Offline."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DEV = Path(__file__).resolve().parents[1] / "scripts" / "dev"
FILES = {"mode": "files_with_matches", "numFiles": 2, "filenames": ["a.md", "b.md"]}
EMPTY = {"mode": "files_with_matches", "numFiles": 0, "filenames": []}
CONTENT = {"mode": "content", "numFiles": 0, "filenames": [], "content": "a.md:1:x", "numLines": 1}
COUNT = {"mode": "count", "numFiles": 1, "filenames": [], "content": "a.md:1", "numMatches": 1}
GLOB = {"filenames": ["a.md"], "numFiles": 1, "truncated": False}


@unittest.skipIf(os.name != "nt" and os.geteuid() == 0, "chmod 000 does not lock a folder for root")
class Placement(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp()
        self.locked = os.path.join(self.repo, "notes")
        os.mkdir(self.locked)
        self.lock(True)

    def lock(self, on):
        if os.name == "nt":  # chmod does not lock on Windows. RD: only the data, so it can be undone
            who = os.environ["USERNAME"]
            subprocess.run(["icacls", self.locked, *(("/deny", f"{who}:(RD)") if on else ("/remove:d", who))],
                           check=on, capture_output=True)
        else:
            os.chmod(self.locked, 0 if on else 0o700)

    def tearDown(self):
        self.lock(False)
        shutil.rmtree(self.repo)

    def run_hook(self, script, *args, tool="Grep", out=EMPTY):
        ev = {"tool_name": tool, "tool_input": {"pattern": "x"}, "cwd": self.repo, "tool_response": out}
        p = subprocess.run([sys.executable, "-I", str(script), *args], input=json.dumps(ev), capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stderr), (0, ""))
        return json.loads(p.stdout)["hookSpecificOutput"] if p.stdout.strip() else None

    def cell(self, wording, place, **kw):
        return self.run_hook(DEV / "placement_hook.py", "--wording", wording, "--place", place, **kw)

    def test_same_text_in_both_places(self):
        for wording in ("note", "incomplete"):
            with self.subTest(wording=wording):
                line = self.cell(wording, "next")["additionalContext"]
                self.assertEqual(self.cell(wording, "inside")["updatedToolOutput"]["content"].split("\n")[0], line)
                self.assertIn(self.locked, line)

    def test_each_place_changes_one_thing(self):
        self.assertNotIn("updatedToolOutput", self.cell("note", "next"))
        self.assertNotIn("additionalContext", self.cell("note", "inside"))

    def test_wordings_are_the_two_already_run(self):
        shipped = self.run_hook(DEV.parent / "search-skip-note.py")["additionalContext"]
        self.assertEqual(self.cell("note", "next")["additionalContext"], shipped)
        old = self.run_hook(DEV / "incomplete_result_hook.py")["updatedToolOutput"]["content"].split("\n")[0]
        self.assertEqual(self.cell("incomplete", "next")["additionalContext"], old)

    def test_result_after_the_line_is_the_original(self):
        for tool, out, want in (("Grep", FILES, "Found 2 files\na.md\nb.md"), ("Grep", EMPTY, "No files found"),
                                ("Grep", CONTENT, "a.md:1:x"), ("Grep", dict(CONTENT, content=""), "No matches found"),
                                ("Grep", COUNT, "a.md:1")):
            with self.subTest(out=out):
                got = self.cell("note", "inside", tool=tool, out=out)["updatedToolOutput"]
                self.assertEqual(got["content"].split("\n", 1)[1], want)
        self.assertEqual(self.cell("note", "inside", tool="Glob", out=GLOB)["updatedToolOutput"]["filenames"][1:], ["a.md"])

    def test_nothing_locked_or_bad_arguments_is_quiet(self):
        self.assertIsNone(self.cell("note", "somewhere"))
        self.assertIsNone(self.cell("typo", "next"))
        self.lock(False)
        for place in ("next", "inside"):
            self.assertIsNone(self.cell("note", place))

    def test_no_arguments_only_prints_the_plan(self):
        env = dict(os.environ, ANTHROPIC_API_KEY="made-up", PATH="/nonexistent")  # a started run would need claude
        p = subprocess.run([sys.executable, "-I", str(DEV / "placement_look.py")], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.count("CELL "), 8)
        self.assertIn("nothing started", p.stdout)
        self.assertNotIn("made-up", p.stdout)

    def test_paid_needs_a_whole_cell(self):
        p = subprocess.run([sys.executable, "-I", str(DEV / "placement_look.py"), "paid", "--wording", "note"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


class LookResults(unittest.TestCase):
    """placement_look.results(): which request of the CLI the check reads. No CLI, no network."""

    def results_of(self, bodies):
        sys.path.insert(0, str(DEV))
        import placement_look as look

        class Server:
            def shutdown(self):
                pass

        def cli(shape, flags, env, locked=True):
            look.b.Canned.bodies = list(bodies)

        with mock.patch.object(look.b, "canned_env", lambda: ({}, Server())), mock.patch.object(look.b, "cli", cli):
            return look.results([], True)

    def test_reads_the_request_that_carries_the_tool_results(self):
        result = {"type": "tool_result", "tool_use_id": "toolu_stub0", "content": "No matches found"}
        full = json.dumps({"messages": [{"role": "user", "content": "q"}, {"role": "user", "content": [result]}]})
        side = json.dumps({"messages": [{"role": "user", "content": "a side request, no tool result"}]})
        for bodies in ([full], [full, side], [side, full, side]):
            with self.subTest(requests=len(bodies)):
                self.assertEqual(self.results_of(bodies), (["No matches found"], full))

    def test_no_request_or_no_tool_result_says_so(self):
        side = json.dumps({"messages": [{"role": "user", "content": "a side request, no tool result"}]})
        for bodies, said in (([], "no request"), ([side], "no tool result"), ([side, "not json"], "no tool result")):
            with self.subTest(requests=len(bodies)):
                with self.assertRaises(SystemExit) as stop:
                    self.results_of(bodies)
                self.assertIn(said, str(stop.exception))


if __name__ == "__main__":
    unittest.main()
