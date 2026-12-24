"""Checks that keel replaces a file only when keel generated it."""

import json
import tempfile
import unittest
from pathlib import Path

from keel.project import keel_wrote
from tests.test_project import keel


def new_kb(tmp: str) -> Path:
    home = Path(tmp) / "kb"
    keel("init", str(home), "--mode", "local")
    return home


class OwnershipTest(unittest.TestCase):
    def test_edited_keel_file_is_still_keels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = new_kb(tmp)
            claude = home / "CLAUDE.md"
            original = claude.read_text()
            claude.write_text(original + "my own line\n")
            code, out = keel("-C", str(home), "upgrade", "--check")
            self.assertEqual(code, 1)
            self.assertIn("-my own line", out)
            self.assertEqual(keel("-C", str(home), "upgrade")[0], 0)
            self.assertEqual(claude.read_text(), original)

    def test_marker_inside_a_sentence_is_the_users(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            home.mkdir()
            (home / "AGENTS.md").write_text("Never edit a file that is Managed by keel.\n")
            code, out = keel("init", str(home))
            self.assertEqual(code, 1)
            self.assertIn("AGENTS.md", out)
            self.assertFalse((home / "keel.yaml").exists())

    def test_upgrade_stops_on_a_user_agents_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = new_kb(tmp)
            (home / "AGENTS.md").write_text("Never edit a file that is Managed by keel.\n")
            code, out = keel("-C", str(home), "upgrade")
            self.assertEqual(code, 1)
            self.assertIn("AGENTS.md", out)
            self.assertEqual(
                (home / "AGENTS.md").read_text(), "Never edit a file that is Managed by keel.\n"
            )

    def test_settings_naming_a_keel_rule_without_the_hook_is_the_users(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "repo"
            (home / ".claude").mkdir(parents=True)
            settings = {"model": "opus", "permissions": {"allow": ["Bash(keel search:*)"]}}
            (home / ".claude" / "settings.json").write_text(json.dumps(settings))
            code, out = keel("init", str(home))
            self.assertEqual(code, 1)
            self.assertIn(".claude/settings.json", out)
            self.assertFalse((home / "keel.yaml").exists())

    def test_edited_keel_settings_are_still_keels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = new_kb(tmp)
            path = home / ".claude" / "settings.json"
            original = path.read_text()
            path.write_text(json.dumps({**json.loads(original), "model": "opus"}))
            self.assertEqual(keel("-C", str(home), "upgrade")[0], 0)
            self.assertEqual(path.read_text(), original)

    def test_user_line_above_the_marker_is_still_keels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = new_kb(tmp)
            agents = home / "AGENTS.md"
            original = agents.read_text()
            agents.write_text("my own line\n" + original)
            self.assertEqual(keel("-C", str(home), "upgrade")[0], 0)
            self.assertEqual(agents.read_text(), original)

    def test_hook_words_in_markdown_are_not_keels(self) -> None:
        self.assertFalse(keel_wrote("Run keel hook pre-tool before you commit.\n"))


if __name__ == "__main__":
    unittest.main()
