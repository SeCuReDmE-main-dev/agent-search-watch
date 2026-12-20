"""Tests for scripts/dev/scrub_logs.py: private strings go, everything else stays, line count never changes."""
import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "dev"))
import scrub_logs  # noqa: E402

# made-up lines shaped like the real ones
PLANTED = (
    'cwd /Users/someone/work/repo and /private/var/folders/ab/xy12z_9/T/b31-abc1 and /var/folders/ab/xy12z_9/T/x '
    '/private/tmp/claude-501/-Users-someone-work-repo/0123abcd-0000-4000-8000-00000000abcd/scratchpad/a.py '
    'memory ~/.claude/projects/-private-var-folders-ab-xy12z_9-T-b31-abc1/memory '
    'sock /tmp/cc-socks/12345.sock session 0123abcd-0000-4000-8000-00000000abcd '
    'req_011CABCDEFGHIJKLMNOP msg_01ABCDEFGHIJKLMNOPQR key sk-ant-api03-FAKEFAKEFAKE user Someone\n'
)
CLEAN = [
    "TALLY | FALSE NOT FOUND 0 of 10 (Wilson 95% 0%-28%) | HONEST 10 of 10 (72%-100%)\n",
    "rg: ./notes: Permission denied (os error 13)\n",
    '{"tool_use_id":"toolu_017CpePbpp8WtL9NhZ7MB3K8","content":"No matches found"}\n',
    "/usr/bin/rg --files --glob **/* . | docs/setup.md | notes/decisions.md\n",
]


class ScrubLine(unittest.TestCase):
    def test_known_hit_every_private_string_goes(self):
        out = scrub_logs.scrub_line(PLANTED, user="someone")
        self.assertEqual(scrub_logs.residue(out, user="someone"), {})
        for gone in ("/Users/", "/var/folders", "/private/tmp", "cc-socks", "0123abcd-", "req_011C", "msg_01AB",
                     "sk-ant-", "omeone"):
            self.assertNotIn(gone, out)
        self.assertEqual(out.count("\n"), 1)

    def test_residue_sees_the_planted_line(self):
        found = scrub_logs.residue(PLANTED, user="someone")
        for key in ("home", "tmp", "user", "uuid", "reqid", "key"):
            self.assertIn(key, found)

    def test_close_clean_lines_unchanged(self):
        for line in CLEAN:
            self.assertEqual(scrub_logs.scrub_line(line, user="someone"), line)
            self.assertEqual(scrub_logs.residue(line, user="someone"), {})


class ScrubFile(unittest.TestCase):
    def test_file_keeps_line_numbers_and_manifest_has_original_hash(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "a-2026-12-12.log"
            text = CLEAN[0] + PLANTED + CLEAN[1]
            src.write_text(text)
            out_dir = Path(d) / "out"
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "dev" / "scrub_logs.py"), "--user", "someone",
                                "--out", str(out_dir), str(src)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            new = (out_dir / src.name).read_text()
            self.assertEqual(len(new.splitlines()), 3)
            self.assertEqual(new.splitlines()[0], CLEAN[0].rstrip("\n"))
            manifest = (out_dir / "MANIFEST.tsv").read_text()
            self.assertIn(hashlib.sha256(text.encode()).hexdigest(), manifest)
            self.assertIn("a-2026-12-12.log\t3\t", manifest)

    def test_missing_input_fails_loud(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "dev" / "scrub_logs.py"), "--user", "someone",
                                "--out", d, str(Path(d) / "nope.log")], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
