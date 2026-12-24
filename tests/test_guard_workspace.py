"""Checks that fail if the guard blocks the workspace's AGENTS.md and CLAUDE.md, or lets keel's files go."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from keel import cli
from keel.guard import check_tool_call
from keel.kb import Kb
from keel.own.record import RECORD


class GuardWorkspaceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        home = self.root / "team-kb"
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["init", str(home), "--mode", "local"])
        self.kb = Kb.load(home)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def reason(self, tool: str, **tool_input: str) -> str | None:
        return check_tool_call(self.kb, tool, dict(tool_input), self.root)

    def test_agents_may_edit_the_workspace_md_files(self) -> None:
        for name in ("AGENTS.md", "CLAUDE.md"):
            for tool in ("Write", "Edit"):
                self.assertIsNone(self.reason(tool, file_path=name), (tool, name))
            self.assertIsNone(self.reason("Bash", command=f"echo x > {name}"), name)
            self.assertIsNone(self.reason("Bash", command=f"rm {name}"), name)

    def test_keel_and_agent_files_at_the_workspace_stay_blocked(self) -> None:
        for name in (
            RECORD,
            ".claude/settings.json",
            ".claude/settings.local.json",
            ".codex/hooks.json",
            ".agents/hooks.json",
            ".mcp.json",
            ".claude/skills/kb-x/SKILL.md",
        ):
            reason = self.reason("Write", file_path=name)
            self.assertIsNotNone(reason, name)
            self.assertIn(name.lower(), (reason or "").lower())
            self.assertIsNotNone(self.reason("Bash", command=f"echo x > {name}"), name)

    def test_the_kb_files_stay_blocked(self) -> None:
        for name in ("team-kb/AGENTS.md", "team-kb/CLAUDE.md", "team-kb/raw/x.md"):
            self.assertIsNotNone(self.reason("Write", file_path=name), name)

    def test_removing_keel_folders_is_blocked(self) -> None:
        for folder in (".keel", ".claude"):
            self.assertIsNotNone(self.reason("Bash", command=f"rm -r {folder}"), folder)

    def test_code_next_to_the_kb_is_allowed(self) -> None:
        for name in ("payments-service/AGENTS.md", "payments-service/data/seed.sql"):
            self.assertIsNone(self.reason("Write", file_path=name), name)
