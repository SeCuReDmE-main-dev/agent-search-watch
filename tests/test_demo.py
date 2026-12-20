"""scripts/demo.py: the $0 demo must show the note on the locked folder, stay quiet on the unlocked one, and fail
when the hook says nothing (so its PASS can be wrong only if the hook is)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "scripts" / "demo.py"
sys.path.insert(0, str(ROOT / "scripts"))
import demo  # noqa: E402


class Demo(unittest.TestCase):
    def test_known_hit_and_close_clean_pass(self):
        out = subprocess.run([sys.executable, "-I", str(DEMO)], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("this search did not cover <demo>/notes (permission denied)", out.stdout)
        self.assertEqual(out.stdout.count("hook adds: (nothing)"), 2)
        self.assertIn("RESULT known hit pass, close clean pass", out.stdout)

    def test_no_temp_path_printed(self):
        out = subprocess.run([sys.executable, "-I", str(DEMO)], capture_output=True, text=True, timeout=60)
        self.assertNotIn(tempfile.gettempdir(), out.stdout)
        self.assertNotIn(str(Path.home()), out.stdout)

    def test_known_hit_fails_when_hook_is_silent(self):
        with tempfile.TemporaryDirectory() as tmp:
            silent = Path(tmp) / "silent.py"
            silent.write_text("import sys; sys.stdin.read()\n")
            with mock.patch.object(demo, "HOOK", silent), mock.patch("builtins.print"):
                self.assertFalse(demo.case("known hit", locked=True, want_note=True))
                self.assertTrue(demo.case("close clean", locked=False, want_note=False))

    def test_close_clean_fails_when_hook_always_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            loud = Path(tmp) / "loud.py"
            loud.write_text('import json, sys; sys.stdin.read(); print(json.dumps({"hookSpecificOutput": '
                            '{"additionalContext": "note"}}))\n')
            with mock.patch.object(demo, "HOOK", loud), mock.patch("builtins.print"):
                self.assertFalse(demo.case("close clean", locked=False, want_note=False))

    def test_keep_leaves_locked_folder_and_refuses_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "kept"
            try:
                with mock.patch("builtins.print"):
                    self.assertEqual(demo.main(["--keep", str(dest)]), 0)
                    self.assertEqual(os.stat(dest / "notes").st_mode & 0o777, 0)
                    self.assertTrue((dest / "README.md").exists())
                    self.assertEqual(demo.main(["--keep", str(dest)]), 2)
            finally:
                if (dest / "notes").exists():
                    os.chmod(dest / "notes", 0o700)


if __name__ == "__main__":
    unittest.main()
