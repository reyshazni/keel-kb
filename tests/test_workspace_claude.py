"""Checks that keel workspace gives CLAUDE.md one block and keeps how Claude Code loads the rules."""

import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from keel import cli, workspace
from keel.kb import Kb
from keel.own.block import BEGIN, block_body, strip_block
from keel.own.record import RECORD, load_record
from keel.wsplan.markdown import block_status

IMPORT = "@AGENTS.md"
KB_LINES = "@team-kb/AGENTS.md\n@team-kb/AGENTS.local.md"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class ClaudeMdTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.agents = self.root / "AGENTS.md"
        self.claude = self.root / "CLAUDE.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def setup_ok(self) -> None:
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)

    def body(self, path: Path) -> str:
        found = block_body(path.read_text(), path.name)
        assert found is not None
        return found

    def decided(self) -> str | None:
        record = load_record(self.root)
        assert record is not None
        return record.claude

    def lines(self, path: Path) -> list[str]:
        return self.body(path).splitlines()

    def test_user_rules_in_agents_md_give_claude_md_an_import_block(self) -> None:
        self.agents.write_text("- use tabs\n")
        self.setup_ok()
        self.assertIn(IMPORT, self.lines(self.claude))
        self.assertIn(KB_LINES, self.body(self.claude))
        for path in (self.agents, self.claude):
            self.assertEqual(path.read_text().count(BEGIN), 1, path.name)
        self.assertEqual(self.decided(), "imports")

    def test_no_files_gives_two_files_that_hold_only_a_block(self) -> None:
        self.setup_ok()
        for path in (self.agents, self.claude):
            self.assertTrue(path.read_text().startswith(BEGIN), path.name)
            self.assertEqual(strip_block(path.read_text(), path.name), "")
        self.assertEqual(list(self.root.glob("*.keel-backup-*")), [])

    def test_only_a_claude_md_with_user_text_is_kept_and_not_imported(self) -> None:
        self.claude.write_text("my claude rules\n")
        self.setup_ok()
        self.assertEqual(len(list(self.root.glob("CLAUDE.md.keel-backup-*"))), 1)
        self.assertEqual(strip_block(self.claude.read_text(), "CLAUDE.md"), "my claude rules\n")
        self.assertIn("# Workspace", self.body(self.claude))
        self.assertNotIn(IMPORT, self.lines(self.claude))
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), "")
        self.assertEqual(self.decided(), "own")

    def test_both_files_without_an_import_each_get_a_block(self) -> None:
        self.agents.write_text("a\n")
        self.claude.write_text("c\n")
        self.setup_ok()
        for path in (self.agents, self.claude):
            self.assertEqual(path.read_text().count(BEGIN), 1, path.name)
        self.assertNotIn(IMPORT, self.lines(self.claude))
        self.assertEqual(self.decided(), "own")

    def test_a_user_import_means_the_block_holds_the_kb_lines_only(self) -> None:
        self.agents.write_text("a\n")
        self.claude.write_text(f"{IMPORT}\n")
        self.setup_ok()
        self.assertEqual(self.body(self.claude), KB_LINES)
        self.assertEqual(self.decided(), "user")

    def test_a_link_stays_a_link_and_its_target_gets_one_block(self) -> None:
        for linked, target in ((self.claude, self.agents), (self.agents, self.claude)):
            for path in (self.agents, self.claude, self.root / RECORD):
                path.unlink(missing_ok=True)
            target.write_text("shared\n")
            linked.symlink_to(target.name)
            self.setup_ok()
            self.assertTrue(linked.is_symlink(), linked.name)
            self.assertEqual(target.read_text().count(BEGIN), 1, linked.name)
            self.assertIn("team-kb/AGENTS.md", self.body(target))
            self.assertEqual(self.decided(), "own")
            self.assertEqual(self.run_keel("workspace", "--check")[0], 0)

    def test_an_import_added_later_does_not_change_an_own_decision(self) -> None:
        self.claude.write_text("mine\n")
        self.setup_ok()
        block = self.body(self.claude)
        self.claude.write_text(f"{IMPORT}\n" + self.claude.read_text())
        self.setup_ok()
        self.assertEqual(self.decided(), "own")
        self.assertEqual(self.body(self.claude), block)

    def test_an_import_removed_later_does_not_change_a_user_decision(self) -> None:
        self.claude.write_text(f"{IMPORT}\n")
        self.setup_ok()
        self.claude.write_text(self.claude.read_text().replace(f"{IMPORT}\n", "", 1))
        self.setup_ok()
        self.assertEqual(self.decided(), "user")
        self.assertEqual(self.body(self.claude), KB_LINES)

    def test_a_claude_added_later_is_decided_then_and_gets_no_import(self) -> None:
        config = self.kb_home / "keel.yaml"
        original = config.read_text()
        config.write_text(original + "agents: [codex]\n")
        self.setup_ok()
        self.assertFalse(self.claude.exists())
        self.assertIsNone(self.decided())
        self.claude.write_text("mine\n")
        config.write_text(original + "agents: [codex, claude]\n")
        self.setup_ok()
        self.assertEqual(self.decided(), "own")
        self.assertNotIn(IMPORT, self.lines(self.claude))

    def test_a_deleted_record_in_an_imports_workspace_decides_imports_again(self) -> None:
        self.agents.write_text("a\n")
        self.setup_ok()
        before = self.claude.read_text()
        (self.root / RECORD).unlink()
        self.setup_ok()
        self.assertEqual(self.decided(), "imports")
        self.assertEqual(self.claude.read_text(), before)

    def test_a_deleted_claude_md_comes_back_with_only_the_block_and_no_backup(self) -> None:
        self.setup_ok()
        self.claude.unlink()
        self.setup_ok()
        self.assertEqual(strip_block(self.claude.read_text(), "CLAUDE.md"), "")
        self.assertEqual(list(self.root.glob("*.keel-backup-*")), [])
        self.assertTrue(workspace.is_set_up(Kb.load(self.kb_home)))

    def test_an_agents_md_hidden_by_claude_local_md_leaves_a_note(self) -> None:
        self.agents.write_text("a\n")
        (self.root / "CLAUDE.local.md").write_text("private\n")
        run = workspace.workspace(Kb.load(self.kb_home), check=False)
        self.assertTrue(any("AGENTS.md" in n and "Claude Code" in n for n in run.notes), run.notes)
        self.assertEqual(self.decided(), "own")

    def test_block_status_says_ok_missing_or_changed_for_each_file(self) -> None:
        kb = Kb.load(self.kb_home)
        self.setup_ok()
        self.assertEqual(block_status(kb), {"AGENTS.md": "ok", "CLAUDE.md": "ok"})
        text = self.claude.read_text()
        self.claude.write_text(text.replace("@AGENTS.md", "@AGENTS.md EDITED"))
        self.agents.write_text("mine only\n")
        self.assertEqual(block_status(kb), {"AGENTS.md": "missing", "CLAUDE.md": "changed"})
        self.agents.unlink()
        self.assertEqual(block_status(kb)["AGENTS.md"], "missing")


if __name__ == "__main__":
    unittest.main()
