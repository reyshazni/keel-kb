"""Checks that fail if keel.yaml search settings drift from the defaults or stop working."""

import contextlib
import io
import tempfile
import unittest
from dataclasses import fields
from pathlib import Path

from keel import cli
from keel.errors import KeelError
from keel.kb import Kb, SearchSettings
from keel.search import search_many

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "acme-kb"


class SearchSettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["init", str(self.home), "--mode", "local"])
        self.config = self.home / "keel.yaml"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_new_keel_yaml_lists_every_setting_at_its_default(self) -> None:
        text = self.config.read_text()
        for field in fields(SearchSettings):
            self.assertIn(f"\n  {field.name}: ", text, field.name)
        self.assertEqual(Kb.load(self.home).config.search, SearchSettings())

    def test_a_setting_changes_and_a_bad_value_is_named(self) -> None:
        text = self.config.read_text()
        self.config.write_text(text.replace("  results: 5", "  results: 2"))
        self.assertEqual(Kb.load(self.home).config.search.results, 2)
        self.config.write_text(text.replace("  inactive_factor: 0.3", "  inactive_factor: x"))
        with self.assertRaisesRegex(KeelError, "search.inactive_factor"):
            Kb.load(self.home)


class AlsoQueriesTest(unittest.TestCase):
    def test_other_words_find_the_note_the_question_misses(self) -> None:
        kb = Kb.load(DEMO)
        question = "we are running low on brake pads"
        alone = search_many(kb, [question], n=3)
        merged = search_many(kb, [question, "reorder part stock", "order from supplier"], n=3)
        self.assertNotEqual(alone[0].id, "operations-order-stock-from-a-supplier")
        self.assertTrue(all(hit.weak for hit in alone))
        self.assertEqual(merged[0].id, "operations-order-stock-from-a-supplier")
        self.assertFalse(merged[0].weak)


if __name__ == "__main__":
    unittest.main()
