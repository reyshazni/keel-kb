"""Checks that a keel 1.4.0 settings file converts once and keel's retired deny rules go."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from keel import cli, workspace
from keel.errors import KeelError
from keel.kb import Kb
from keel.own.merge import adopt
from keel.own.record import load_record, save_record

CLAUDE = ".claude/settings.json"
CODEX = ".codex/hooks.json"
AGY = ".agents/hooks.json"
MARKER = "<!-- Managed by keel. `keel workspace` writes this file from team-kb/keel.yaml. -->\n"
RETIRED = ["Edit(/AGENTS.md)", "Edit(/CLAUDE.md)"]
# What keel 1.4.0 wrote to .claude/settings.json for a KB folder named team-kb.
V14_CLAUDE: dict[str, Any] = {
    "viewMode": "focus",
    "outputStyle": "Concise",
    "permissions": {
        "allow": [
            f"Bash(keel {verb}:*)"
            for verb in "search get glossary source schema sql metric graph hints".split()
        ]
        + ["Bash(keel index)", "Bash(keel lint)", "Bash(keel lint --warnings)"]
        + ["Bash(keel stale:*)", "Bash(keel eval:*)"]
        + ["Bash(git status:*)", "Bash(git diff:*)", "Bash(git log:*)"],
        "deny": [
            "Edit(/team-kb/raw/**)",
            "Edit(/team-kb/data/**)",
            "Edit(/team-kb/.index/**)",
            "Edit(/team-kb/kb/index.md)",
            "Edit(/team-kb/kb/docs/*/INDEX*.md)",
            "Edit(/team-kb/registry.yaml)",
            "Read(.env)",
            "Read(.env.*)",
            "Bash(git push --force:*)",
            "Edit(/team-kb/AGENTS.md)",
            "Edit(/team-kb/CLAUDE.md)",
            "Edit(/team-kb/.claude/skills/kb-*/**)",
            "Edit(/team-kb/.claude/settings.json)",
            "Edit(/team-kb/.agents/skills/kb-*/**)",
            "Edit(/team-kb/.codex/hooks.json)",
            "Edit(/team-kb/.agents/hooks.json)",
            "Edit(/team-kb/.claude/settings.local.json)",
            "Edit(/team-kb/.codex/**)",
            "Edit(/team-kb/.agents/*.json)",
            "Edit(/team-kb/.mcp.json)",
            "Edit(/.claude/settings.json)",
            "Edit(/.claude/settings.local.json)",
            "Edit(/.claude/skills/kb-*/**)",
            "Edit(/.codex/**)",
            "Edit(/.agents/**)",
            "Edit(/.mcp.json)",
            *RETIRED,
        ],
    },
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash",
                "hooks": [{"type": "command", "command": "keel -C team-kb hook pre-tool"}],
            }
        ]
    },
}
V14_CODEX: dict[str, Any] = {
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Bash|apply_patch",
                "hooks": [{"type": "command", "command": "keel -C team-kb hook pre-tool"}],
            }
        ]
    }
}
V14_AGY: dict[str, Any] = {
    "keel-guard": {
        "enabled": True,
        "PreToolUse": [
            {
                "matcher": "write_file|edit_file|run_command",
                "hooks": [
                    {"type": "command", "command": "keel -C team-kb hook pre-tool", "timeout": 10}
                ],
            }
        ],
    }
}


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


def converted(settings: dict[str, Any]) -> dict[str, Any]:
    """Return the file after conversion: retired rules gone, the new rule at the end."""
    kept: dict[str, Any] = json.loads(json.dumps(settings))
    deny = [r for r in kept["permissions"]["deny"] if r not in RETIRED]
    kept["permissions"]["deny"] = [*deny, "Edit(/.keel/**)"]
    return kept


class LegacySettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def put(self, rel: str, data: dict[str, Any]) -> str:
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return text

    def load(self, rel: str) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((self.root / rel).read_text())
        return data

    def backups(self, rel: str) -> list[Path]:
        path = self.root / rel
        return sorted(path.parent.glob(f"{path.name}.keel-backup-*"))

    def as_1_4_0(self) -> None:
        (self.root / "AGENTS.md").write_text(MARKER)

    def convert(self) -> workspace.Run:
        return workspace.workspace(Kb.load(self.kb_home), check=False)

    def rename_kb(self) -> None:
        self.kb_home = self.kb_home.rename(self.root / "new-kb")

    def files(self) -> dict[str, str]:
        rels = ["AGENTS.md", "CLAUDE.md", CLAUDE, CODEX, AGY]
        return {r: (self.root / r).read_text() for r in rels if (self.root / r).exists()}

    def renamed_1_4_0(self, claude: dict[str, Any] = V14_CLAUDE) -> dict[str, str]:
        """Lay down a 1.4.0 workspace of team-kb, rename the KB folder, return the file texts."""
        self.as_1_4_0()
        (self.root / "CLAUDE.md").write_text(MARKER + "@AGENTS.md\n@team-kb/AGENTS.md\n")
        self.put(CLAUDE, claude)
        self.put(CODEX, V14_CODEX)
        self.put(AGY, V14_AGY)
        self.rename_kb()
        return self.files()

    def assert_new_name_only(self) -> None:
        for rel, text in self.files().items():
            self.assertNotIn("team-kb", text, rel)
        for rel in (CLAUDE, CODEX, AGY):
            self.assertIn("keel -C new-kb hook pre-tool", (self.root / rel).read_text(), rel)
        deny = self.load(CLAUDE)["permissions"]["deny"]
        self.assertIn("Edit(/new-kb/raw/**)", deny)
        for rule in RETIRED:
            self.assertNotIn(rule, deny)

    def test_a_renamed_kb_folder_converts_every_file_to_the_new_name(self) -> None:
        self.renamed_1_4_0()
        self.convert()
        self.assert_new_name_only()
        for rel in (CLAUDE, CODEX, AGY):
            self.assertEqual(self.backups(rel), [], rel)
        after = self.files()
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.files(), after)

    def test_a_renamed_kb_folder_keeps_user_entries_with_one_backup_per_file(self) -> None:
        user = {"env": {"TEAM": "payments"}, **json.loads(json.dumps(V14_CLAUDE))}
        user["permissions"]["allow"].append("Bash(make:*)")
        self.renamed_1_4_0(user)
        codex = {**V14_CODEX, "note": "mine"}
        self.put(CODEX, codex)
        self.convert()
        self.assert_new_name_only()
        merged = self.load(CLAUDE)
        self.assertEqual(merged["env"], {"TEAM": "payments"})
        self.assertIn("Bash(make:*)", merged["permissions"]["allow"])
        self.assertEqual(self.load(CODEX)["note"], "mine")
        self.assertEqual(len(self.backups(CLAUDE)), 1)
        self.assertEqual(len(self.backups(CODEX)), 1)
        self.assertEqual(self.backups(AGY), [])

    def test_a_crash_after_the_markdown_files_then_a_new_run_ends_as_with_no_crash(self) -> None:
        self.renamed_1_4_0()
        real = os.replace

        def fail_on_settings(src: object, dst: object) -> None:
            if Path(str(dst)).name in {"settings.json", "hooks.json"}:
                raise OSError(5, "disk error")
            real(src, dst)  # type: ignore[arg-type]

        with (
            unittest.mock.patch("os.replace", side_effect=fail_on_settings),
            self.assertRaises(KeelError),
        ):
            self.convert()
        self.assertNotIn("team-kb", (self.root / "AGENTS.md").read_text())
        self.convert()
        crashed = self.files()
        self.assert_new_name_only()
        fresh = Path(self.tmp.name) / "fresh"
        keel("init", str(fresh / "team-kb"), "--mode", "local")
        self.root, self.kb_home = fresh, fresh / "team-kb"
        self.renamed_1_4_0()
        self.convert()
        self.assertEqual(self.files(), crashed)

    def test_a_renamed_kb_folder_clears_the_file_of_an_agent_no_longer_configured(self) -> None:
        self.renamed_1_4_0()
        with (self.kb_home / "keel.yaml").open("a") as f:
            f.write("agents: [claude]\n")
        self.convert()
        self.assertFalse((self.root / CODEX).exists())
        self.assertFalse((self.root / AGY).exists())
        self.assertNotIn("team-kb", (self.root / CLAUDE).read_text())

    def test_an_old_kb_folder_that_still_has_its_keel_yaml_refuses_and_writes_nothing(self) -> None:
        self.renamed_1_4_0()
        keel("init", str(self.root / "team-kb"), "--mode", "local")
        before = self.files()
        code, out = keel("-C", str(self.kb_home), "workspace")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.files(), before)

    def test_an_unchanged_file_converts_with_no_backup_and_loses_the_retired_rules(self) -> None:
        self.as_1_4_0()
        self.put(CLAUDE, V14_CLAUDE)
        self.convert()
        self.assertEqual(self.load(CLAUDE), converted(V14_CLAUDE))
        self.assertEqual(self.backups(CLAUDE), [])
        record = load_record(self.root)
        assert record is not None
        self.assertFalse(record.legacy)
        added = record.added[CLAUDE]
        self.assertIn({"at": ["permissions", "allow"], "value": "Bash(keel search:*)"}, added)
        self.assertIn({"at": ["permissions", "deny"], "value": "Edit(/.mcp.json)"}, added)
        for rule in RETIRED:
            self.assertNotIn({"at": ["permissions", "deny"], "value": rule}, added)

    def test_a_file_with_user_entries_is_backed_up_and_the_user_entries_stay(self) -> None:
        self.as_1_4_0()
        user = json.loads(json.dumps(V14_CLAUDE))
        user = {"env": {"TEAM": "payments"}, **user}
        user["permissions"]["allow"].append("Bash(make:*)")
        original = self.put(CLAUDE, user)
        self.convert()
        merged = self.load(CLAUDE)
        self.assertEqual(merged["env"], {"TEAM": "payments"})
        self.assertEqual(merged["permissions"]["allow"][-1], "Bash(make:*)")
        self.assertEqual(merged, converted(user))
        found = self.backups(CLAUDE)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].read_text(), original)

    def test_a_rule_the_user_adds_after_conversion_stays_through_two_upgrades(self) -> None:
        self.as_1_4_0()
        self.put(CLAUDE, V14_CLAUDE)
        self.convert()
        settings = self.load(CLAUDE)
        settings["permissions"]["deny"].append("Edit(/AGENTS.md)")
        self.put(CLAUDE, settings)
        for _ in range(2):
            code, out = keel("-C", str(self.kb_home), "workspace")
            self.assertEqual(code, 0, out)
        self.assertEqual(self.load(CLAUDE), settings)

    def test_a_users_own_file_in_a_folder_keel_never_set_up_is_kept_and_backed_up(self) -> None:
        original = self.put(
            CLAUDE, {"env": {"TEAM": "payments"}, "permissions": {"allow": ["Bash(keel search:*)"]}}
        )
        self.convert()
        merged = self.load(CLAUDE)
        self.assertEqual(merged["env"], {"TEAM": "payments"})
        self.assertIn("Bash(keel search:*)", merged["permissions"]["allow"])
        found = self.backups(CLAUDE)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].read_text(), original)

    def test_unchanged_codex_and_antigravity_files_convert_with_no_backup(self) -> None:
        self.as_1_4_0()
        codex, agy = self.put(CODEX, V14_CODEX), self.put(AGY, V14_AGY)
        self.convert()
        self.assertEqual((self.root / CODEX).read_text(), codex)
        self.assertEqual((self.root / AGY).read_text(), agy)
        self.assertEqual(self.backups(CODEX) + self.backups(AGY), [])
        record = load_record(self.root)
        assert record is not None
        self.assertTrue(record.added[CODEX])
        self.assertTrue(record.added[AGY])

    def test_a_conversion_that_runs_again_after_a_crash_changes_nothing_more(self) -> None:
        self.as_1_4_0()
        user = {"env": {"TEAM": "payments"}, **V14_CLAUDE}
        self.put(CLAUDE, user)
        self.convert()
        text = (self.root / CLAUDE).read_text()
        record = load_record(self.root)
        assert record is not None
        record.legacy = True
        save_record(self.root, record)
        self.convert()
        self.assertEqual((self.root / CLAUDE).read_text(), text)
        self.assertEqual(len(self.backups(CLAUDE)), 1)
        again = load_record(self.root)
        assert again is not None
        self.assertEqual(again.added[CLAUDE], record.added[CLAUDE])
        self.assertFalse(again.legacy)

    def test_adopt_says_whether_the_file_holds_anything_besides_keels_entries(self) -> None:
        template = {"permissions": {"allow": ["Bash(keel search:*)"]}, "viewMode": "focus"}
        retired = {"permissions": {"deny": RETIRED}}
        keels = {
            "viewMode": "focus",
            "permissions": {"allow": ["Bash(keel search:*)"], "deny": ["Edit(/AGENTS.md)"]},
        }
        owned, extra = adopt(keels, [template, retired])
        self.assertFalse(extra)
        self.assertEqual(
            owned,
            [
                {"at": ["viewMode"], "value": "focus"},
                {"at": ["permissions", "allow"], "value": "Bash(keel search:*)"},
                {"at": ["permissions", "deny"], "value": "Edit(/AGENTS.md)"},
            ],
        )
        owned2, extra2 = adopt({**keels, "env": {"A": "1"}}, [template, retired])
        self.assertTrue(extra2)
        self.assertEqual(owned2, owned)


SHARED_FILES = {CLAUDE: V14_CLAUDE, CODEX: V14_CODEX, AGY: V14_AGY}


def kb_entries(settings: dict[str, Any], name: str) -> dict[str, Any]:
    """Return settings with team-kb replaced by the KB folder name."""
    data: dict[str, Any] = json.loads(json.dumps(settings).replace("team-kb", name))
    return data


class SharedSettingsTest(unittest.TestCase):
    """Two 1.4.0 workspaces link their agent settings files to one file outside both."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.homes = {n: self.base / f"{n}-workspace" / n for n in ("a-kb", "b-kb")}
        for name, home in self.homes.items():
            keel("init", str(home), "--mode", "local")
            marker = MARKER.replace("team-kb", name)
            (home.parent / "AGENTS.md").write_text(marker)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def link(self, name: str, first: str) -> None:
        """Point the agent settings files of workspace name at the shared files."""
        for rel, v14 in SHARED_FILES.items():
            shared = self.base / "shared" / rel
            if not shared.exists():
                shared.parent.mkdir(parents=True, exist_ok=True)
                shared.write_text(json.dumps(kb_entries(v14, first), indent=2) + "\n")
            path = self.homes[name].parent / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(shared)

    def upgrade(self, name: str) -> None:
        workspace.workspace(Kb.load(self.homes[name]), check=False)

    def assert_both(self) -> None:
        for rel in SHARED_FILES:
            text = (self.base / "shared" / rel).read_text()
            for name in self.homes:
                self.assertIn(f"keel -C {name} hook pre-tool", text, rel)
        deny = json.loads((self.base / "shared" / CLAUDE).read_text())["permissions"]["deny"]
        for name in self.homes:
            self.assertIn(f"Edit(/{name}/raw/**)", deny)

    def both_workspaces(self, order: tuple[str, str]) -> None:
        for name in self.homes:
            self.link(name, order[0])
        for name in order:
            self.upgrade(name)

    def test_both_workspaces_keep_their_entries_in_either_upgrade_order(self) -> None:
        for order in (("a-kb", "b-kb"), ("b-kb", "a-kb")):
            with self.subTest(order=order):
                self.tearDown()
                self.setUp()
                self.both_workspaces(order)
                self.assert_both()

    def test_a_workspace_that_drops_and_regains_claude_leaves_the_other_entries(self) -> None:
        self.both_workspaces(("a-kb", "b-kb"))
        with (self.homes["a-kb"] / "keel.yaml").open("a") as f:
            f.write("agents: [codex, antigravity]\n")
        self.upgrade("a-kb")
        self.assert_both()
        text = (
            (self.homes["a-kb"] / "keel.yaml")
            .read_text()
            .replace("agents: [codex, antigravity]\n", "")
        )
        (self.homes["a-kb"] / "keel.yaml").write_text(text)
        self.upgrade("a-kb")
        self.assert_both()

    def test_a_linked_markdown_file_that_names_another_kb_does_not_adopt_its_entries(self) -> None:
        self.both_workspaces(("a-kb", "b-kb"))
        outside = self.base / "shared" / "AGENTS.md"
        outside.write_text(MARKER.replace("team-kb", "b-kb"))
        agents = self.homes["a-kb"].parent / "AGENTS.md"
        agents.unlink()
        agents.symlink_to(outside)
        record = load_record(self.homes["a-kb"].parent)
        assert record is not None
        record.legacy = True
        save_record(self.homes["a-kb"].parent, record)
        self.upgrade("a-kb")
        self.assert_both()
