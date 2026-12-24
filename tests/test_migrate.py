"""Checks that fail if a keel 0.0.x keel.yaml stops loading or keel migrate loses a setting."""

import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from keel import cli
from keel.kb import Kb, MaskingSettings
from keel.migrate import masking_block
from tests.helpers import keel

OLD_KEYS = """format: 1
languages: [en, id]
# Packs from keel, or your own in pii/<name>.json next to this file. Add id for Indonesia.
pii_packs: [default, id, team]
pii_errors: block
pii_warnings: mask
pii_mask: keep-ends
pii_mask_keep: 2
pii_allow: [kb/docs/ops/ops-a.md#IBAN]
"""


class MigrateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        keel("init", str(self.home), "--mode", "local")
        self.config = self.home / "keel.yaml"
        start = self.config.read_text().index("# Data masking")
        end = self.config.read_text().index("# How keel search ranks")
        text = self.config.read_text()
        old = text[:start] + OLD_KEYS + text[end:]
        self.config.write_text(old.replace("apiVersion: keel/v1\n", ""))
        (self.home / "pii").mkdir()
        (self.home / "pii" / "team.json").write_text('{"errors": [], "warnings": []}')

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_old_keys_still_load_and_lint_asks_for_migrate(self) -> None:
        masking = Kb.load(self.home).config.masking
        self.assertEqual(masking.packs, ("secrets", "payment", "indonesia", "team"))
        self.assertEqual((masking.warnings, masking.style, masking.keep), ("mask", "keep-ends", 2))
        self.assertEqual(masking.allow, ("kb/docs/ops/ops-a.md#IBAN",))
        self.assertTrue(Kb.load(self.home).pii.rules)
        self.assertIn("Run: keel migrate", keel("-C", str(self.home), "lint", "--warnings")[1])

    def test_migrate_keeps_every_setting_and_runs_once(self) -> None:
        before = Kb.load(self.home).config.masking
        code, out = keel("-C", str(self.home), "migrate")
        self.assertEqual(code, 0, out)
        self.assertIn("replaced pii_packs", out)
        self.assertIn("languages, format with a masking: block", out)
        self.assertIn("apiVersion: keel/v1", self.config.read_text())
        text = self.config.read_text()
        self.assertNotIn("pii_", text)
        self.assertNotIn("languages", text)
        self.assertEqual(Kb.load(self.home).config.masking, before)
        self.assertTrue((self.home / "masking" / "team.json").is_file())
        self.assertFalse((self.home / "pii").exists())
        self.assertIn("current keys", keel("-C", str(self.home), "migrate")[1])
        self.assertNotIn("keel migrate", keel("-C", str(self.home), "lint", "--warnings")[1])

    def test_a_block_list_goes_with_its_key(self) -> None:
        text = self.config.read_text()
        line = "pii_allow: [kb/docs/ops/ops-a.md#IBAN]\n"
        block = "pii_allow:\n  - kb/docs/ops/ops-a.md#IBAN\n\n  - kb/docs/ops/ops-b.md\n"
        self.config.write_text(text.replace(line, "repos: [api]\n" + block))
        before = Kb.load(self.home).config
        code, out = keel("-C", str(self.home), "migrate")
        self.assertEqual(code, 0, out)
        self.assertEqual(Kb.load(self.home).config, replace(before, legacy=()))

    def test_lines_that_do_not_belong_to_an_old_key_stay(self) -> None:
        kept = "  # about teams\nteam.x:\n  - ops\n"
        self.config.write_text(self.config.read_text() + "languages: [en]\n" + kept)
        code, out = keel("-C", str(self.home), "migrate")
        self.assertEqual(code, 0, out)
        self.assertIn(kept, self.config.read_text())

    def test_old_keys_that_masking_lacks_are_never_dropped(self) -> None:
        self.config.write_text(self.config.read_text() + "masking:\n  packs: [secrets]\n")
        text = self.config.read_text()
        code, out = keel("-C", str(self.home), "migrate")
        self.assertEqual(code, 1, out)
        self.assertIn("pii_allow to masking.allow", out)
        self.assertNotIn("pii_packs", out)
        self.assertEqual(self.config.read_text(), text)
        self.assertTrue((self.home / "pii").is_dir())

    def test_the_template_block_is_the_default_block(self) -> None:
        template = (Path(cli.__file__).parent / "assets" / "keel.yaml").read_text()
        self.assertIn(masking_block(MaskingSettings()), template)


if __name__ == "__main__":
    unittest.main()
