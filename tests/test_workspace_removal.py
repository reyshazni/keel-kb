"""Checks that taking an agent out of keel.yaml removes keel's part of its files and no more."""

import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from keel import cli, doctor, workspace
from keel.kb import Kb
from keel.own.block import block_body, strip_block
from keel.own.record import RECORD, load_record, save_record
from tests.test_legacy_md import legacy_agents, legacy_claude
from tests.test_legacy_settings import V14_CLAUDE

CLAUDE = ".claude/settings.json"
CODEX = ".codex/hooks.json"
AGY = ".agents/hooks.json"
USER_RULE = "Bash(git status:*)"
USER_HOOK = {"my-hook": {"PreToolUse": [{"matcher": "Bash", "hooks": []}]}}


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class RemovalTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.agents_md = self.root / "AGENTS.md"
        self.claude_md = self.root / "CLAUDE.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def set_agents(self, *names: str) -> None:
        config = self.kb_home / "keel.yaml"
        config.write_text(
            re.sub(r"(?m)^agents: \[.*\]$", f"agents: [{', '.join(names)}]", config.read_text())
        )

    def put(self, rel: str, data: object) -> str:
        text = data if isinstance(data, str) else json.dumps(data, indent=2) + "\n"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return text

    def load(self, rel: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((self.root / rel).read_text())
        return data

    def backups(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.glob("*keel-backup*"))

    def snapshot(self) -> dict[str, bytes]:
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts and self.kb_home not in p.parents
        }

    def upgrade(self) -> None:
        code, out = self.run_keel("upgrade")
        self.assertEqual(code, 0, out)

    def has_block(self, path: Path) -> bool:
        return block_body(path.read_text(), path.name) is not None

    def test_removing_claude_removes_its_files_and_keeps_the_rest(self) -> None:
        self.run_keel("workspace")
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertFalse(self.claude_md.exists())
        self.assertFalse((self.root / CLAUDE).exists())
        self.assertFalse((self.root / ".claude").exists())
        self.assertTrue(self.has_block(self.agents_md))
        self.assertTrue((self.root / CODEX).exists())
        self.assertTrue((self.root / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())
        record = load_record(self.root)
        assert record is not None
        self.assertNotIn(CLAUDE, record.added)
        self.assertEqual(self.run_keel("workspace", "--check")[0], 0)

    def test_removing_antigravity_takes_the_guard_and_keeps_the_user_hook(self) -> None:
        self.put(AGY, USER_HOOK)
        self.run_keel("workspace")
        self.assertIn("keel-guard", self.load(AGY))
        self.set_agents("claude", "codex")
        self.upgrade()
        self.assertEqual(self.load(AGY), USER_HOOK)
        self.assertTrue((self.root / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())

    def test_a_file_of_only_keel_entries_is_deleted_and_skills_stay(self) -> None:
        self.run_keel("workspace")
        self.set_agents("claude", "codex")
        self.upgrade()
        self.assertFalse((self.root / AGY).exists())
        self.assertTrue((self.root / ".agents" / "skills" / "kb-add" / "SKILL.md").exists())

    def test_claude_md_with_user_text_returns_to_the_original_with_no_new_backup(self) -> None:
        original = "# Mine\n- use tabs\n"
        self.claude_md.write_text(original)
        self.run_keel("workspace")
        saved = self.backups()
        self.assertEqual(len(saved), 1)
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.claude_md.read_text(), original)
        self.assertEqual(self.backups(), saved)

    def test_user_text_around_the_block_is_kept_exactly(self) -> None:
        self.run_keel("workspace")
        block = self.claude_md.read_text()
        self.claude_md.write_text("# Before\n\n" + block + "\n- after\n")
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.claude_md.read_text(), "# Before\n\n\n- after\n")

    def test_the_users_own_rule_survives_and_so_does_the_file(self) -> None:
        self.put(CLAUDE, {"permissions": {"allow": [USER_RULE]}})
        self.run_keel("workspace")
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.load(CLAUDE), {"permissions": {"allow": [USER_RULE]}})

    def test_user_env_stays_alone(self) -> None:
        self.put(CLAUDE, {"env": {"TEAM": "payments"}})
        self.run_keel("workspace")
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.load(CLAUDE), {"env": {"TEAM": "payments"}})

    def test_agents_md_block_follows_how_claude_code_loads_it(self) -> None:
        cases = {"imports": None, "user": "@AGENTS.md\n", "own": "# Mine\n"}
        for mode, text in cases.items():
            with self.subTest(mode=mode):
                self.tmp.cleanup()
                self.setUp()
                self.set_agents("claude", "codex", "antigravity")
                if text:
                    self.claude_md.write_text(text)
                self.run_keel("workspace")
                record = load_record(self.root)
                assert record is not None
                self.assertEqual(record.claude, mode)
                self.set_agents("claude")
                self.upgrade()
                self.assertEqual(self.agents_md.exists(), mode != "own")
                self.assertTrue(self.has_block(self.claude_md))

    def test_claude_alone_in_own_mode_never_creates_agents_md(self) -> None:
        self.claude_md.write_text("# Mine\n")
        self.set_agents("claude")
        self.run_keel("workspace")
        self.assertFalse(self.agents_md.exists())
        self.upgrade()
        before = self.snapshot()
        self.upgrade()
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(self.agents_md.exists())
        self.assertEqual(self.run_keel("workspace", "--check")[0], 0)

    def test_a_linked_file_keeps_its_block_while_any_agent_reads_it(self) -> None:
        self.agents_md.write_text("# Mine\n")
        self.claude_md.symlink_to(self.agents_md.name)
        self.run_keel("workspace")
        self.assertTrue(self.has_block(self.agents_md))
        for names, kept in ((("codex",), True), (("claude",), True), ((), False)):
            with self.subTest(agents=names):
                self.set_agents(*names)
                self.upgrade()
                self.assertEqual(self.has_block(self.agents_md), kept)
        self.assertEqual(self.agents_md.read_text(), "# Mine\n")
        self.assertTrue(self.claude_md.is_symlink())

    def test_adding_the_agent_back_returns_the_block_and_the_entries(self) -> None:
        self.claude_md.write_text("# Mine\n")
        self.put(CLAUDE, {"env": {"TEAM": "payments"}})
        self.run_keel("workspace")
        full = self.snapshot()
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.claude_md.read_text(), "# Mine\n")
        self.assertEqual(self.load(CLAUDE), {"env": {"TEAM": "payments"}})
        self.set_agents("claude", "codex", "antigravity")
        self.upgrade()
        self.assertEqual(self.snapshot(), full)

    def test_check_lists_the_removals_the_run_makes(self) -> None:
        self.run_keel("workspace")
        before = self.snapshot()
        self.set_agents("codex", "antigravity")
        code, _ = self.run_keel("upgrade", "--check")
        self.assertEqual(code, 1)
        self.assertEqual(self.snapshot(), before)
        listed = {c.path for c in workspace.pending(Kb.load(self.kb_home))}
        self.upgrade()
        after = self.snapshot()
        changed = {
            rel
            for rel in before.keys() | after.keys()
            if before.get(rel) != after.get(rel) and rel != RECORD
        }
        self.assertEqual(listed, changed)
        self.assertIn("CLAUDE.md", listed)
        self.assertIn(CLAUDE, listed)

    def test_a_1_4_0_workspace_loses_an_agent_before_the_first_run_of_this_keel(self) -> None:
        self.agents_md.write_text(legacy_agents())
        self.claude_md.write_text(legacy_claude())
        self.put(CLAUDE, {**V14_CLAUDE, "env": {"TEAM": "payments"}})
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertFalse(self.claude_md.exists())
        self.assertEqual(self.load(CLAUDE), {"env": {"TEAM": "payments"}})
        self.assertEqual(strip_block(self.agents_md.read_text(), "AGENTS.md"), "")
        record = load_record(self.root)
        assert record is not None
        self.assertFalse(record.legacy)
        self.assertEqual(self.run_keel("workspace", "--check")[0], 0)

    def all_backups(self) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*keel-backup*"))

    def test_a_file_of_an_unmanaged_agent_with_nothing_of_keel_is_left_alone(self) -> None:
        # One line and an empty list: formatting it would change bytes without removing anything.
        text = self.put(CODEX, '{"hooks": {"Stop": []}}')
        self.set_agents("claude")
        self.agents_md.write_text(legacy_agents())
        self.claude_md.write_text(legacy_claude())
        self.put(CLAUDE, V14_CLAUDE)
        self.upgrade()
        self.assertEqual((self.root / CODEX).read_text(), text)
        self.assertEqual(self.all_backups(), [])

    def test_a_record_with_no_entries_for_a_file_leaves_the_file_alone(self) -> None:
        self.run_keel("workspace")
        text = self.put(CODEX, '{"hooks": {"Stop": []}}')
        record = load_record(self.root)
        assert record is not None
        record.added[CODEX] = []
        save_record(self.root, record)
        self.set_agents("claude")
        self.upgrade()
        self.assertEqual((self.root / CODEX).read_text(), text)
        self.assertEqual(self.all_backups(), [])
        record = load_record(self.root)
        assert record is not None
        self.assertNotIn(CODEX, record.added)

    def test_a_linked_settings_file_stays_and_its_target_loses_keels_entries(self) -> None:
        self.put(CLAUDE, {"env": {"TEAM": "payments"}})
        self.run_keel("workspace")
        target = self.root / "shared.json"
        target.write_text((self.root / CLAUDE).read_text())
        (self.root / CLAUDE).unlink()
        (self.root / CLAUDE).symlink_to("../shared.json")
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertTrue((self.root / CLAUDE).is_symlink())
        self.assertEqual(json.loads(target.read_text()), {"env": {"TEAM": "payments"}})

    def link(self, rel: str, text: str) -> Path:
        """Make rel a link to a file in the workspace that holds text."""
        target = self.root / "shared" / Path(rel).name
        target.parent.mkdir(exist_ok=True)
        target.write_text(text)
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).symlink_to(target)
        return target

    def remove_claude(self) -> list[str]:
        """Remove claude, and return what a second run would change."""
        self.set_agents("codex", "antigravity")
        self.upgrade()
        return [c.path for c in workspace.pending(Kb.load(self.kb_home))]

    def test_a_linked_claude_md_stays_and_its_target_is_emptied(self) -> None:
        target = self.link("CLAUDE.md", "")
        self.run_keel("workspace")
        self.assertIn("BEGIN:keel", target.read_text())
        self.assertEqual(self.remove_claude(), [])
        self.assertTrue(self.claude_md.is_symlink())
        self.assertEqual(target.read_text(), "")

    def test_a_linked_settings_file_with_only_keel_entries_is_left_as_empty_json(self) -> None:
        target = self.link(CLAUDE, "")
        self.run_keel("workspace")
        self.assertEqual(self.remove_claude(), [])
        self.assertTrue((self.root / CLAUDE).is_symlink())
        self.assertEqual(target.read_text(), "{}\n")

    def test_a_linked_claude_md_with_user_text_keeps_only_that_text(self) -> None:
        target = self.link("CLAUDE.md", "# Mine\n")
        self.run_keel("workspace")
        self.assertEqual(self.remove_claude(), [])
        self.assertTrue(self.claude_md.is_symlink())
        self.assertEqual(target.read_text(), "# Mine\n")

    def test_a_linked_settings_file_with_user_entries_keeps_only_those(self) -> None:
        target = self.link(CLAUDE, json.dumps({"env": {"TEAM": "payments"}}))
        self.run_keel("workspace")
        self.assertEqual(self.remove_claude(), [])
        self.assertTrue((self.root / CLAUDE).is_symlink())
        self.assertEqual(json.loads(target.read_text()), {"env": {"TEAM": "payments"}})

    def test_check_lists_the_paths_a_link_removal_changes(self) -> None:
        self.link("CLAUDE.md", "")
        self.link(CLAUDE, "")
        self.run_keel("workspace")
        before = self.snapshot()
        self.set_agents("codex", "antigravity")
        listed = {c.path for c in workspace.pending(Kb.load(self.kb_home))}
        for flags in ((), ("--diff",)):
            _, out = self.run_keel("workspace", "--check", *flags)
            self.assertIn("emptied: CLAUDE.md", out)
            self.assertNotIn("removed: CLAUDE.md", out)
        self.assertEqual(self.snapshot(), before)
        self.upgrade()
        after = self.snapshot()
        changed = {
            rel
            for rel in before.keys() | after.keys()
            if before.get(rel) != after.get(rel) and rel != RECORD and not rel.startswith("shared")
        }
        self.assertEqual(listed, changed)
        self.assertLessEqual({"CLAUDE.md", CLAUDE}, listed)

    def share(self, md: str = "", settings: str = "") -> tuple[Path, Path, Path]:
        """Link CLAUDE.md and the settings file of two workspaces to files outside both."""
        outside = Path(self.tmp.name) / "shared-outside"
        outside.mkdir()
        md_target, settings_target = outside / "CLAUDE.md", outside / "settings.json"
        md_target.write_text(md)
        settings_target.write_text(settings)
        other = Path(self.tmp.name) / "other-team"
        other_kb = other / "other-kb"
        keel("init", str(other_kb), "--mode", "local")
        for root in (self.root, other):
            (root / ".claude").mkdir(parents=True, exist_ok=True)
            (root / "CLAUDE.md").symlink_to(md_target)
            (root / CLAUDE).symlink_to(settings_target)
        # The other workspace goes first, so its hook is the first keel hook in the shared file.
        keel("-C", str(other_kb), "workspace")
        self.run_keel("workspace")
        return md_target, settings_target, other_kb

    def link_notes(self, *targets: Path) -> list[str]:
        """Return the notes of a run that name one of the targets."""
        notes = workspace.plan(Kb.load(self.kb_home))[0].notes
        return [n for n in notes if any(str(t.resolve()) in n for t in targets)]

    def test_removing_claude_leaves_files_that_another_workspace_links_to(self) -> None:
        md, settings, other_kb = self.share()
        before = {p: p.read_bytes() for p in (md, settings)}
        self.set_agents("codex", "antigravity")
        self.assertEqual(len(self.link_notes(md, settings)), 2)
        listed = {c.path for c in workspace.pending(Kb.load(self.kb_home))}
        self.assertFalse({"CLAUDE.md", CLAUDE} & listed)
        self.upgrade()
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertTrue(self.claude_md.is_symlink())
        self.assertTrue((self.root / CLAUDE).is_symlink())
        self.assertEqual(len(self.link_notes(md, settings)), 2)  # a second run, the same notes
        self.assertFalse(
            {"CLAUDE.md", CLAUDE} & {c.path for c in workspace.pending(Kb.load(self.kb_home))}
        )
        self.upgrade()
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        bin_dir = str(Path(sys.executable).parent)
        with mock.patch.dict(os.environ, {"PATH": bin_dir + os.pathsep + os.environ["PATH"]}):
            report, _ = doctor.doctor(other_kb, other_kb)
        self.assertIn("claude: the workspace hook blocks", report)

    def test_the_note_stops_when_the_user_removes_keels_part_by_hand(self) -> None:
        md, settings, _ = self.share()
        self.set_agents("codex", "antigravity")
        self.upgrade()
        md.write_text("")
        settings.write_text("{}\n")
        self.assertEqual(self.link_notes(md, settings), [])
        self.upgrade()
        self.assertEqual(self.link_notes(md, settings), [])
        record = load_record(self.root)
        assert record is not None
        self.assertNotIn(CLAUDE, record.added)

    def test_the_agent_added_back_and_removed_on_real_files_loses_keels_part(self) -> None:
        md, settings, _ = self.share()
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.set_agents("claude", "codex", "antigravity")
        self.upgrade()
        for rel, target in (("CLAUDE.md", md), (CLAUDE, settings)):
            (self.root / rel).unlink()
            (self.root / rel).write_text(target.read_text())
        self.set_agents("codex", "antigravity")
        self.upgrade()
        self.assertFalse(self.claude_md.exists())
        self.assertNotIn("keel -C team-kb hook", (self.root / CLAUDE).read_text())

    def test_user_text_and_entries_in_the_shared_files_stay_byte_equal(self) -> None:
        md, settings, _ = self.share("# Mine\n", json.dumps({"env": {"TEAM": "payments"}}))
        before = {p: p.read_bytes() for p in (md, settings)}
        self.assertEqual(len(self.remove_claude()), 0)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual(len(self.link_notes(md, settings)), 2)

    def test_a_1_4_0_workspace_with_shared_links_keeps_the_files_and_the_entries(self) -> None:
        outside = Path(self.tmp.name) / "shared-outside"
        outside.mkdir()
        md, settings = outside / "CLAUDE.md", outside / "settings.json"
        md.write_text(legacy_claude())
        settings.write_text(json.dumps({**V14_CLAUDE, "env": {"TEAM": "payments"}}))
        self.agents_md.write_text(legacy_agents())
        self.claude_md.symlink_to(md)
        (self.root / ".claude").mkdir()
        (self.root / CLAUDE).symlink_to(settings)
        before = {p: p.read_bytes() for p in (md, settings)}
        self.set_agents("codex", "antigravity")
        self.assertEqual(len(self.link_notes(md, settings)), 2)
        self.upgrade()
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        self.assertEqual(len(self.link_notes(settings)), 1)
        record = load_record(self.root)
        assert record is not None
        self.assertTrue(record.added[CLAUDE])


if __name__ == "__main__":
    unittest.main()
