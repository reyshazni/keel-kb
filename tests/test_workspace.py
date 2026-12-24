"""Checks that fail if keel workspace drops the guard, overwrites files, or breaks discovery."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli
from keel.errors import KeelError
from keel.guard import check_tool_call
from keel.kb import Kb, find_home

GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class WorkspaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_writes_agent_files_that_point_at_the_kb(self) -> None:
        (self.root / "payments-service" / ".git").mkdir(parents=True)
        self.assertEqual(keel("-C", str(self.kb_home), "workspace")[0], 0)
        self.assertIn("`payments-service/`", (self.root / "AGENTS.md").read_text())
        claude = (self.root / "CLAUDE.md").read_text()
        self.assertTrue(claude.startswith("<!-- BEGIN:keel -->\n@AGENTS.md\n@team-kb/AGENTS.md\n"))
        self.assertTrue(claude.endswith("<!-- END:keel -->\n"))
        settings = json.loads((self.root / ".claude" / "settings.json").read_text())
        hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertEqual(hook, "keel -C team-kb hook pre-tool")
        self.assertIn("Edit(/team-kb/raw/**)", settings["permissions"]["deny"])
        self.assertIn("Edit(/.claude/settings.local.json)", settings["permissions"]["deny"])
        for rel in (".codex/hooks.json", ".agents/hooks.json"):
            self.assertIn("keel -C team-kb hook pre-tool", (self.root / rel).read_text(), rel)
        self.assertTrue((self.root / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())
        self.assertEqual(keel("-C", str(self.kb_home), "workspace", "--check")[0], 0)
        text = (self.root / "AGENTS.md").read_text()
        (self.root / "AGENTS.md").write_text(text.replace("# Workspace", "# Workspace x"))
        code, out = keel("-C", str(self.kb_home), "workspace", "--check")
        self.assertEqual((code, out.strip()), (1, "change: AGENTS.md"))

    def test_never_replaces_a_users_own_workspace_file(self) -> None:
        (self.root / "AGENTS.md").write_text("my notes\n")
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / "AGENTS.md").read_text().startswith("my notes\n"))
        (self.root / "CLAUDE.md").unlink()
        (self.root / "CLAUDE.md").write_text("my claude notes\n")
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / "CLAUDE.md").read_text().startswith("my claude notes\n"))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_clones_missing_repositories_from_keel_yaml(self) -> None:
        src = Path(self.tmp.name) / "src" / "payments-service"
        src.mkdir(parents=True)
        (src / "README.md").write_text("# svc\n")
        git = ["git", "-C", str(src)]
        with unittest.mock.patch.dict(os.environ, GIT_ENV):
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "-A"], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
        config = self.kb_home / "keel.yaml"
        config.write_text(config.read_text() + f"repos: [{src}]\n")
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / "payments-service" / "README.md").exists())

    def test_hostile_repo_urls_are_refused(self) -> None:
        for url in ("https://example.com/a/..", "https://example.com/.git", "ext::sh -c x%20y"):
            config = self.kb_home / "keel.yaml"
            config.write_text(config.read_text().replace("repos: []", f"repos: [{url}]"))
            code, _ = keel("-C", str(self.kb_home), "workspace")
            self.assertEqual(code, 1, url)
            config.write_text(config.read_text().replace(f"repos: [{url}]", "repos: []"))

    def test_keel_finds_the_kb_from_the_workspace(self) -> None:
        self.assertEqual(find_home(self.root), self.kb_home.resolve())
        keel("init", str(self.root / "client-kb"), "--mode", "local")
        with self.assertRaises(KeelError):
            find_home(self.root)

    def test_guard_protects_keel_files_but_not_the_workspace_md_or_code(self) -> None:
        keel("-C", str(self.kb_home), "workspace")
        kb = Kb.load(self.kb_home)

        def blocked(path: str) -> bool:
            return check_tool_call(kb, "Write", {"file_path": path}, self.root) is not None

        for path in ("team-kb/raw/x.md", ".claude/settings.local.json", ".keel/workspace.json"):
            self.assertTrue(blocked(path), path)
        for path in ("AGENTS.md", "CLAUDE.md", "payments-service/data/seed.sql"):
            self.assertFalse(blocked(path), path)

    def test_one_workspace_per_folder(self) -> None:
        other = self.root / "client-kb"
        keel("init", str(other), "--mode", "local")
        keel("-C", str(self.kb_home), "workspace")
        code, out = keel("-C", str(other), "workspace")
        self.assertEqual(code, 1)
        self.assertIn("workspace of team-kb/", out)
        keel("-C", str(other), "upgrade")
        self.assertIn("-C team-kb hook", (self.root / ".claude" / "settings.json").read_text())

    def test_kb_folder_names_that_break_hooks_are_refused(self) -> None:
        for name in ("my kb", 'q"kb'):
            home = Path(self.tmp.name) / name / name
            keel("init", str(home), "--mode", "local")
            code, out = keel("-C", str(home), "workspace")
            self.assertEqual(code, 1, name)
            self.assertIn("rename the folder", out)
            self.assertFalse((home.parent / ".claude").exists())

    def test_repositories_that_cannot_be_cloned_are_named(self) -> None:
        (self.root / "notes").mkdir()
        urls = (
            "https://example.com/team-kb, https://example.com/notes, https://example.com/notes.git"
        )
        config = self.kb_home / "keel.yaml"
        config.write_text(config.read_text().replace("repos: []", f"repos: [{urls}]"))
        _, out = keel("-C", str(self.kb_home), "workspace", "--check")
        self.assertIn("team-kb/ is the KB folder", out)
        self.assertIn("notes/ exists and is not a git repository", out)
        self.assertIn("another repository in keel.yaml uses notes/", out)

    def test_upgrade_refreshes_the_workspace(self) -> None:
        keel("-C", str(self.kb_home), "workspace")
        agents_md = self.root / "AGENTS.md"
        agents_md.write_text(agents_md.read_text().replace("# Workspace", "# Workspace edited"))
        self.assertEqual(keel("-C", str(self.kb_home), "upgrade", "--check")[0], 1)
        keel("-C", str(self.kb_home), "upgrade")
        self.assertNotIn("edited", agents_md.read_text())

    def test_upgrade_removes_the_workspace_files_of_a_removed_agent(self) -> None:
        keel("-C", str(self.kb_home), "workspace")
        config = self.kb_home / "keel.yaml"
        text = config.read_text()
        config.write_text(text.replace("agents: [claude, codex, antigravity]", "agents: [codex]"))
        self.assertIn("agents: [codex]", config.read_text())
        code, out = keel("-C", str(self.kb_home), "upgrade")
        self.assertEqual(code, 0, out)
        # The CLAUDE.md block of a removed agent goes in a later task.
        for rel in (".claude", ".agents/hooks.json"):
            self.assertFalse((self.root / rel).exists(), rel)
        self.assertTrue((self.root / ".codex" / "hooks.json").exists())
        self.assertTrue((self.root / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())
        self.assertEqual(keel("-C", str(self.kb_home), "workspace", "--check")[0], 0)


if __name__ == "__main__":
    unittest.main()
