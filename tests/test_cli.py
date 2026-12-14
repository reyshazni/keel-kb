"""Smallest checks that fail if config, PII packs, search ranking, or review dates break. Run: python3 -m unittest discover -s tests"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "keel"))
import cli  # noqa: E402


class CliTest(unittest.TestCase):
    def test_config_points_at_demo(self):
        self.assertEqual(cli.CFG["name"], "Acme Bikes KB")
        self.assertTrue((cli.KB / "glossary.md").exists())

    def test_default_pii_pack(self):
        found = {n for _, n in cli.pii_scan("card 4111 1111 1111 1111 and mail a@example.com")}
        self.assertIn("card number", found)
        self.assertIn("email address", found)
        self.assertEqual(cli.pii_scan("Order A-1001 cost 649.00 USD on 2026-10-02"), [])

    def test_every_pack_compiles(self):
        packs = [p.stem for p in cli.PII_DIR.glob("*.json")]
        self.assertTrue(cli.load_pii(packs)[0])

    def test_spanish_alias_finds_english_doc(self):
        self.assertEqual(cli.search("reembolso", n=1)[0]["id"], "sales-process-a-refund")

    def test_search_is_deterministic(self):
        runs = {tuple(r["id"] for r in cli.search("refund approval", n=10)) for _ in range(5)}
        self.assertEqual(len(runs), 1)

    def test_review_by_clamps_day(self):
        self.assertEqual(cli.review_by_date(dt.date(2026, 8, 31)), dt.date(2027, 2, 28))


if __name__ == "__main__":
    unittest.main()
