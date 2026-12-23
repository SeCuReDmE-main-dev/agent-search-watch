"""run-evidence.sh writes no private path itself (clean at the source) and ends every log with a privacy line
(the check after each run). In what the command printed it changes one thing, my own home folder, written as ~, and
the privacy line says on how many lines. Any other private string there is counted, not removed.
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
        self.assertIn("/Users/someone/project", log)  # not my home folder: kept
        self.assertIn("[run-evidence] privacy: 1 line with a private string (first :3)", log.splitlines()[-1])
        self.assertIn("privacy: 1 line", screen)

    def test_known_hit_temp_folder_and_api_id(self):
        log, _ = run("hit2", "sh", "-c", 'printf "/var/fol""ders/ab/cd/T/x\\nreq""_0123456789abcdef\\n"')
        self.assertIn("privacy: 2 lines with a private string (first :3)", log.splitlines()[-1])

    def test_close_clean_plain_paths_and_words_stay_quiet(self):
        log, _ = run("clean", "echo", "rg: ./notes: Permission denied (os error 13) /usr/bin users tmp")
        self.assertEqual("[run-evidence] privacy: 0 lines with a private string", log.splitlines()[-1])
        # a folder whose name only starts like my home folder is not mine: kept
        log, _ = run("clean2", "sh", "-c", 'echo "${HOME}x/project"')
        self.assertIn(f"{Path.home()}x/project", log)


class CleanAtTheSource(unittest.TestCase):
    def test_header_output_and_footer_show_my_home_folder_short(self):
        home = str(Path.home())
        log, _ = run("header", "echo", "ok", f"{home}/x")
        header, footer = log.splitlines()[0], log.splitlines()[-2]
        self.assertNotIn(home, header)
        self.assertIn("~/x", header)
        self.assertNotIn(home, footer)
        self.assertNotIn("/var/folders", footer)
        # known hit: my home folder in the command's own output is written as ~ too, and the last line says so
        slug = str(Path.home()).replace("/", "-")
        log, screen = run("home", "sh", "-c", 'echo "$HOME/a $HOME"; echo plain; echo "$1" | tr / -; exit 3', "sh",
                          f"{Path.home()}/b")
        self.assertNotIn(str(Path.home()), log + screen)
        self.assertNotIn(slug, log + screen)
        self.assertEqual(["~/a ~", "plain", "-~-b"], log.splitlines()[2:5])  # line numbers kept
        self.assertIn("exit=3", log.splitlines()[-2])  # the command's exit code, not the filter's
        self.assertEqual("[run-evidence] privacy: 0 lines with a private string | home folder written as ~ on 2 lines",
                         log.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
