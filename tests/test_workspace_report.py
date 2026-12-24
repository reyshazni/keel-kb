"""Checks that keel workspace and keel upgrade print backups, notes, warnings."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from keel import cli
from keel.own.block import BEGIN
from tests.test_legacy_md import legacy_agents, legacy_claude


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class WorkspaceReportTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.agents = self.root / "AGENTS.md"
        self.claude = self.root / "CLAUDE.md"

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def backups(self) -> list[Path]:
        return sorted(self.root.glob("*.keel-backup-*"))

    def compare_lines(self, out: str) -> list[str]:
        """Return the note lines that tell the user to compare the rules in a file."""
        notes = [line for line in out.splitlines() if "has the user's own rules" in line]
        return [line for line in notes if "ompare" in line]

    def test_first_run_on_a_user_agents_md_prints_its_backup_and_the_compare_line(self) -> None:
        self.agents.write_text("my rules\n")
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        (backup,) = self.backups()
        self.assertIn(backup.name, out)
        self.assertEqual(backup.read_text(), "my rules\n")
        self.assertTrue(any("AGENTS.md" in line for line in self.compare_lines(out)), out)

    def test_check_says_a_backup_would_be_made_and_creates_nothing(self) -> None:
        self.agents.write_text("my rules\n")
        code, out = self.run_keel("workspace", "--check")
        self.assertEqual(code, 1, out)
        (line,) = [x for x in out.splitlines() if x.endswith("AGENTS.md") and "backup" in x]
        self.assertIn("backup", line)
        self.assertEqual(self.backups(), [])
        self.assertEqual(self.agents.read_text(), "my rules\n")

    def test_a_1_4_0_conversion_with_user_lines_names_each_file_to_check(self) -> None:
        self.agents.write_text(legacy_agents() + "my agents rule\n")
        self.claude.write_text(legacy_claude() + "my claude rule\n")
        code, out = self.run_keel("upgrade", "--check")
        self.assertEqual(code, 1, out)
        self.assertEqual(
            len([x for x in out.splitlines() if "backup" in x and "would" in x]), 2, out
        )
        self.assertEqual(self.backups(), [])
        code, out = self.run_keel("upgrade")
        self.assertEqual(code, 0, out)
        lines = self.compare_lines(out)
        for name in ("AGENTS.md", "CLAUDE.md"):
            self.assertEqual(len([x for x in lines if name in x]), 1, out)
            self.assertIn(f"{name}.keel-backup-", out)
        self.assertEqual(len(self.backups()), 2)

    def test_each_warning_is_printed_by_workspace_and_by_upgrade(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        path = self.root / ".claude/settings.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "disableAllHooks": True}))
        (self.root / "AGENTS.override.md").write_text("override\n")
        self.agents.write_text(self.agents.read_text() + "x" * 32768)
        for command in ("workspace", "upgrade"):
            with self.subTest(command=command):
                _, out = self.run_keel(command)
                self.assertIn("disableAllHooks", out)
                self.assertIn("AGENTS.override.md", out)
                self.assertIn("32 KiB", out)

    def test_an_agents_md_hidden_by_claude_local_md_prints_the_claude_code_notice(self) -> None:
        self.agents.write_text("a\n")
        (self.root / "CLAUDE.local.md").write_text("private\n")
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertTrue(any("Claude Code" in x and "AGENTS.md" in x for x in out.splitlines()), out)

    def test_a_run_that_makes_no_backup_prints_no_backup_line(self) -> None:
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertNotIn("backup", out)
        self.assertEqual(self.backups(), [])

    def test_exit_codes_check_with_changes_1_without_0_and_a_broken_block_1(self) -> None:
        self.assertEqual(self.run_keel("workspace", "--check")[0], 1)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(self.run_keel("workspace", "--check")[0], 0)
        self.agents.write_text(f"{BEGIN}\nnever closed\n")
        self.assertEqual(self.run_keel("workspace", "--check")[0], 1)

    def stale_block_after_a_non_utf8_byte(self) -> bytes:
        """Set up the workspace, then put a raw 0xE9 line and a stale block line in AGENTS.md."""
        self.assertEqual(self.run_keel("workspace")[0], 0)
        begin = BEGIN.encode() + b"\n"
        data = b"caf\xe9 rule\n" + self.agents.read_bytes().replace(begin, begin + b"stale\n", 1)
        self.agents.write_bytes(data)
        return data

    def run_utf8(self, *argv: str) -> subprocess.CompletedProcess[bytes]:
        """Run keel in a real process whose stdout is strict UTF-8, as a terminal or a pipe is."""
        env = {**os.environ, "PYTHONIOENCODING": "utf-8:strict"}
        cmd = [sys.executable, "-m", "keel", "-C", str(self.kb_home), *argv]
        return subprocess.run(cmd, env=env, capture_output=True, check=False)

    def test_upgrade_prints_a_diff_that_holds_a_non_utf8_byte_and_keeps_the_byte(self) -> None:
        self.stale_block_after_a_non_utf8_byte()
        done = self.run_utf8("upgrade")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(b"error", done.stderr.lower())
        self.assertIn(b"stale", done.stdout)
        self.assertTrue(self.agents.read_bytes().startswith(b"caf\xe9 rule\n"))
        self.assertNotIn(b"stale", self.agents.read_bytes())

    def test_check_diff_prints_a_diff_that_holds_a_non_utf8_byte(self) -> None:
        data = self.stale_block_after_a_non_utf8_byte()
        done = self.run_utf8("workspace", "--check", "--diff")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(done.stderr, b"")
        self.assertIn(b"stale", done.stdout)
        self.assertEqual(self.agents.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
