"""Checks that fail if keel init, keel upgrade, KB discovery, or the version range break."""

import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli
from keel.db import has_duckdb
from keel.errors import KeelError
from keel.frontmatter import parse_frontmatter
from keel.ingest import capture
from keel.kb import Kb, find_home, user_name
from keel.project import managed_files, pending_changes, version_range

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "acme-kb"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


HAS_DUCKDB = has_duckdb()
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


def git_kb(home: Path) -> list[str]:
    """Make an indexed git-mode KB with a first commit; return the git command for it."""
    keel("init", str(home), "--mode", "git")
    git = ["git", "-C", str(home), "-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    keel("-C", str(home), "index")
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "init"], check=True)
    return git


class InitTest(unittest.TestCase):
    def test_new_kb_passes_lint_in_both_modes(self) -> None:
        for mode in ("git", "local"):
            with tempfile.TemporaryDirectory() as tmp:
                self.assertEqual(keel("init", f"{tmp}/kb", "--mode", mode)[0], 0)
                code, out = keel("-C", f"{tmp}/kb", "lint")
                self.assertEqual(code, 0, out)
                has_ci = (Path(tmp) / "kb" / ".github" / "workflows" / "keel.yml").exists()
                self.assertEqual(has_ci, mode == "git")

    def test_demo_answers_from_a_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(keel("init", f"{tmp}/acme", "--demo")[0], 0)
            self.assertTrue((Path(tmp) / "acme" / ".index" / "search.sqlite").exists())
            code, out = keel("-C", f"{tmp}/acme", "search", "refund", "-n", "1")
            self.assertEqual(code, 0)
            self.assertIn("sales-process-a-refund", out)
            if HAS_DUCKDB:
                code, out = keel("-C", f"{tmp}/acme", "sql", "select count(*) from orders")
                self.assertEqual(code, 0, out)

    def test_init_writes_only_the_chosen_agents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(keel("init", f"{tmp}/kb", "--agents", "codex")[0], 0)
            home = Path(tmp) / "kb"
            self.assertIn("agents: [codex]", (home / "keel.yaml").read_text())
            self.assertTrue((home / ".codex" / "hooks.json").exists())
            self.assertTrue((home / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())
            self.assertFalse((home / ".claude").exists())
            self.assertFalse((home / ".agents" / "hooks.json").exists())
            self.assertEqual(keel("-C", str(home), "upgrade", "--check")[0], 0)
            self.assertEqual(keel("init", f"{tmp}/x", "--agents", "cursor")[0], 1)

    def test_init_writes_a_readme_the_user_owns(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/team-kb", "--agents", "codex")
            readme = Path(tmp) / "team-kb" / "README.md"
            self.assertTrue(readme.read_text().startswith("# team-kb\n"))
            self.assertIn("https://github.com/reyshazni/keel-kb", readme.read_text())
            readme.write_text("# Ours\n")
            keel("-C", f"{tmp}/team-kb", "upgrade")
            self.assertEqual(readme.read_text(), "# Ours\n")

    def test_init_never_replaces_an_agent_setup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            (home / ".claude").mkdir(parents=True)
            (home / "AGENTS.md").write_text("my rules\n")
            (home / ".claude" / "settings.json").write_text("{}\n")
            code, out = keel("init", str(home))
            self.assertEqual(code, 1)
            self.assertIn(".claude/settings.json, AGENTS.md", out)
            self.assertEqual((home / "AGENTS.md").read_text(), "my rules\n")
            self.assertFalse((home / "keel.yaml").exists())

    def test_init_keeps_files_that_are_already_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            (home / "kb").mkdir(parents=True)
            (home / "kb" / "glossary.md").write_text("my terms\n")
            (home / ".gitignore").write_text("node_modules/")
            code, out = keel("init", str(home), "--agents", "codex")
            self.assertEqual(code, 0, out)
            self.assertIn("kept your kb/glossary.md", out)
            self.assertEqual((home / "kb" / "glossary.md").read_text(), "my terms\n")
            ignore = (home / ".gitignore").read_text().splitlines()
            self.assertEqual(ignore[0], "node_modules/")
            self.assertIn(".env", ignore)
            self.assertIn("/.index/", ignore)

    def test_init_says_it_kept_a_readme_and_upgrade_restores_a_deleted_one(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            home.mkdir()
            (home / "README.md").write_text("# ours\n")
            _, out = keel("init", str(home), "--agents", "codex")
            self.assertIn("kept your README.md", out)
            self.assertIn("delete it and run keel upgrade", out)
            (home / "README.md").unlink()
            keel("-C", str(home), "upgrade")
            self.assertTrue((home / "README.md").read_text().startswith("# repo\n"))

    def test_upgrade_anchors_the_ignore_lines_of_older_keel(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            git = git_kb(home)
            old = "# Rebuilt by keel index, never committed.\ndata/\n.index/\ninbox/*.md\nmine/\n"
            (home / ".gitignore").write_text(old)
            keel("-C", str(home), "upgrade")
            lines = (home / ".gitignore").read_text().splitlines()
            self.assertIn("/data/", lines)
            self.assertNotIn("data/", lines)
            self.assertIn("mine/", lines)
            self.assertEqual(lines.count("/.index/"), 1)
            check = [*git, "check-ignore", "kb/docs/data/a.md", "raw/a.log"]
            self.assertEqual(subprocess.run(check, capture_output=True, check=False).returncode, 1)

    def test_upgrade_check_lists_every_file_upgrade_writes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            keel("init", str(home), "--mode", "local")
            (home / ".gitignore").write_bytes(b"caf\xe9/\r\n")
            (home / ".gitattributes").write_text("*.png binary\n")
            (home / "AGENTS.local.md").unlink()
            before = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
            code, out = keel("-C", str(home), "upgrade", "--check")
            self.assertEqual(code, 1, out)
            self.assertIn("3 managed files differ", out)
            for rel in (".gitignore", ".gitattributes", "AGENTS.local.md"):
                self.assertIn(f"+++ b/{rel}", out)
            after = {p: p.read_bytes() for p in home.rglob("*") if p.is_file()}
            self.assertEqual(after, before)
            self.assertIn("updated 3 files", keel("-C", str(home), "upgrade")[1])
            self.assertTrue((home / ".gitignore").read_bytes().startswith(b"caf\xe9/\r\n\r\n"))
            code, out = keel("-C", str(home), "upgrade", "--check")
            self.assertEqual(code, 0, out)

    def test_doctor_reads_ignore_lines_below_kb_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            keel("init", str(home), "--mode", "local")
            config = home / "keel.yaml"
            config.write_text(config.read_text() + "kb_root: team\n")
            (home / "team").mkdir()
            (home / ".gitignore").unlink()
            keel("-C", str(home), "upgrade")
            out = keel("-C", str(home), "doctor")[1]
            self.assertNotIn(".gitignore", out)

    def test_lint_names_notes_git_ignores(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            git_kb(home)
            with (home / ".gitignore").open("a") as f:
                f.write("private/\n")
            (home / "raw" / "private").mkdir(parents=True)
            (home / "raw" / "private" / "c.txt").write_text("x\n")
            code, out = keel("-C", str(home), "lint")
            self.assertEqual(code, 1, out)
            self.assertIn("raw/private/c.txt is ignored by git", out)

    def test_move_keeps_the_id_and_rebuilds_the_index(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "acme"
            keel("init", str(home), "--demo")
            code, out = keel(
                "-C", str(home), "move", "sales-process-a-refund", "--domain", "finance"
            )
            self.assertEqual(code, 0, out)
            self.assertIn("[[id]] links still work", out)
            self.assertIn("run keel lint", out)
            moved = home / "kb" / "docs" / "finance" / "sales-process-a-refund.md"
            self.assertIn("\ndomain: finance\n", moved.read_text())
            self.assertEqual(keel("-C", str(home), "lint")[0], 0)
            self.assertIn(
                "finance/sales-process-a-refund", keel("-C", str(home), "search", "refund")[1]
            )
            self.assertEqual(keel("-C", str(home), "move", "x", "--domain", "nowhere")[0], 1)

    def test_init_refuses_the_home_folder(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            unittest.mock.patch.object(Path, "home", return_value=Path(tmp)),
        ):
            code, out = keel("init", tmp)
            self.assertEqual(code, 1)
            self.assertIn("home folder", out)
            self.assertFalse((Path(tmp) / ".codex").exists())

    def test_init_refuses_an_existing_kb(self) -> None:
        self.assertEqual(keel("init", str(DEMO))[0], 1)

    def test_init_refuses_a_kb_inside_a_kb(self) -> None:
        code, out = keel("init", str(DEMO / "kb" / "inner"))
        self.assertEqual(code, 1)
        self.assertIn(f"inside the KB at {DEMO}", out)
        self.assertFalse((DEMO / "kb" / "inner").exists())

    def test_agents_list_is_cleaned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for agents in (" , ", ""):
                code, out = keel("init", f"{tmp}/kb", "--agents", agents)
                self.assertEqual(code, 1, agents)
                self.assertIn("name at least one", out)
            self.assertEqual(keel("init", f"{tmp}/kb", "--agents", "codex, claude,codex")[0], 0)
            self.assertIn("agents: [codex, claude]", (Path(tmp) / "kb" / "keel.yaml").read_text())

    def test_name_stays_one_plain_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/kb", "--name", "Ops\nmode: local {{today}}")
            config = (Path(tmp) / "kb" / "keel.yaml").read_text()
            self.assertIn("name: Ops mode local today\n", config)
            self.assertIn("mode: git", config)

    def test_init_stops_before_writing_when_it_cannot_finish(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "file").write_text("x")
            folder = Path(tmp) / "dir-agents"
            (folder / "AGENTS.md").mkdir(parents=True)
            readonly = Path(tmp) / "readonly"
            readonly.mkdir(mode=0o555)
            for target, words in (
                (Path(tmp) / "file", "is a file"),
                (Path(tmp) / "file" / "kb", "is a file"),
                (folder, "AGENTS.md in the way"),
                (readonly / "kb", "cannot write"),
            ):
                code, out = keel("init", str(target))
                self.assertEqual(code, 1, target)
                self.assertIn(words, out)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ["AGENTS.md"])
            readonly.chmod(0o755)

    def test_init_keeps_bytes_and_line_ends_it_cannot_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            home.mkdir()
            (home / ".gitignore").write_bytes(b"caf\xe9/\r\nnode_modules/\r\n")
            (home / "CLAUDE.md").write_bytes(b"\xff\xfe my notes\n")
            code, out = keel("init", str(home))
            self.assertEqual(code, 1)
            self.assertIn("CLAUDE.md, not written by keel", out)
            (home / "CLAUDE.md").unlink()
            self.assertEqual(keel("init", str(home))[0], 0)
            ignore = (home / ".gitignore").read_bytes()
            self.assertTrue(ignore.startswith(b"caf\xe9/\r\nnode_modules/\r\n\r\n"))
            self.assertNotIn(b"\n", ignore.replace(b"\r\n", b""))


class UpgradeTest(unittest.TestCase):
    def test_demo_managed_files_are_current(self) -> None:
        self.assertEqual(pending_changes(DEMO, "git"), [])

    def test_upgrade_removes_files_of_agents_no_longer_listed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            keel("init", str(home), "--mode", "git")
            config = home / "keel.yaml"
            text = config.read_text().replace("mode: git", "mode: local")
            config.write_text(text.replace("claude, codex, antigravity", "claude"))
            (home / ".agents" / "mine.json").write_text("{}\n")
            code, out = keel("-C", str(home), "upgrade", "--check")
            self.assertEqual(code, 1)
            self.assertIn("removed: .codex/hooks.json", out)
            self.assertTrue((home / ".codex" / "hooks.json").exists())
            keel("-C", str(home), "upgrade")
            for rel in (".codex", ".agents/hooks.json", ".github"):
                self.assertFalse((home / rel).exists(), rel)
            self.assertTrue((home / ".agents" / "mine.json").exists())
            self.assertTrue((home / ".claude" / "settings.json").exists())
            self.assertEqual(keel("-C", str(home), "upgrade", "--check")[0], 0)

    def test_upgrade_restores_an_edited_file_and_keeps_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/kb", "--mode", "local")
            home = Path(tmp) / "kb"
            agents_md = home / "AGENTS.md"
            agents_md.write_text(agents_md.read_text() + "edited by hand\n")
            (home / "AGENTS.local.md").write_text("my rules\n")
            self.assertEqual(keel("-C", str(home), "upgrade", "--check")[0], 1)
            self.assertEqual(keel("-C", str(home), "upgrade")[0], 0)
            self.assertEqual((home / "AGENTS.md").read_text(), managed_files("local")["AGENTS.md"])
            self.assertEqual((home / "AGENTS.local.md").read_text(), "my rules\n")
            self.assertEqual(keel("-C", str(home), "upgrade", "--check")[0], 0)

    def test_upgrade_never_replaces_a_file_keel_did_not_write(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/kb", "--mode", "local", "--agents", "codex")
            home = Path(tmp) / "kb"
            (home / "CLAUDE.md").write_text("my own rules\n")
            config = home / "keel.yaml"
            config.write_text(config.read_text().replace("[codex]", "[codex, claude]"))
            code, out = keel("-C", str(home), "upgrade")
            self.assertEqual(code, 1)
            self.assertIn("CLAUDE.md, not written by keel", out)
            self.assertEqual((home / "CLAUDE.md").read_text(), "my own rules\n")


class DiscoveryTest(unittest.TestCase):
    def test_keel_finds_the_kb_from_a_subfolder(self) -> None:
        self.assertEqual(find_home(DEMO / "kb" / "docs" / "sales"), DEMO)

    def test_no_kb_is_a_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(KeelError):
            Kb.load(Path(tmp))

    def test_newer_api_version_asks_to_upgrade_keel(self) -> None:
        for line in ("apiVersion: keel/v99", "format: 99"):
            with tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "keel.yaml").write_text(f"name: x\n{line}\n")
                with self.assertRaises(KeelError) as raised:
                    Kb.load(Path(tmp))
                self.assertIn("uv tool upgrade keel-kb", str(raised.exception))


class IndexTest(unittest.TestCase):
    def test_big_domain_index_splits_into_parts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/kb", "--mode", "local")
            folder = Path(tmp) / "kb" / "kb" / "docs" / "ops"
            folder.mkdir(parents=True)
            for i in range(250):
                note = f"id: ops-n{i:03d}\ntitle: N{i}\nsummary: s\ntype: note\n"
                note += "domain: ops\nstatus: active"
                (folder / f"n{i:03d}.md").write_text(f"---\n{note}\n---\n\nbody\n")
            self.assertEqual(keel("-C", f"{tmp}/kb", "index")[0], 0)
            self.assertEqual(
                sorted(p.name for p in folder.glob("INDEX*.md")),
                ["INDEX-1.md", "INDEX-2.md", "INDEX.md"],
            )
            self.assertIn("250 docs in 2 parts", (folder / "INDEX.md").read_text())
            code, out = keel("-C", f"{tmp}/kb", "lint")
            self.assertEqual(code, 0, out)
            self.assertIn("lint: 251 docs", out)

    def test_root_index_sends_agents_to_search(self) -> None:
        self.assertIn("Agents: run `keel search` first", (DEMO / "kb" / "index.md").read_text())


@unittest.skipUnless(shutil.which("git"), "needs git")
class ProposeTest(unittest.TestCase):
    def test_propose_commits_only_kb_paths_on_a_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            git = git_kb(home)
            note = (
                "id: ops-a\ntitle: A\nsummary: s\ntype: note\ndomain: ops\nowner: me\nstatus: draft"
            )
            note += "\nclassification: internal\nsources: []\nlast_reviewed: 2026-12-14"
            note += "\nreview_by: 2027-06-14"
            (home / "kb" / "docs" / "ops").mkdir(parents=True)
            (home / "kb" / "docs" / "ops" / "a.md").write_text(f"---\n{note}\n---\n\nx\n")
            (home / "scratch.txt").write_text("not knowledge")
            subprocess.run([*git, "add", "scratch.txt"], check=True)
            with unittest.mock.patch.dict("os.environ", GIT_ENV):
                code, out = keel(
                    "-C", str(home), "propose", "--branch", "kb/a",
                    "--summary", "added A, source: chat", "--summary", "limit 200 to 300",
                )  # fmt: skip
            self.assertEqual(code, 0, out)
            body = [*git, "log", "-1", "--format=%b"]
            text = subprocess.run(body, capture_output=True, text=True, check=True).stdout
            self.assertEqual(text.strip(), "- added A, source: chat\n- limit 200 to 300")
            show = [*git, "show", "--name-only", "--format=", "HEAD"]
            files = subprocess.run(show, capture_output=True, text=True, check=True).stdout
            self.assertIn("kb/docs/ops/a.md", files)
            self.assertNotIn("scratch.txt", files)
            cached = [*git, "diff", "--cached", "--name-only"]
            staged = subprocess.run(cached, capture_output=True, text=True, check=True).stdout
            self.assertIn("scratch.txt", staged)

    def test_a_failed_propose_goes_back_and_can_be_retried(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            branches = [*git_kb(home), "branch", "--format=%(refname:short)"]

            def run() -> tuple[int, str, str]:
                with unittest.mock.patch.dict("os.environ", GIT_ENV):
                    code, out = keel("-C", str(home), "propose", "--branch", "kb/a")
                now = subprocess.run(branches, capture_output=True, text=True, check=True)
                return code, out, now.stdout.strip()

            code, out, now = run()
            self.assertEqual(code, 1, out)
            self.assertIn("nothing to propose", out)
            self.assertEqual(now, "main")
            (home / "evals").mkdir(exist_ok=True)
            (home / "evals" / "golden.jsonl").write_text('{"q": "x"}\n')
            hook = home / ".git" / "hooks" / "pre-commit"
            hook.write_text("#!/bin/sh\nexit 1\n")
            hook.chmod(0o755)
            code, out, now = run()
            self.assertEqual(code, 1, out)
            self.assertEqual(now, "main")
            self.assertTrue((home / "evals" / "golden.jsonl").read_text().startswith('{"q"'))
            hook.unlink()
            code, out, now = run()
            self.assertEqual(code, 0, out)
            self.assertEqual(now, "kb/a\nmain")


@unittest.skipUnless(shutil.which("git"), "needs git")
class ProposeIdentityTest(unittest.TestCase):
    def test_no_git_identity_stops_before_the_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            keel("init", str(home), "--mode", "git")
            git = ["git", "-C", str(home)]
            subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
            env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "HOME": tmp}
            # Without this, git may guess an identity from the host name on some machines.
            env |= {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.useConfigOnly"}
            env |= {"GIT_CONFIG_VALUE_0": "true"}
            with unittest.mock.patch.dict("os.environ", env):
                code, out = keel("-C", str(home), "propose", "--branch", "kb/a")
            self.assertEqual(code, 1, out)
            self.assertIn("git config --global user.name", out)
            branch = ["git", "branch", "--show-current"]
            now = subprocess.run(branch, cwd=home, capture_output=True, text=True, check=True)
            self.assertEqual(now.stdout.strip(), "main")


class UserNameTest(unittest.TestCase):
    def test_git_name_first_then_login_then_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            if shutil.which("git"):
                git = ["git", "-C", str(folder)]
                subprocess.run([*git, "init", "-q"], check=True)
                subprocess.run([*git, "config", "user.name", "Ana: [ops]"], check=True)
                self.assertEqual(user_name(folder), "Ana ops")
            with unittest.mock.patch("shutil.which", return_value=None):
                with unittest.mock.patch("getpass.getuser", return_value="ana"):
                    self.assertEqual(user_name(folder), "ana")
                with unittest.mock.patch("getpass.getuser", side_effect=OSError):
                    self.assertEqual(user_name(folder), "unknown")

    def test_capture_keeps_each_value_on_one_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            keel("init", f"{tmp}/kb", "--mode", "local")
            kb = Kb.load(Path(tmp) / "kb")
            path = capture(kb, "words", "a\nowner: x", "Ana\nclassification: public")
            meta, _, _ = parse_frontmatter(path.read_text())
            self.assertEqual(
                (meta["title"], meta["author"]), ("a owner: x", "Ana classification public")
            )
            self.assertNotIn("owner", meta)
            self.assertNotIn("classification", meta)


class VersionTest(unittest.TestCase):
    def test_range_allows_fixes_but_not_breaking_changes(self) -> None:
        self.assertEqual(version_range("0.2.3"), ">=0.2,<0.3")
        self.assertEqual(version_range("1.4.0"), ">=1,<2")


if __name__ == "__main__":
    unittest.main()
