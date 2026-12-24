"""Checks that upgrade and workspace keep user text, list their changes, and refuse first."""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli
from keel.agents import AGENTS
from keel.own.block import block_body, strip_block
from keel.own.record import RECORD, Record, save_record
from keel.own.safeio import read_text, write_text
from keel.project import managed_files
from tests.test_workspace import GIT_ENV

CLAUDE_SETTINGS = ".claude/settings.json"
USER_HOOK = {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo mine"}]}
USER_SETTINGS = {
    "model": "my-model",
    "permissions": {"allow": ["Bash(ls)", "Bash(cat)"], "deny": ["Bash(rm)"]},
    "hooks": {"PreToolUse": [USER_HOOK]},
}
BEGIN = b"<!-- BEGIN:keel -->"
END = b"<!-- END:keel -->"
USER_CLAUDE = b"\xef\xbb\xbfmy claude rules\r\nsecond line\r\n"
USER_AGENTS = b"my rules\nlast line \xff has no final newline"
BROKEN_BLOCK = b"my rules\n<!-- BEGIN:keel -->\nnever closed\n"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class UpgradeWorkspaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.claude_md = self.root / "CLAUDE.md"
        self.agents_md = self.root / "AGENTS.md"
        self.settings = self.root / CLAUDE_SETTINGS

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def put_user_files(self, agents_md: bytes = USER_AGENTS) -> None:
        self.claude_md.write_bytes(USER_CLAUDE)
        self.agents_md.write_bytes(agents_md)
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        self.settings.write_text(json.dumps(USER_SETTINGS))

    def set_agents(self, *names: str) -> None:
        config = self.kb_home / "keel.yaml"
        config.write_text(
            re.sub(r"(?m)^agents: \[.*\]$", f"agents: [{', '.join(names)}]", config.read_text())
        )

    def snapshot(self) -> dict[str, str]:
        """Hash every file under the workspace, the KB folder included."""
        return {
            str(p.relative_to(self.root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts
        }

    def assert_user_bytes_kept(self, path: Path, user: bytes, eol: bytes, *, block: bool) -> None:
        """Compare with the literal fixture bytes: the user text, then keel's block or nothing."""
        data = path.read_bytes()
        if block:
            self.assertEqual(data[: len(user)], user, path.name)
            rest = data[len(user) :]
            self.assertTrue(rest.startswith(eol + BEGIN + eol), (path.name, rest[:40]))
            self.assertTrue(rest.endswith(END + eol), (path.name, rest[-40:]))
            self.assertEqual(rest.count(BEGIN), 1)
        else:
            self.assertEqual(data, user, path.name)

    def assert_settings_kept(self, *, keel_entries: bool) -> None:
        """Compare the user's entries and their order with the literal fixture."""
        data = json.loads(self.settings.read_text())
        if not keel_entries:
            self.assertEqual(json.dumps(data), json.dumps(USER_SETTINGS))
            return
        self.assertEqual(list(data)[:3], ["model", "permissions", "hooks"])
        self.assertEqual(data["model"], "my-model")
        self.assertEqual(data["permissions"]["allow"][:2], ["Bash(ls)", "Bash(cat)"])
        self.assertEqual(data["permissions"]["deny"][:1], ["Bash(rm)"])
        self.assertEqual(data["hooks"]["PreToolUse"][0], USER_HOOK)
        self.assertGreater(len(data["hooks"]["PreToolUse"]), 1)

    def clone_source(self) -> Path:
        src = Path(self.tmp.name) / "src" / "payments-service"
        src.mkdir(parents=True)
        (src / "README.md").write_text("# svc\n")
        git = ["git", "-C", str(src)]
        with unittest.mock.patch.dict(os.environ, GIT_ENV):
            subprocess.run([*git, "init", "-q"], check=True)
            subprocess.run([*git, "add", "-A"], check=True)
            subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
        config = self.kb_home / "keel.yaml"
        config.write_text(config.read_text().replace("repos: []", f"repos: [{src}]"))
        return src

    def assert_refused_and_unchanged(self, code: int, out: str, before: dict[str, str]) -> None:
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.root / "payments-service").exists())

    def test_user_text_survives_the_four_commands_and_a_second_run_changes_nothing(self) -> None:
        self.put_user_files()
        steps = [
            (AGENTS, ("workspace",)),
            (AGENTS, ("upgrade",)),
            (tuple(a for a in AGENTS if a != "claude"), ("upgrade",)),
            (AGENTS, ("upgrade",)),
        ]
        for agents, argv in steps:
            self.set_agents(*agents)
            code, out = self.run_keel(*argv)
            self.assertEqual(code, 0, out)
            with_claude = "claude" in agents
            self.assert_user_bytes_kept(self.claude_md, USER_CLAUDE, b"\r\n", block=with_claude)
            self.assert_user_bytes_kept(self.agents_md, USER_AGENTS, b"\n", block=True)
            self.assert_settings_kept(keel_entries=with_claude)
            after = self.snapshot()
            code, out = self.run_keel(*argv)
            self.assertEqual((code, self.snapshot()), (0, after), (agents, argv, out))

    @staticmethod
    def changed_paths(before: dict[str, str], after: dict[str, str]) -> set[str]:
        """Paths added, deleted, or edited. The record and backups are not listed by --check."""
        return {
            p
            for p in before.keys() | after.keys()
            if before.get(p) != after.get(p) and p != RECORD and ".keel-backup-" not in p
        }

    @staticmethod
    def upgrade_listed(out: str) -> set[str]:
        found = re.findall(r"(?m)^(?:--- a/|removed: |new file: )(.+)$", out)
        return {p[3:] if p.startswith("../") else f"team-kb/{p}" for p in found}

    def test_check_lists_the_paths_the_run_changes(self) -> None:
        self.put_user_files()
        before = self.snapshot()
        code, out = self.run_keel("workspace", "--check")
        self.assertEqual(code, 1, out)
        listed = {line.split(": ", 1)[1] for line in out.splitlines() if ": " in line}
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(listed, self.changed_paths(before, self.snapshot()))

        # Upgrade lists KB files and workspace files together.
        skill = next(iter(managed_files("local", AGENTS)))
        (self.kb_home / skill).unlink()
        write_text(self.agents_md, read_text(self.agents_md).replace("# Workspace", "# Mine"))
        before = self.snapshot()
        code, out = self.run_keel("upgrade", "--check")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.run_keel("upgrade")[0], 0)
        self.assertEqual(self.upgrade_listed(out), self.changed_paths(before, self.snapshot()))

    def test_check_lists_the_paths_a_run_deletes_when_an_agent_is_removed(self) -> None:
        self.put_user_files()
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.set_agents(*(a for a in AGENTS if a != "claude"))
        before = self.snapshot()
        code, out = self.run_keel("upgrade", "--check")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.run_keel("upgrade")[0], 0)
        after = self.snapshot()
        deleted = before.keys() - after.keys()
        self.assertTrue(deleted, "removing an agent must delete files")
        self.assertEqual(self.upgrade_listed(out), self.changed_paths(before, after))
        self.assertLessEqual(deleted, self.upgrade_listed(out))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_broken_block_stops_workspace_before_any_clone_or_write(self) -> None:
        self.put_user_files(BROKEN_BLOCK)
        self.clone_source()
        before = self.snapshot()
        code, out = self.run_keel("workspace")
        self.assert_refused_and_unchanged(code, out, before)

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_a_user_skill_named_like_a_keel_skill_stops_workspace_before_any_clone(self) -> None:
        self.put_user_files()
        skill = self.root / ".claude" / "skills" / "kb-add" / "SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("my own skill\n")
        self.clone_source()
        before = self.snapshot()
        code, out = self.run_keel("workspace")
        self.assert_refused_and_unchanged(code, out, before)

    def test_invalid_hooks_json_stops_upgrade_before_any_kb_or_workspace_write(self) -> None:
        self.put_user_files()
        self.assertEqual(self.run_keel("workspace")[0], 0)
        (self.root / ".codex" / "hooks.json").write_text("{not json")
        (self.kb_home / next(iter(managed_files("local", AGENTS)))).unlink()
        write_text(self.agents_md, read_text(self.agents_md).replace("# Workspace", "# Mine"))
        before = self.snapshot()
        code, out = self.run_keel("upgrade")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)

    def test_an_edit_inside_the_block_shows_in_check_and_is_restored_outside_text_stays(
        self,
    ) -> None:
        self.put_user_files()
        self.assertEqual(self.run_keel("workspace")[0], 0)
        body = block_body(read_text(self.agents_md), "AGENTS.md")
        text = read_text(self.agents_md)
        write_text(self.agents_md, text.replace("# Workspace", "# Workspace TAMPERED"))
        code, out = self.run_keel("workspace", "--check", "--diff")
        self.assertEqual(code, 1, out)
        self.assertIn("TAMPERED", out)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        restored = read_text(self.agents_md)
        self.assertEqual(block_body(restored, "AGENTS.md"), body)
        self.assertEqual(restored, text)
        self.assertEqual(
            strip_block(restored, "AGENTS.md").encode("utf-8", "surrogateescape"), USER_AGENTS
        )

    def test_a_second_kb_is_refused_even_after_both_md_files_are_deleted(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        other = self.root / "client-kb"
        keel("init", str(other), "--mode", "local")
        self.agents_md.unlink()
        self.claude_md.unlink()
        code, out = keel("-C", str(other), "workspace")
        self.assertEqual(code, 1, out)
        self.assertIn("team-kb", out)

    def stale_kb_file(self, kb_home: Path) -> None:
        """Delete a managed KB file, so that upgrade has a KB file to write back."""
        (kb_home / next(iter(managed_files("local", AGENTS)))).unlink()

    def test_upgrade_in_a_workspace_with_an_unsafe_folder_name_refuses_before_any_write(
        self,
    ) -> None:
        kb_home = self.root / "my kb"
        keel("init", str(kb_home), "--mode", "local")
        save_record(self.root, Record(kb="my kb"))
        self.stale_kb_file(kb_home)
        before = self.snapshot()
        code, out = keel("-C", str(kb_home), "upgrade")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)

    def test_upgrade_in_the_home_folder_refuses_before_any_write(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.stale_kb_file(self.kb_home)
        before = self.snapshot()
        with unittest.mock.patch.object(Path, "home", return_value=self.root.resolve()):
            code, out = self.run_keel("upgrade")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()
