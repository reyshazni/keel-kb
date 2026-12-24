"""Checks that fail if switching between local and git mode loses work or breaks keel.yaml."""

import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli
from keel.kb import Kb

REPO = Path(__file__).resolve().parent.parent
ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
    "PATH": f"{REPO / 'bin'}{os.pathsep}{os.environ['PATH']}",
}
NOTE = (
    "---\nid: ops-{slug}\ntitle: {slug}\nsummary: s\ntype: note\ndomain: ops\nowner: me\n"
    "status: draft\nclassification: internal\nsources: []\nlast_reviewed: 2026-12-15\n"
    "review_by: 2027-06-15\n---\n\nx\n"
)


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


def git(cwd: Path, *args: str) -> str:
    cmd = ["git", "-C", str(cwd), *args]
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()


@unittest.skipUnless(shutil.which("git"), "needs git")
class ModeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.patch = unittest.mock.patch.dict("os.environ", ENV)
        self.patch.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        keel("init", str(self.home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()
        self.patch.stop()

    def note(self, slug: str) -> None:
        folder = self.home / "kb" / "docs" / "ops"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"ops-{slug}.md").write_text(NOTE.format(slug=slug))

    def mode(self, *args: str) -> tuple[int, str]:
        return keel("-C", str(self.home), "mode", *args)

    def test_local_to_git_starts_a_repository_and_keeps_keel_yaml(self) -> None:
        config = self.home / "keel.yaml"
        before = config.read_text()
        self.assertEqual(self.mode(), (0, "mode: local\n"))
        code, out = self.mode("git")
        self.assertEqual(code, 0, out)
        self.assertIn("made a git repository with a first commit on main", out)
        self.assertIn("git remote add origin", out)
        self.assertEqual(config.read_text(), before.replace("mode: local", "mode: git"))
        self.assertTrue((self.home / ".github" / "workflows" / "keel.yml").is_file())
        self.assertEqual(git(self.home, "status", "--porcelain"), "")
        self.assertIn("already in mode git", self.mode("git")[1])

    def test_a_missing_mode_line_gets_its_own_line(self) -> None:
        (self.home / "keel.yaml").write_text("name: x\ndomains: [ops]")
        code, out = self.mode("local")
        self.assertEqual(code, 0, out)
        config = Kb.load(self.home).config
        self.assertEqual((config.mode, config.domains), ("local", ("ops",)))

    def test_local_notes_that_miss_git_fields_are_reported(self) -> None:
        folder = self.home / "kb" / "docs" / "ops"
        folder.mkdir(parents=True)
        (folder / "ops-a.md").write_text(
            "---\nid: ops-a\ntitle: a\nsummary: s\ntype: note\nstatus: active\n---\n\nx\n"
        )
        self.assertEqual(keel("-C", str(self.home), "lint")[0], 0)
        code, out = self.mode("git")
        self.assertEqual(code, 0, out)
        self.assertIn("git mode needs more fields per note", out)

    def test_git_to_local_refuses_work_that_is_only_here(self) -> None:
        self.mode("git")
        git(self.home.parent, "init", "-q", "--bare", "team.git")
        git(self.home, "remote", "add", "origin", str(self.home.parent / "team.git"))
        git(self.home, "push", "-q", "-u", "origin", "main")
        self.note("a")
        self.assertEqual(keel("-C", str(self.home), "propose", "--branch", "kb/a")[0], 0)
        code, out = self.mode("local")
        self.assertEqual(code, 1)
        self.assertIn("1 commit on a branch that is not pushed", out)
        self.assertIn("mode: git", (self.home / "keel.yaml").read_text())
        git(self.home, "push", "-q", "-u", "origin", "kb/a")
        code, out = self.mode("local")
        self.assertEqual(code, 0, out)
        self.assertIn("switched from kb/a to main", out)
        self.assertFalse((self.home / ".github" / "workflows" / "keel.yml").exists())

    def test_force_switches_with_unpushed_commits(self) -> None:
        self.mode("git")
        git(self.home.parent, "init", "-q", "--bare", "team.git")
        git(self.home, "remote", "add", "origin", str(self.home.parent / "team.git"))
        git(self.home, "push", "-q", "-u", "origin", "main")
        self.note("a")
        git(self.home, "add", "-A")
        git(self.home, "commit", "-q", "-m", "docs: add ops-a")
        self.assertEqual(self.mode("local")[0], 1)
        code, out = self.mode("local", "--force")
        self.assertEqual(code, 0, out)
        self.assertIn("mode: local", (self.home / "keel.yaml").read_text())

    def test_back_to_git_lists_what_local_mode_left_and_doctor_warns(self) -> None:
        self.mode("git")
        self.mode("local")
        self.note("b")
        code, out = keel("-C", str(self.home), "doctor")
        self.assertIn("mode is local: keel does not run git", out)
        self.assertIn("domains: is empty but kb/docs/ has 1 folder,", out)
        code, out = self.mode("git")
        self.assertEqual(code, 0, out)
        self.assertIn("not committed yet", out)
        code, out = keel("-C", str(self.home), "doctor")
        self.assertIn("changed in the KB, not committed or proposed", out)


if __name__ == "__main__":
    unittest.main()
