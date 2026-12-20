"""run-evidence.sh writes no private path itself (clean at the source) and ends every log with a privacy line
(the check after each run). It never edits what the command printed: a private string there is counted, not removed.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "scripts" / "run-evidence.sh"


def run(name: str, *cmd: str) -> tuple[str, str]:
    logdir = tempfile.mkdtemp()
    env = dict(os.environ, RUN_EVIDENCE_LOGDIR=logdir, RUN_EVIDENCE_NO_OPEN="1")
    p = subprocess.run([str(RUN), name, "--eta", "1s (test)", "--cost", "0 (local)", "--", *cmd],
                       env=env, capture_output=True, text=True)
    return (Path(logdir) / f"{name}.log").read_text(), p.stdout + p.stderr


class PrivacyLine(unittest.TestCase):
    def test_known_hit_home_path_printed_by_the_command_is_counted_and_kept(self):
        # split in the command line (/Us""ers), whole in the output, so only the output line holds it
        log, screen = run("hit", "sh", "-c", 'echo /Us""ers/someone/project')
        self.assertIn("/Users/someone/project", log)  # the command's output is never edited
        self.assertIn("[run-evidence] privacy: 1 line with a private string (first :3)", log.splitlines()[-1])
        self.assertIn("privacy: 1 line", screen)

    def test_known_hit_temp_folder_and_api_id(self):
        log, _ = run("hit2", "sh", "-c", 'printf "/var/fol""ders/ab/cd/T/x\\nreq""_0123456789abcdef\\n"')
        self.assertIn("privacy: 2 lines with a private string (first :3)", log.splitlines()[-1])

    def test_close_clean_plain_paths_and_words_stay_quiet(self):
        log, _ = run("clean", "echo", "rg: ./notes: Permission denied (os error 13) /usr/bin users tmp")
        self.assertEqual("[run-evidence] privacy: 0 lines with a private string", log.splitlines()[-1])


class CleanAtTheSource(unittest.TestCase):
    def test_header_and_footer_show_home_and_temp_paths_short(self):
        home = str(Path.home())
        log, _ = run("header", "echo", "ok", f"{home}/x")
        header, footer = log.splitlines()[0], log.splitlines()[-2]
        self.assertNotIn(home, header)
        self.assertIn("~/x", header)
        self.assertNotIn(home, footer)
        self.assertNotIn("/var/folders", footer)
        # the command's own output keeps the full path, so the privacy line counts it
        self.assertIn("privacy: 1 line", log.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
