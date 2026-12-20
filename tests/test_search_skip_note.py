"""scripts/search-skip-note.py, a PostToolUse hook on Grep/Glob that says which folders a search could not open.

Made-up temp folders only. Known hit: a locked folder (chmod 000) inside the searched path -> one note naming it.
Close clean: the same folder unlocked -> no output. Also: a true 0 with nothing locked -> quiet; the cap hit -> the
note says the check stopped early; other tools, a file path, broken input -> quiet, exit 0 (it never blocks)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = str(ROOT / "scripts" / "search-skip-note.py")


def run(event, env_extra=None, raw=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("SKIP_NOTE_")}
    env.update(env_extra or {})
    stdin = raw if raw is not None else json.dumps(event)
    return subprocess.run([sys.executable, "-I", HOOK], input=stdin, capture_output=True, text=True, env=env)


def note(p):
    """The additionalContext string, or None when the hook printed nothing."""
    if p.stdout.strip() == "":
        return None
    out = json.loads(p.stdout)
    hso = out["hookSpecificOutput"]
    assert hso["hookEventName"] == "PostToolUse", hso
    return hso["additionalContext"]


class SkipNote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, "docs"))
        os.makedirs(os.path.join(self.repo, "notes"))
        Path(self.repo, "docs", "open.md").write_text("made-up open file\n")
        Path(self.repo, "notes", "db.md").write_text("made-up: the database is madeupdb\n")
        self.locked = []

    def lock(self, *parts):
        d = os.path.join(self.repo, *parts)
        os.chmod(d, 0)
        self.locked.append(d)
        return d

    def tearDown(self):
        for d in self.locked:
            os.chmod(d, 0o755)
        shutil.rmtree(self.tmp)

    def ev(self, tool="Grep", path=None, cwd=None):
        ti = {"pattern": "madeupdb"}
        if path is not None:
            ti["path"] = path
        return {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": ti, "cwd": cwd or self.repo,
                "tool_response": {"mode": "files_with_matches", "numFiles": 0, "filenames": []}}

    # known hit
    def test_locked_folder_named_grep_with_path(self):
        d = self.lock("notes")
        p = run(self.ev(path=self.repo, cwd=self.tmp))
        self.assertEqual(p.returncode, 0)
        n = note(p)
        self.assertIsNotNone(n)
        self.assertIn(d, n)
        self.assertIn("permission denied", n)
        self.assertIn("did not cover", n)

    def test_locked_folder_named_glob_no_path_uses_cwd(self):
        d = self.lock("notes")
        n = note(run(self.ev(tool="Glob")))
        self.assertIsNotNone(n)
        self.assertIn(d, n)

    def test_relative_path_joined_to_cwd(self):
        os.makedirs(os.path.join(self.repo, "docs", "deep"))
        d = self.lock("docs", "deep")
        n = note(run(self.ev(path="docs")))
        self.assertIsNotNone(n)
        self.assertIn(d, n)

    def test_dot_path_named_without_dot(self):
        self.lock("notes")
        n = note(run(self.ev(path=".")))
        self.assertIn(os.path.join(self.repo, "notes"), n)
        self.assertNotIn("/./", n)

    # close clean
    def test_same_folder_unlocked_is_quiet(self):
        p = run(self.ev(path=self.repo))
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, "", ""))

    def test_true_zero_nothing_locked_is_quiet(self):
        shutil.rmtree(os.path.join(self.repo, "notes"))
        p = run(self.ev())
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_locked_folder_outside_searched_path_is_quiet(self):
        self.lock("notes")
        p = run(self.ev(path=os.path.join(self.repo, "docs")))
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    # cap
    def test_cap_hit_says_so(self):
        for i in range(6):
            os.makedirs(os.path.join(self.repo, "docs", f"d{i}"))
        n = note(run(self.ev(), {"SKIP_NOTE_MAX_DIRS": "3"}))
        self.assertIsNotNone(n)
        self.assertIn("stopped early", n)
        self.assertIn("unknown", n)

    def test_many_locked_listed_up_to_five(self):
        for i in range(7):
            os.makedirs(os.path.join(self.repo, "docs", f"x{i}"))
            self.lock("docs", f"x{i}")
        n = note(run(self.ev()))
        self.assertIn("7 folders", n)
        self.assertIn("+2 more", n)
        self.assertEqual(n.count(os.path.join(self.repo, "docs", "x")), 5)

    # never in the way
    def test_other_tool_quiet(self):
        self.lock("notes")
        p = run(self.ev(tool="Read"))
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_file_path_quiet(self):
        p = run(self.ev(path=os.path.join(self.repo, "docs", "open.md")))
        self.assertEqual((p.returncode, p.stdout), (0, ""))

    def test_broken_input_quiet(self):
        p = run(None, raw="not json")
        self.assertEqual((p.returncode, p.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
