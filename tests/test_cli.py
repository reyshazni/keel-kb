"""Smallest checks that fail if config, safety guards, PII packs, search, or docs links break.
Run: python3 -m unittest discover -s tests"""
import contextlib
import datetime as dt
import io
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "keel"))
import cli  # noqa: E402

try:
    import duckdb  # noqa: F401
    HAS_DB = cli.DB_PATH.exists()
except ImportError:
    HAS_DB = False


def run(*argv):
    """Run a CLI command, return (exit code, stdout + stderr)."""
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            cli.main(list(argv))
        except SystemExit as e:
            code = e.code or 0
    return code, out.getvalue()


class ConfigTest(unittest.TestCase):
    def test_config_points_at_demo(self):
        self.assertEqual(cli.CFG["name"], "Acme Bikes KB")
        self.assertTrue((cli.KB / "glossary.md").exists())

    def test_review_by_clamps_day(self):
        self.assertEqual(cli.review_by_date(dt.date(2026, 8, 31)), dt.date(2027, 2, 28))


class SafetyTest(unittest.TestCase):
    def test_get_refuses_paths_outside_the_kb(self):
        for ref in ("/etc/hosts", "../../README.md"):
            code, out = run("get", ref)
            self.assertEqual(code, 1, ref)
            self.assertNotIn("localhost", out)

    def test_source_refuses_paths_outside_the_kb(self):
        self.assertEqual(run("source", "/etc/hosts")[0], 1)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_sql_cannot_read_files_or_write(self):
        for q in ("select * from read_text('/etc/hosts')", "select * from read_csv_auto('/etc/hosts')",
                  "delete from orders", "select 1; select 2"):
            self.assertEqual(run("sql", q)[0], 1, q)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_sql_keeps_strings_intact(self):
        code, out = run("sql", "select 'a--b;c' as x")
        self.assertEqual(code, 0)
        self.assertIn("a--b;c", out)


class PiiTest(unittest.TestCase):
    def test_default_pack(self):
        found = {n for _, n in cli.pii_scan("card 4111 1111 1111 1111 and mail a@example.com")}
        self.assertIn("card number", found)
        self.assertIn("email address", found)

    def test_no_false_positives_on_normal_text(self):
        for text in ("Order A-1001 cost 649.00 USD on 2026-10-02", "ISBN 9780306406157",
                     "The token = refreshed daily"):
            self.assertEqual(cli.pii_scan(text), [], text)

    def test_every_pack_compiles(self):
        packs = [p.stem for p in cli.PII_DIR.glob("*.json")]
        self.assertTrue(cli.load_pii(packs)[0])


class SearchTest(unittest.TestCase):
    def test_spanish_alias_finds_english_doc(self):
        self.assertEqual(cli.search("reembolso", n=1)[0]["id"], "sales-process-a-refund")

    def test_glossary_is_not_a_result(self):
        self.assertNotIn("company-glossary", [r["id"] for r in cli.search("refund tune-up warranty", n=20)])

    def test_loose_matches_are_weak(self):
        res = cli.search("what is the parental leave policy")
        self.assertTrue(res and all(r["weak"] for r in res))
        self.assertFalse(cli.search("frame warranty period", n=1)[0]["weak"])

    def test_search_is_deterministic(self):
        runs = {tuple(r["id"] for r in cli.search("refund approval", n=10)) for _ in range(5)}
        self.assertEqual(len(runs), 1)


class DocsTest(unittest.TestCase):
    def test_relative_links_resolve(self):
        broken = []
        for page in (REPO / "docs").rglob("*.md"):
            for target in re.findall(r"\]\(([^)#\s]+\.md)(?:#[^)]*)?\)", page.read_text(encoding="utf-8")):
                if not target.startswith("http") and not (page.parent / target).exists():
                    broken.append("{}: {}".format(page.relative_to(REPO), target))
        self.assertEqual(broken, [])

    def test_nav_pages_exist(self):
        nav = re.findall(r'= "([a-z0-9/_-]+\.md)"', (REPO / "zensical.toml").read_text())
        self.assertTrue(nav)
        self.assertEqual([p for p in nav if not (REPO / "docs" / p).exists()], [])


if __name__ == "__main__":
    unittest.main()
