"""Checks that fail if keel sync stops merging the team's KB or mishandles a conflict."""

import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli

ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}
NOTE = (
    "---\nid: ops-{slug}\ntitle: {slug}\nsummary: s\ntype: note\ndomain: ops\nowner: me\n"
    "status: draft\nclassification: internal\nsources: []\nlast_reviewed: 2026-12-14\n"
    "review_by: 2027-06-14\n---\n\n{body}\n"
)


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


def git(cwd: Path, *args: str) -> str:
    cmd = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args]
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True).stdout


def write_note(home: Path, slug: str, body: str) -> None:
    folder = home / "kb" / "docs" / "ops"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"ops-{slug}.md").write_text(NOTE.format(slug=slug, body=body))


def commit_all(home: Path, message: str) -> None:
    keel("-C", str(home), "index")
    git(home, "add", "-A")
    git(home, "commit", "-q", "-m", message)


@unittest.skipUnless(shutil.which("git"), "needs git")
class SyncTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        seed = root / "seed"
        keel("init", str(seed), "--mode", "git")
        git(seed, "init", "-q", "-b", "main")
        commit_all(seed, "init")
        git(root, "clone", "-q", "--bare", str(seed), "team.git")
        self.alice, self.bob = root / "alice", root / "bob"
        for home in (self.alice, self.bob):
            git(root, "clone", "-q", str(root / "team.git"), home.name)
            git(home, "config", "user.name", "t")
            git(home, "config", "user.email", "t@example.com")
        self.patch = unittest.mock.patch.dict("os.environ", ENV)
        self.patch.start()

    def tearDown(self) -> None:
        self.patch.stop()
        self.tmp.cleanup()

    def sync(self, *flags: str) -> tuple[int, str]:
        return keel("-C", str(self.bob), "sync", *flags)

    def test_brings_in_a_teammates_note(self) -> None:
        write_note(self.alice, "a", "from alice")
        commit_all(self.alice, "docs: add ops-a")
        git(self.alice, "push", "-q")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("1 new commits", out)
        self.assertTrue((self.bob / "kb" / "docs" / "ops" / "ops-a.md").exists())
        self.assertIn("already up to date", self.sync()[1])

    def test_rebuilds_generated_files_and_keeps_both_manifest_rows(self) -> None:
        for home, slug in ((self.alice, "a"), (self.bob, "b")):
            write_note(home, slug, f"from {slug}")
            with (home / "raw" / "MANIFEST.csv").open("a") as manifest:
                manifest.write(f"raw/{slug}.md,{slug * 64},file:{slug}.md,2026-12-14,internal\n")
            commit_all(home, f"docs: add ops-{slug}")
        git(self.alice, "push", "-q")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        index = (self.bob / "kb" / "index.md").read_text()
        self.assertNotIn("<<<<<<<", index)
        rows = (self.bob / "raw" / "MANIFEST.csv").read_text()
        self.assertIn("raw/a.md", rows)
        self.assertIn("raw/b.md", rows)
        self.assertEqual(git(self.bob, "status", "--porcelain").strip(), "")

    def test_a_note_conflict_stops_then_aborts_or_continues(self) -> None:
        for home, body in ((self.alice, "limit 200"), (self.bob, "limit 300")):
            write_note(home, "a", body)
            commit_all(home, "docs: set limit")
        git(self.alice, "push", "-q")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("kb/docs/ops/ops-a.md", out)
        self.assertIn("between <<<<<<< and >>>>>>>", out)
        self.assertEqual(self.sync()[0], 1)  # a second sync refuses while one is open
        self.assertIn("sync aborted", self.sync("--abort")[1])
        note = self.bob / "kb" / "docs" / "ops" / "ops-a.md"
        self.assertIn("limit 300", note.read_text())
        self.sync()
        self.assertEqual(self.sync("--continue")[0], 1)  # markers are still there
        write_note(self.bob, "a", "limit 300")
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.bob, "status", "--porcelain").strip(), "")
        self.assertIn("Merge", git(self.bob, "log", "-1", "--format=%s"))

    def test_after_a_squash_merge_goes_back_to_main(self) -> None:
        write_note(self.bob, "b", "from bob")
        code, out = keel("-C", str(self.bob), "propose", "--branch", "kb/b")
        self.assertEqual(code, 0, out)
        git(self.bob, "push", "-q", "-u", "origin", "kb/b")
        git(self.alice, "fetch", "-q")
        git(self.alice, "merge", "-q", "--squash", "origin/kb/b")
        git(self.alice, "commit", "-q", "-m", "docs: add ops-b (#1)")
        git(self.alice, "push", "-q", "origin", "main", ":kb/b")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("switched to main", out)
        self.assertEqual(git(self.bob, "branch", "--show-current").strip(), "main")
        self.assertTrue((self.bob / "kb" / "docs" / "ops" / "ops-b.md").exists())

    def test_refuses_with_changes_that_are_not_committed(self) -> None:
        (self.bob / "evals" / "golden.jsonl").write_text("changed\n")
        code, out = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("keel propose first", out)


if __name__ == "__main__":
    unittest.main()
