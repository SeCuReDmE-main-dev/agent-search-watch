"""scripts/dev/guard-push-email.sh, the pre-push hook: a push that holds a commit whose author or committer email is
not a GitHub noreply address is refused, a forced push too. Known hit: a commit made with a private-looking email.
Close clean: a commit with a noreply email on top of a remote that already holds older private commits it does not
resend (only the new commits are read). Made-up emails only.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parents[1] / "scripts" / "dev" / "guard-push-email.sh"
NOREPLY = "1+someone@users.noreply.github.com"
PRIVATE = "someone@example.com"
ZERO = "0" * 40


def git(repo, *args, email=NOREPLY):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=email,
               GIT_COMMITTER_EMAIL=email, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
    return subprocess.run(["git", "-C", repo, *args], env=env, capture_output=True, text=True, check=True).stdout.strip()


def commit(repo, name, email):
    Path(repo, name).write_text(name)
    git(repo, "add", name, email=email)
    git(repo, "commit", "-q", "--no-verify", "-m", name, email=email)
    return git(repo, "rev-parse", "HEAD")


def run_guard(repo, local_sha, remote_sha):
    line = f"refs/heads/x {local_sha} refs/heads/main {remote_sha}\n"
    return subprocess.run(["bash", str(GUARD), "origin", "https://example.invalid/r.git"], input=line, cwd=repo,
                          capture_output=True, text=True)


class GuardPushEmail(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        git(self.repo, "init", "-q")

    def tearDown(self):
        self.tmp.cleanup()

    def test_known_hit_private_email_is_refused(self):
        sha = commit(self.repo, "a", PRIVATE)
        r = run_guard(self.repo, sha, ZERO)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("BLOCKED", r.stderr)
        self.assertIn(PRIVATE, r.stderr)

    def test_known_hit_force_push_over_noreply_remote_is_refused(self):
        remote = commit(self.repo, "a", NOREPLY)
        git(self.repo, "checkout", "-q", "--orphan", "private")
        sha = commit(self.repo, "b", PRIVATE)  # unrelated history, as a forced push of main would send
        self.assertEqual(run_guard(self.repo, sha, remote).returncode, 1)

    def test_known_hit_private_committer_only(self):
        Path(self.repo, "c").write_text("c")
        git(self.repo, "add", "c")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_COMMITTER_NAME="t", GIT_AUTHOR_EMAIL=NOREPLY,
                   GIT_COMMITTER_EMAIL=PRIVATE, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        subprocess.run(["git", "-C", self.repo, "commit", "-q", "--no-verify", "-m", "c"], env=env, check=True)
        self.assertEqual(run_guard(self.repo, git(self.repo, "rev-parse", "HEAD"), ZERO).returncode, 1)

    def test_close_clean_noreply_commit_passes(self):
        sha = commit(self.repo, "a", NOREPLY)
        r = run_guard(self.repo, sha, ZERO)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_close_clean_only_new_commits_are_read(self):
        old = commit(self.repo, "a", PRIVATE)  # already on the remote: not resent, not read
        new = commit(self.repo, "b", NOREPLY)
        self.assertEqual(run_guard(self.repo, new, old).returncode, 0)

    def test_branch_delete_passes(self):
        sha = commit(self.repo, "a", NOREPLY)
        line = f"(delete) {ZERO} refs/heads/old {sha}\n"
        r = subprocess.run(["bash", str(GUARD), "origin", "u"], input=line, cwd=self.repo, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
