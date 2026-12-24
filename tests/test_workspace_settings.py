"""Checks that keel workspace merges into the agent settings files and keeps what the user has."""

import contextlib
import errno
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from keel import cli
from keel.errors import KeelError
from keel.kb import today
from keel.own.record import load_record
from keel.own.safeio import write_text

CLAUDE = ".claude/settings.json"
CODEX = ".codex/hooks.json"
AGY = ".agents/hooks.json"
KEEL_HOOK = "keel -C team-kb hook pre-tool"
USER_HOOK = {"matcher": "Bash", "hooks": [{"type": "command", "command": "my-linter"}]}
USER_CLAUDE = {
    "env": {"TEAM": "payments"},
    "outputStyle": "Verbose",
    "permissions": {"allow": ["Bash(make:*)"]},
    "hooks": {"PreToolUse": [USER_HOOK]},
}


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


def commands(settings: dict[str, Any]) -> list[str]:
    """Return the hook commands, in the Claude and Codex shape or the Antigravity shape."""
    node = settings.get("hooks") or settings["keel-guard"]
    return [h["command"] for group in node["PreToolUse"] for h in group["hooks"]]


class SettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def put(self, rel: str, data: object) -> str:
        text = data if isinstance(data, str) else json.dumps(data, indent=2) + "\n"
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

    def snapshot(self) -> dict[str, bytes]:
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.parts
        }

    def stray_temp_files(self) -> list[Path]:
        return sorted(self.root.rglob(".*.keel-*"))

    def test_a_lone_surrogate_escape_keeps_its_value_and_the_run_finishes(self) -> None:
        for escape, raw in (("\\ud83d", b"\xed\xa0\xbd"), ("\\udc80", b"\x80")):
            with self.subTest(escape=escape):
                self.put(CLAUDE, f'{{"x": "{escape}"}}\n')
                code, out = self.run_keel("workspace")
                self.assertEqual(code, 0, out)
                data = (self.root / CLAUDE).read_bytes()
                self.assertNotIn(raw, data)
                data.decode("utf-8")  # strict: the file is valid UTF-8
                settings = self.load(CLAUDE)
                self.assertEqual(settings["x"], json.loads(f'"{escape}"'))
                self.assertIn(KEEL_HOOK, commands(settings))
                self.assertEqual(self.stray_temp_files(), [])

    def test_plain_non_ascii_text_is_written_as_text_not_as_an_escape(self) -> None:
        self.put(CLAUDE, '{"x": "caf\u00e9"}\n')
        self.assertEqual(self.run_keel("workspace")[0], 0)
        text = (self.root / CLAUDE).read_bytes().decode("utf-8")
        self.assertIn('"café"', text)
        self.assertNotIn("\\u00e9", text)

    def test_a_settings_file_with_a_non_utf8_byte_is_refused_before_any_write(self) -> None:
        path = self.root / CLAUDE
        path.parent.mkdir(parents=True)
        path.write_bytes(b'{"x": "caf\xe9"}\n')
        before = self.snapshot()
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 1, out)
        self.assertIn(CLAUDE, out)
        self.assertEqual(self.snapshot(), before)

    def test_write_text_that_fails_while_encoding_leaves_the_file_and_no_temp_file(self) -> None:
        path = self.root / "f.json"
        path.write_text("old")
        with self.assertRaises((KeelError, UnicodeError)):
            write_text(path, "\ud83d")
        self.assertEqual(path.read_text(), "old")
        self.assertEqual(self.stray_temp_files(), [])

    def test_user_settings_survive_and_keel_adds_its_own(self) -> None:
        original = self.put(CLAUDE, USER_CLAUDE)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        merged = self.load(CLAUDE)
        for key in ("env", "outputStyle"):
            self.assertEqual(merged[key], USER_CLAUDE[key])
        self.assertEqual(list(merged)[:4], ["env", "outputStyle", "permissions", "hooks"])
        self.assertEqual(merged["permissions"]["allow"][0], "Bash(make:*)")
        self.assertIn("Bash(keel search:*)", merged["permissions"]["allow"])
        self.assertIn("Edit(/team-kb/raw/**)", merged["permissions"]["deny"])
        self.assertEqual(commands(merged), ["my-linter", KEEL_HOOK])
        found = self.backups(CLAUDE)
        self.assertEqual([p.name for p in found], [f"settings.json.keel-backup-{today():%Y%m%d}"])
        self.assertEqual(found[0].read_text(), original)
        record = load_record(self.root)
        assert record is not None
        added = record.added[CLAUDE]
        self.assertIn({"at": ["permissions", "deny"], "value": "Edit(/.mcp.json)"}, added)
        self.assertIn({"at": ["permissions", "allow"], "value": "Bash(keel search:*)"}, added)
        self.assertIn(CLAUDE, record.touched)

    def test_second_run_changes_nothing_and_makes_no_second_backup(self) -> None:
        self.put(CLAUDE, USER_CLAUDE)
        self.run_keel("workspace")
        before = self.snapshot()
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.run_keel("workspace", "--check")[0], 0)

    def test_a_file_the_user_puts_over_keels_gets_one_backup_and_no_second(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        mine = self.put(CLAUDE, USER_CLAUDE)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual([p.read_text() for p in self.backups(CLAUDE)], [mine])
        settings = self.load(CLAUDE)
        settings["hooks"]["PreToolUse"].pop()
        self.put(CLAUDE, settings)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(len(self.backups(CLAUDE)), 1)

    def test_a_changed_template_rewrites_keels_own_file_without_a_backup(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        settings = self.load(CLAUDE)
        settings["permissions"]["deny"].pop()
        settings["hooks"]["PreToolUse"].pop()
        self.put(CLAUDE, settings)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(commands(self.load(CLAUDE)), [KEEL_HOOK])
        self.assertEqual(self.backups(CLAUDE), [])

    def test_a_failed_write_leaves_the_file_and_the_record_as_they_were(self) -> None:
        self.put(CLAUDE, USER_CLAUDE)
        self.run_keel("workspace")
        settings = self.load(CLAUDE)
        settings["hooks"]["PreToolUse"].pop()
        text = self.put(CLAUDE, settings)
        record = load_record(self.root)
        assert record is not None
        real = os.replace

        def fail(src: Any, dst: Any, *args: Any, **kwargs: Any) -> None:  # noqa: ANN401
            if Path(dst).name == "settings.json":
                raise OSError(errno.EIO, "disk error")
            real(src, dst, *args, **kwargs)

        with unittest.mock.patch("os.replace", fail):
            code, _ = self.run_keel("workspace")
        self.assertEqual(code, 1)
        self.assertEqual((self.root / CLAUDE).read_text(), text)
        after = load_record(self.root)
        assert after is not None
        self.assertEqual(after.added, record.added)

    def test_a_linked_settings_file_stays_a_link_and_its_target_is_merged(self) -> None:
        shared = Path(self.tmp.name) / "shared" / "settings.json"
        shared.parent.mkdir()
        shared.write_text(json.dumps(USER_CLAUDE, indent=2) + "\n")
        (self.root / ".claude").mkdir()
        (self.root / CLAUDE).symlink_to(shared)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertTrue((self.root / CLAUDE).is_symlink())
        self.assertIn(KEEL_HOOK, commands(json.loads(shared.read_text())))
        self.assertIn(str(shared.resolve()), out)

    def test_a_missing_settings_file_is_created_with_keel_entries_and_no_backup(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(commands(self.load(CLAUDE)), [KEEL_HOOK])
        self.assertEqual(self.backups(CLAUDE), [])
        self.assertFalse((self.root / ".codex" / "config.toml").exists())

    def test_codex_and_antigravity_hook_files_keep_the_users_hook(self) -> None:
        self.put(CODEX, {"hooks": {"PreToolUse": [USER_HOOK]}})
        self.put(AGY, {"keel-guard": {"enabled": True, "PreToolUse": [USER_HOOK]}})
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertEqual(commands(self.load(CODEX)), ["my-linter", KEEL_HOOK])
        self.assertEqual(commands(self.load(AGY)), ["my-linter", KEEL_HOOK])

    def test_invalid_json_stops_the_run_and_names_the_file(self) -> None:
        self.put(CODEX, "{ not json")
        before = self.snapshot()
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 1)
        self.assertIn(CODEX, out)
        self.assertEqual(self.snapshot(), before)

    def test_a_hooks_list_stops_the_run_and_names_the_file(self) -> None:
        self.put(CLAUDE, {"hooks": []})
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 1)
        self.assertIn(CLAUDE, out)
        self.assertFalse((self.root / AGY).exists())

    def test_codex_config_toml_is_left_alone(self) -> None:
        self.put(".codex/config.toml", 'model = "x"\n')
        self.run_keel("workspace")
        self.assertEqual((self.root / ".codex/config.toml").read_text(), 'model = "x"\n')

    def test_disable_all_hooks_stays_as_the_user_set_it(self) -> None:
        self.put(CLAUDE, {"disableAllHooks": True})
        self.run_keel("workspace")
        self.assertTrue(self.load(CLAUDE)["disableAllHooks"] is True)

    def test_deny_rules_protect_agent_files_but_not_the_workspace_markdown(self) -> None:
        self.run_keel("workspace")
        deny = self.load(CLAUDE)["permissions"]["deny"]
        for rule in ("Edit(/.mcp.json)", "Edit(/.keel/**)", "Edit(/.claude/settings.json)"):
            self.assertIn(rule, deny)
        for rule in ("Edit(/AGENTS.md)", "Edit(/CLAUDE.md)"):
            self.assertNotIn(rule, deny)

    def test_a_second_user_hook_leaves_keels_hook_entry_as_it_was(self) -> None:
        self.run_keel("workspace")
        settings = self.load(CLAUDE)
        keel_entry = json.dumps(settings["hooks"]["PreToolUse"][0])
        settings["hooks"]["PreToolUse"].append(USER_HOOK)
        self.put(CLAUDE, settings)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        found = self.load(CLAUDE)["hooks"]["PreToolUse"]
        self.assertEqual(json.dumps(found[0]), keel_entry)
        self.assertEqual(len(found), 2)

    def test_a_deleted_guard_hook_is_listed_and_added_back(self) -> None:
        self.run_keel("workspace")
        settings = self.load(CLAUDE)
        settings["hooks"]["PreToolUse"] = []
        self.put(CLAUDE, settings)
        code, out = self.run_keel("workspace", "--check")
        self.assertEqual((code, out.strip()), (1, f"change: {CLAUDE}"))
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertIn(KEEL_HOOK, commands(self.load(CLAUDE)))

    def test_a_user_folder_named_like_a_keel_skill_is_refused(self) -> None:
        self.put(".claude/skills/kb-add/SKILL.md", "my own skill\n")
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 1)
        self.assertIn(".claude/skills/kb-add/SKILL.md", out)


if __name__ == "__main__":
    unittest.main()
