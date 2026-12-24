"""Checks that keel doctor reports a missing or changed block and the Codex limits."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli
from keel.kb import Kb
from keel.own.block import BEGIN
from keel.wsplan.checks import findings
from keel.wsplan.markdown import block_status

REPO = Path(__file__).resolve().parent.parent


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class WorkspaceChecksTest(unittest.TestCase):
    def setUp(self) -> None:
        path = f"{REPO / 'bin'}{os.pathsep}{os.environ['PATH']}"
        patch = unittest.mock.patch.dict("os.environ", {"PATH": path})
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.agents = self.root / "AGENTS.md"
        self.claude = self.root / "CLAUDE.md"

    def set_up(self, agents: str = "") -> None:
        if agents:
            config = self.kb_home / "keel.yaml"
            config.write_text(config.read_text() + f"agents: [{agents}]\n")
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 0, out)

    def warnings(self) -> list[str]:
        return [text for text, _ in findings(Kb.load(self.kb_home))]

    def doctor(self) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), "doctor")

    def test_a_healthy_workspace_has_no_warnings_and_doctor_is_ok(self) -> None:
        self.set_up()
        self.assertEqual(self.warnings(), [])
        _, out = self.doctor()
        self.assertIn("[✓] workspace team folder matches keel.yaml", out)

    def test_a_block_deleted_from_agents_md_is_reported_and_upgrade_check_fails(self) -> None:
        self.set_up()
        self.agents.write_text("my rules\n")
        self.assertEqual(self.warnings(), ["AGENTS.md: keel's block is missing"])
        _, out = self.doctor()
        self.assertRegex(
            out, r"\[!\] workspace\s+AGENTS.md: keel's block is missing\s+fix: keel workspace"
        )
        code, out = keel("-C", str(self.kb_home), "upgrade", "--check")
        self.assertEqual(code, 1, out)

    def test_both_files_deleted_reports_missing_and_not_that_the_workspace_is_not_set_up(
        self,
    ) -> None:
        self.set_up()
        self.agents.unlink()
        self.claude.unlink()
        _, out = self.doctor()
        self.assertNotIn("not set up", out)
        self.assertIn("AGENTS.md: keel's block is missing", out)

    def test_a_file_that_no_configured_agent_reads_is_not_checked(self) -> None:
        self.set_up("codex")
        self.assertFalse(self.claude.exists())
        self.assertEqual(self.warnings(), [])

    def test_claude_in_own_mode_needs_no_block_in_agents_md(self) -> None:
        self.claude.parent.mkdir(parents=True, exist_ok=True)
        self.claude.write_text("mine\n")
        self.set_up("claude")
        self.assertFalse(self.agents.exists())
        self.assertEqual(self.warnings(), [])

    def test_a_crlf_file_with_an_untouched_block_has_no_warning(self) -> None:
        self.agents.write_bytes(b"my rules\r\n")
        self.set_up()
        self.assertIn(b"\r\n", self.agents.read_bytes())
        self.assertEqual(self.warnings(), [])

    def test_an_edit_inside_the_block_is_reported_as_changed(self) -> None:
        self.set_up()
        text = self.agents.read_text()
        self.agents.write_text(text.replace(BEGIN, f"{BEGIN}\nmy own line", 1))
        self.assertEqual(self.warnings(), ["AGENTS.md: keel's block was changed"])
        _, out = self.doctor()
        self.assertIn("AGENTS.md: keel's block was changed", out)

    def test_disable_all_hooks_reports_that_the_write_guard_is_off(self) -> None:
        self.set_up()
        path = self.root / ".claude/settings.json"
        tree = json.loads(path.read_text())
        path.write_text(json.dumps({**tree, "disableAllHooks": True}))
        (line,) = self.warnings()
        self.assertIn("write guard is off", line)
        _, out = self.doctor()
        self.assertIn("write guard is off", out)

    def test_an_override_file_warns_that_codex_does_not_see_the_block(self) -> None:
        self.set_up()
        (self.root / "AGENTS.override.md").write_text("override\n")
        (line,) = self.warnings()
        self.assertIn("AGENTS.override.md", line)
        self.assertIn("Codex does not see", line)

    def test_agents_md_warns_only_above_32768_bytes(self) -> None:
        self.set_up()
        text = self.agents.read_text()
        self.agents.write_text(text + "x" * (32768 - len(text.encode())))
        self.assertEqual(self.agents.stat().st_size, 32768)
        self.assertEqual(self.warnings(), [])
        self.agents.write_text(self.agents.read_text() + "x")
        (line,) = self.warnings()
        self.assertIn("32 KiB", line)

    def test_a_workspace_that_is_not_set_up_runs_none_of_these(self) -> None:
        (self.root / "AGENTS.override.md").write_text("override\n")
        _, out = self.doctor()
        self.assertIn("not set up", out)
        self.assertNotIn("AGENTS.override.md", out)

    def test_a_broken_block_is_a_failure_with_a_fix_and_not_a_crash(self) -> None:
        self.set_up()
        self.agents.write_text(f"{BEGIN}\nhalf a block\n")
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertNotIn("crashed", out)
        self.assertRegex(out, r"\[✗\] workspace\s+AGENTS.md has a broken keel block.*\n?.*fix:")

    def test_invalid_json_in_a_settings_file_is_a_failure_and_warnings_does_not_raise(self) -> None:
        self.set_up()
        (self.root / ".claude/settings.json").write_text("{ not json")
        self.assertIsInstance(self.warnings(), list)
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertNotIn("crashed", out)
        self.assertRegex(out, r"\[✗\] workspace\s+.*settings.json")

    def test_a_claude_md_linked_to_agents_md_is_ok_and_an_edit_is_changed(self) -> None:
        self.agents.write_text("my rules\n")
        self.claude.symlink_to(self.agents.name)
        self.set_up()
        self.assertEqual(
            block_status(Kb.load(self.kb_home)), {"AGENTS.md": "ok", "CLAUDE.md": "ok"}
        )
        self.assertEqual(self.warnings(), [])
        self.assertNotIn("keel's block", self.doctor()[1])
        self.agents.write_text(self.agents.read_text().replace(BEGIN, f"{BEGIN}\nmy own line", 1))
        status = block_status(Kb.load(self.kb_home))
        self.assertEqual(status, {"AGENTS.md": "changed", "CLAUDE.md": "changed"})


if __name__ == "__main__":
    unittest.main()
