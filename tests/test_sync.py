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

    def use_push(self, home: Path) -> None:
        config = home / "keel.yaml"
        config.write_text(config.read_text().replace("\npublish: pr\n", "\npublish: push\n"))
        git(home, "commit", "-q", "-am", "chore: publish by push")

    def test_push_publish_merges_the_team_and_pushes(self) -> None:
        write_note(self.alice, "a", "from alice")
        commit_all(self.alice, "docs: add ops-a")
        git(self.alice, "push", "-q")
        self.use_push(self.bob)
        write_note(self.bob, "b", "from bob")
        code, out = keel("-C", str(self.bob), "propose", "--message", "docs: add ops-b")
        self.assertEqual(code, 0, out)
        self.assertIn("pushed to main", out)
        self.assertTrue((self.bob / "kb" / "docs" / "ops" / "ops-a.md").exists())
        self.assertEqual(keel("-C", str(self.alice), "sync")[0], 0)
        self.assertTrue((self.alice / "kb" / "docs" / "ops" / "ops-b.md").exists())
        code, out = keel("-C", str(self.bob), "propose", "--message", "docs: nothing")
        self.assertEqual(code, 1, out)
        self.assertIn("nothing to propose", out)

    def test_pr_publish_still_needs_a_branch(self) -> None:
        write_note(self.bob, "b", "from bob")
        code, out = keel("-C", str(self.bob), "propose")
        self.assertEqual(code, 1, out)
        self.assertIn("--branch is required", out)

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
        (self.bob / "kb" / "glossary.md").write_text("changed\n")
        code, out = self.sync()
        self.assertEqual(code, 1)
        self.assertIn("keel propose first", out)

    def conflict(self, path: str, alice: bytes, bob: bytes) -> tuple[int, str]:
        for home, data in ((self.alice, alice), (self.bob, bob)):
            (home / path).parent.mkdir(parents=True, exist_ok=True)
            (home / path).write_bytes(data)
            git(home, "add", "-A")
            git(home, "commit", "-q", "-m", "change")
        git(self.alice, "push", "-q")
        return self.sync()

    def test_a_binary_conflict_waits_for_the_user_to_pick_a_side(self) -> None:
        code, out = self.conflict("raw/memo.pdf", b"%PDF\0alice", b"%PDF\0bob")
        self.assertEqual(code, 1, out)
        self.assertIn("git checkout --ours -- <path>", out)
        self.assertIn("  raw/memo.pdf", out)
        self.assertNotIn("between <<<<<<<", out)
        code, out = self.sync("--continue")
        self.assertEqual(code, 1, out)
        self.assertIn("raw/memo.pdf", out)
        git(self.bob, "checkout", "--theirs", "--", "raw/memo.pdf")
        git(self.bob, "add", "raw/memo.pdf")
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)
        self.assertEqual((self.bob / "raw" / "memo.pdf").read_bytes(), b"%PDF\0alice")

    def test_continue_refuses_markers_the_user_staged(self) -> None:
        self.conflict("kb/docs/ops/ops-a.md", b"limit 200\n", b"limit 300\n")
        git(self.bob, "add", "-A")
        code, out = self.sync("--continue")
        self.assertEqual(code, 1, out)
        self.assertIn("kb/docs/ops/ops-a.md (line 1)", out)
        fenced = "A conflict:\n\n```\n<<<<<<< HEAD\na\n=======\nb\n>>>>>>> main\n```\n"
        write_note(self.bob, "a", fenced)
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)

    def test_lint_reports_conflict_markers_outside_code_blocks(self) -> None:
        write_note(self.bob, "a", "<<<<<<< HEAD\na\n=======\nb\n>>>>>>> main")
        write_note(self.bob, "b", "~~~\n<<<<<<< HEAD\n=======\n>>>>>>> main\n~~~")
        code, out = keel("-C", str(self.bob), "lint")
        self.assertEqual(code, 1, out)
        self.assertIn("ops-a.md: conflict markers left from a merge (line 15)", out)
        self.assertNotIn("ops-b.md: conflict", out)

    def test_paths_with_spaces_and_accents(self) -> None:
        code, out = self.conflict("kb/docs/ops/café notes.md", b"a\n", b"b\n")
        self.assertEqual(code, 1, out)
        self.assertIn("  kb/docs/ops/café notes.md", out)
        self.assertEqual(self.sync("--continue")[0], 1)
        (self.bob / "kb" / "docs" / "ops" / "café notes.md").write_text("b\n")
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)

    def test_delete_or_keep_a_note_the_other_side_deleted(self) -> None:
        write_note(self.alice, "a", "limit 200")
        commit_all(self.alice, "docs: add ops-a")
        git(self.alice, "push", "-q")
        self.sync()
        write_note(self.alice, "a", "limit 300")
        commit_all(self.alice, "docs: change ops-a")
        git(self.alice, "push", "-q")
        git(self.bob, "rm", "-q", "kb/docs/ops/ops-a.md")
        git(self.bob, "commit", "-q", "-m", "docs: drop ops-a")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("git rm <path>", out)
        self.assertEqual(self.sync("--continue")[0], 1)  # the file is back, the user did not choose
        (self.bob / "kb" / "docs" / "ops" / "ops-a.md").unlink()
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.bob, "status", "--porcelain").strip(), "")

    def test_untracked_file_in_the_way_changes_nothing(self) -> None:
        write_note(self.alice, "a", "from alice")
        commit_all(self.alice, "docs: add ops-a")
        git(self.alice, "push", "-q")
        write_note(self.bob, "a", "from bob")
        before = git(self.bob, "rev-parse", "HEAD")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("untracked working tree files would be overwritten", out)
        self.assertEqual(git(self.bob, "rev-parse", "HEAD"), before)
        status = git(self.bob, "status", "--porcelain", "-uall").strip()
        self.assertEqual(status, "?? kb/docs/ops/ops-a.md")

    def test_squash_merged_branch_with_new_commits_stays(self) -> None:
        write_note(self.bob, "b", "from bob")
        keel("-C", str(self.bob), "propose", "--branch", "kb/b")
        git(self.bob, "push", "-q", "-u", "origin", "kb/b")
        git(self.alice, "fetch", "-q")
        git(self.alice, "merge", "-q", "--squash", "origin/kb/b")
        git(self.alice, "commit", "-q", "-m", "docs: add ops-b (#1)")
        git(self.alice, "push", "-q", "origin", "main", ":kb/b")
        write_note(self.bob, "c", "more from bob")
        commit_all(self.bob, "docs: add ops-c")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertIn("staying on kb/b", out)
        self.assertEqual(git(self.bob, "branch", "--show-current").strip(), "kb/b")

    def test_a_conflict_report_says_sync_switched_to_main(self) -> None:
        write_note(self.bob, "b", "from bob")
        keel("-C", str(self.bob), "propose", "--branch", "kb/b")
        git(self.bob, "push", "-q", "-u", "origin", "kb/b")
        git(self.bob, "switch", "-q", "main")
        write_note(self.bob, "x", "bob's version")
        commit_all(self.bob, "docs: add ops-x")
        git(self.bob, "switch", "-q", "kb/b")
        git(self.alice, "fetch", "-q")
        git(self.alice, "merge", "-q", "--no-edit", "origin/kb/b")
        write_note(self.alice, "x", "alice's version")
        commit_all(self.alice, "docs: add ops-x")
        git(self.alice, "push", "-q")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("kb/b is merged or closed: switched to main", out)
        self.assertIn("ops-x.md", out)

    def test_a_new_branch_that_was_never_pushed_stays(self) -> None:
        git(self.bob, "switch", "-q", "-c", "work")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.bob, "branch", "--show-current").strip(), "work")

    def test_refuses_during_a_rebase(self) -> None:
        write_note(self.bob, "b", "from bob")
        commit_all(self.bob, "docs: add ops-b")
        rebase = ["git", "rebase", "-q", "--exec", "false", "HEAD~1"]
        subprocess.run(rebase, cwd=self.bob, capture_output=True, check=False)
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("finish or abort the git rebase first", out)

    def test_doctor_gives_the_fix_for_the_git_operation_that_is_open(self) -> None:
        write_note(self.bob, "b", "from bob")
        commit_all(self.bob, "docs: add ops-b")
        write_note(self.bob, "b", "changed")
        commit_all(self.bob, "docs: change ops-b")
        for operation, argv in {
            "rebase": ["git", "rebase", "-q", "--exec", "false", "HEAD~1"],
            "revert": ["git", "revert", "--no-edit", "HEAD~1"],
        }.items():
            subprocess.run(argv, cwd=self.bob, capture_output=True, check=False)
            out = keel("-C", str(self.bob), "doctor")[1]
            fix = f"a {operation} is in progress   fix: finish or abort the git {operation}"
            self.assertIn(fix, out)
            self.assertNotIn("keel sync --continue", out)
            git(self.bob, operation, "--abort")

    def test_doctor_gives_the_sync_commands_for_an_open_sync(self) -> None:
        self.conflict("kb/docs/ops/ops-a.md", b"limit 200\n", b"limit 300\n")
        out = keel("-C", str(self.bob), "doctor")[1]
        fix = "a sync (merge) is in progress   fix: keel sync --continue, or keel sync --abort"
        self.assertIn(fix, out)

    def test_remote_with_another_name(self) -> None:
        git(self.bob, "remote", "rename", "origin", "team")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("git remote rename team origin", out)

    def test_fetch_never_waits_for_a_password(self) -> None:
        with unittest.mock.patch("subprocess.run", wraps=subprocess.run) as run:
            self.assertEqual(self.sync()[0], 0)
        fetch = [c.kwargs.get("env") or {} for c in run.call_args_list if "fetch" in c.args[0]]
        self.assertEqual([env.get("GIT_TERMINAL_PROMPT") for env in fetch], ["0"])


@unittest.skipUnless(shutil.which("git"), "needs git")
class MonorepoSyncTest(unittest.TestCase):
    """The KB lives in team-kb/ next to code."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        seed = root / "seed"
        keel("init", str(seed / "team-kb"), "--mode", "git")
        (seed / "app.py").write_text("x = 1\n")
        git(seed, "init", "-q", "-b", "main")
        commit_all(seed / "team-kb", "init")
        git(root, "clone", "-q", "--bare", str(seed), "team.git")
        self.alice, self.bob = root / "alice", root / "bob"
        for home in (self.alice, self.bob):
            git(root, "clone", "-q", str(root / "team.git"), home.name)
        self.patch = unittest.mock.patch.dict("os.environ", ENV)
        self.patch.start()

    def tearDown(self) -> None:
        self.patch.stop()
        self.tmp.cleanup()

    def sync(self, *flags: str) -> tuple[int, str]:
        return keel("-C", str(self.bob / "team-kb"), "sync", *flags)

    def test_code_changes_do_not_block_and_code_conflicts_are_listed(self) -> None:
        (self.bob / "app.py").write_text("x = 2\n")
        code, out = self.sync()
        self.assertEqual(code, 0, out)
        git(self.bob, "commit", "-q", "-am", "bob")
        (self.alice / "app.py").write_text("x = 3\n")
        git(self.alice, "commit", "-q", "-am", "alice")
        git(self.alice, "push", "-q")
        code, out = self.sync()
        self.assertEqual(code, 1, out)
        self.assertIn("  ../app.py", out)
        (self.bob / "app.py").write_text("x = 3\n")
        code, out = self.sync("--continue")
        self.assertEqual(code, 0, out)
        self.assertEqual(git(self.bob, "status", "--porcelain").strip(), "")


if __name__ == "__main__":
    unittest.main()
