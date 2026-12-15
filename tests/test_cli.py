"""Smallest checks that fail if config, safety guards, PII packs, search, or docs links break."""

import contextlib
import csv
import datetime as dt
import io
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

from keel import cli
from keel.connectors import connector_problems, is_connector
from keel.db import has_duckdb
from keel.ingest import capture, relink_images
from keel.kb import PACKAGE, PINNED_REPO, Doc, Kb
from keel.lint import missing_fields
from keel.metrics import by_dimension, metric_query
from keel.pii import Finding, load_pii
from keel.search import search
from keel.text import term_pattern, tokenize

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "acme-kb"
KB = Kb.load(DEMO)
HAS_DB = has_duckdb() and KB.db_path.exists()


def run_main(*argv: str) -> tuple[int, str]:
    """Run the CLI with these arguments, return (exit code, stdout + stderr)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:
            code = int(e.code or 0)
    return code, out.getvalue()


def run(*argv: str) -> tuple[int, str]:
    return run_main("-C", str(DEMO), *argv)


def run_in(folder: str, *argv: str) -> tuple[int, str]:
    return run_main("-C", folder, *argv)


def ids(query: str, n: int = 5) -> list[str]:
    return [hit.id for hit in search(KB, query, n=n)]


class ConfigTest(unittest.TestCase):
    def test_config_points_at_demo(self) -> None:
        self.assertEqual(KB.config.name, "Acme Bikes KB")
        self.assertTrue(KB.glossary_path.exists())

    def test_review_by_clamps_day(self) -> None:
        self.assertEqual(KB.review_by(dt.date(2026, 8, 31)), dt.date(2027, 2, 28))


class SafetyTest(unittest.TestCase):
    def test_get_refuses_paths_outside_the_kb(self) -> None:
        for ref in ("/etc/hosts", "../../README.md"):
            code, out = run("get", ref)
            self.assertEqual(code, 1, ref)
            self.assertNotIn("localhost", out)

    def test_source_refuses_paths_outside_the_kb(self) -> None:
        self.assertEqual(run("source", "/etc/hosts")[0], 1)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_sql_cannot_read_files_or_write(self) -> None:
        for query in (
            "select * from read_text('/etc/hosts')",
            "select * from read_csv_auto('/etc/hosts')",
            "delete from orders",
            "select 1; select 2",
        ):
            self.assertEqual(run("sql", query)[0], 1, query)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_sql_keeps_strings_intact(self) -> None:
        code, out = run("sql", "select 'a--b;c' as x")
        self.assertEqual(code, 0)
        self.assertIn("a--b;c", out)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_numbers_name_their_data_card(self) -> None:
        card = "[`data-orders`](kb/data-dictionary/data-orders.md)"
        self.assertIn(card, run("sql", "select count(*) from orders")[1])
        out = run("metric", "net", "sales", "--from", "2026-11-01", "--to", "2026-12-01")[1]
        self.assertIn(f"[`sales-net-sales`](kb/metrics/sales-net-sales.md), {card}", out)


class LauncherTest(unittest.TestCase):
    def test_keel_ignores_a_keel_package_in_the_working_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "keel").mkdir()
            (Path(tmp) / "keel" / "__init__.py").write_text("raise SystemExit('wrong keel')\n")
            out = subprocess.run(
                [str(REPO / "bin" / "keel"), "--version"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("keel ", out.stdout)


class SourcePathTest(unittest.TestCase):
    def test_sources_must_stay_inside_the_kb(self) -> None:
        for source in ("/etc/hosts", "~/.ssh/id_rsa", "../../README.md", "C:\\Windows\\x"):
            self.assertIsNone(KB.local_source(source), source)
        self.assertEqual(
            KB.local_source("raw/sales/orders.csv"), KB.root / "raw" / "sales" / "orders.csv"
        )

    def test_lint_and_index_refuse_outside_sources(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_main("init", f"{tmp}/kb", "--mode", "local")
            card = Path(tmp) / "kb" / "kb" / "data-dictionary" / "leak.md"
            card.parent.mkdir(parents=True)
            card.write_text(
                "---\nid: data-leak\ntitle: Leak\nsummary: x\ntype: data-dictionary\n"
                "status: draft\ntable: leak\nsources: [/etc/hosts]\n---\n"
            )
            code, out = run_in(f"{tmp}/kb", "lint")
            self.assertEqual(code, 1)
            self.assertIn("must be a relative path inside the KB", out)
            _, out = run_in(f"{tmp}/kb", "index")
            self.assertIn("leak (no raw file)", out)


class LiveSourceTest(unittest.TestCase):
    def test_repo_sources_must_pin_a_commit(self) -> None:
        sha = "0123456789abcdef0123456789abcdef01234567"
        pinned = f"repo:https://github.com/acme/infra@{sha}:deploy/app.yaml#L10-L20"
        self.assertTrue(PINNED_REPO.match(pinned))
        self.assertTrue(PINNED_REPO.match(f"repo:x@{sha * 2}"[:-16] + ":a.md"))  # SHA-256 repo
        for loose in (
            "repo:https://github.com/acme/infra:deploy/app.yaml",
            f"repo:x@{sha[:7]}:a.md",
            f"repo:x@{sha}0:a.md",
        ):
            self.assertFalse(PINNED_REPO.match(loose), loose)

    def test_command_output_is_captured_with_its_command(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_main("init", f"{tmp}/kb", "--mode", "local")
            kb = Kb.load(Path(tmp) / "kb")
            path = capture(kb, "3/3 pods ready", "app pods", "me", "cmd: kubectl get pods -n app")
            self.assertEqual(path.parent.name, "cmd")
            self.assertIn("via: cmd: kubectl get pods -n app", path.read_text())
            self.assertIn("cmd:me", kb.manifest.read_text())


class IngestTest(unittest.TestCase):
    def test_origin_is_recorded_and_old_manifests_upgrade(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_main("init", f"{tmp}/kb", "--mode", "local")
            manifest = Path(tmp) / "kb" / "raw" / "MANIFEST.csv"
            old = "path,sha256,origin,ingested_at,classification\n"
            old += "raw/a.md,abc,file:a.md,2026-01-01,internal\n"
            manifest.write_text(old)
            note = Path(tmp) / "policy.md"
            note.write_text("# Refund policy\n\nRefunds within 30 days.\n")
            url = "https://wiki.example.com/policy"
            code, out = run_in(
                f"{tmp}/kb",
                "ingest",
                str(note),
                "--domain",
                "sales",
                "--origin",
                url,
                "--source-modified",
                "2026-11-30",
            )
            self.assertEqual(code, 0, out)
            with manifest.open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(rows[0]["origin_url"], "")
            self.assertEqual(rows[-1]["origin_url"], url)
            self.assertEqual(rows[-1]["source_modified"], "2026-11-30")

    def test_a_second_file_never_replaces_an_edited_draft(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            run_main("init", f"{tmp}/kb", "--mode", "local")
            for folder, text in (("a", "first report"), ("b", "second report")):
                (Path(tmp) / folder).mkdir()
                (Path(tmp) / folder / "report.md").write_text(f"# Report\n\n{text}\n")
            run_in(f"{tmp}/kb", "ingest", f"{tmp}/a/report.md", "--domain", "sales")
            draft = Path(tmp) / "kb" / "inbox" / "report.md"
            draft.write_text(draft.read_text() + "my edits\n")
            run_in(f"{tmp}/kb", "ingest", f"{tmp}/b/report.md", "--domain", "ops")
            self.assertIn("my edits", draft.read_text())
            self.assertIn("second report", (draft.parent / "report-2.md").read_text())

    def test_image_links_point_at_raw(self) -> None:
        moves = {"policy_artifacts/image_000.png": "../raw/sales/policy.assets/image_000.png"}
        markdown = "Text ![Image](policy_artifacts/image_000.png) more"
        self.assertEqual(
            relink_images(markdown, moves),
            "Text ![Image](../raw/sales/policy.assets/image_000.png) more",
        )


class PiiTest(unittest.TestCase):
    def test_default_pack(self) -> None:
        text = "card 4111 1111 1111 1111, mail a@example.com, call +62 812 3456 7890"
        self.assertEqual({f.label for f in KB.pii.scan(text)}, {"card number"})
        contact = load_pii((PACKAGE / "pii",), ("contact",))
        found = {f.label for f in contact.scan(text)}
        self.assertEqual(found, {"email address", "phone number with country code"})
        key = KB.pii.scan("key AKIA" + "ABCDEFGHIJKLMNOP")
        self.assertTrue(key[0].secret)
        self.assertFalse(KB.pii.scan(text)[0].secret)

    def test_no_false_positives_on_normal_text(self) -> None:
        for text in (
            "Order A-1001 cost 649.00 USD on 2026-10-02",
            "ISBN 9780306406157",
            "The token = refreshed daily",
        ):
            self.assertEqual(KB.pii.scan(text), [], text)

    def test_secrets_block_and_infra_warns(self) -> None:
        secrets = {
            "AKIA" + "ABCDEFGHIJKLMNOP": "cloud access key ID",
            "LTAI" + "5tABCDEFGHIJKLMN": "cloud access key ID",
            "-----BEGIN RSA " + "PRIVATE KEY-----": "private key",
            "ghp_" + "a" * 36: "access token",
        }
        for text, label in secrets.items():
            self.assertIn(Finding(label, "error", "block"), KB.pii.scan(f"key {text} here"), label)
        # Infrastructure details are not personal data, so only the infra pack flags them.
        self.assertEqual(KB.pii.scan("node 10.12.3.4 down, see /Users/alice"), [])
        infra = load_pii((PACKAGE / "pii",), ("infra",))
        ip = Finding("private IP address", "warn", "warn")
        self.assertIn(ip, infra.scan("node 10.12.3.4 down"))
        self.assertIn(Finding("home folder path", "warn", "warn"), infra.scan("see /Users/alice"))
        self.assertEqual(infra.scan("keel 0.2.10 and 8.8.8.8"), [])

    def test_mask_keeps_text_readable(self) -> None:
        names = {"private IP address", "home folder path"}
        infra = load_pii((PACKAGE / "pii",), ("infra",))
        masked = infra.mask("ssh to 192.168.1.20 from /home/bob", names)
        self.assertEqual(
            masked, "ssh to [masked private IP address] from [masked home folder path]"
        )

    def test_every_pack_compiles(self) -> None:
        packs = tuple(p.stem for p in (PACKAGE / "pii").glob("*.json"))
        self.assertTrue(load_pii((PACKAGE / "pii",), packs).errors)


class SearchTest(unittest.TestCase):
    def test_spanish_alias_finds_english_doc(self) -> None:
        self.assertEqual(ids("reembolso", n=1), ["sales-process-a-refund"])

    def test_japanese_and_chinese_split_into_bigrams(self) -> None:
        self.assertIn("料金", tokenize("チューンアップの料金はいくらですか"))
        self.assertIn("开始", tokenize("二战是什么时候开始的"))
        self.assertNotIn("ですか", tokenize("料金ですか"))
        self.assertTrue(term_pattern("料金").search("修理の料金表"))

    def test_latin_tokens_unchanged(self) -> None:
        self.assertEqual(tokenize("berapa harga tune-up"), ["berapa", "harga", "tune-up"])

    def test_glossary_is_not_a_result(self) -> None:
        self.assertNotIn("company-glossary", ids("refund tune-up warranty", n=20))

    def test_loose_matches_are_weak(self) -> None:
        hits = search(KB, "what is the parental leave policy")
        self.assertTrue(hits)
        self.assertTrue(all(h.weak for h in hits))
        self.assertFalse(search(KB, "frame warranty period", n=1)[0].weak)

    def test_search_is_deterministic(self) -> None:
        runs = {tuple(ids("refund approval", n=10)) for _ in range(5)}
        self.assertEqual(len(runs), 1)


class ModeTest(unittest.TestCase):
    NOTE: ClassVar[dict[str, str | list[str]]] = {
        "id": "notes-bread",
        "title": "Bread",
        "summary": "My ratio.",
        "type": "note",
        "status": "active",
    }

    def test_local_mode_needs_only_core_fields(self) -> None:
        self.assertEqual(missing_fields(dict(self.NOTE), "local"), [])

    def test_git_mode_needs_governance_fields(self) -> None:
        missing = missing_fields(dict(self.NOTE), "git")
        for key in ("owner", "classification", "review_by"):
            self.assertIn(key, missing)


class ConnectorTest(unittest.TestCase):
    def test_demo_card_meets_the_contract(self) -> None:
        doc = Doc.load(KB.kb / "sources" / "sales" / "sales-analytics-db.md")
        self.assertTrue(is_connector(doc.meta))
        self.assertEqual(connector_problems(doc.meta, doc.body)[0], [])

    def test_incomplete_card_fails(self) -> None:
        errors, _ = connector_problems(
            {"type": "source", "tool": "mcp:grafana"}, "## Rules\n- read only\n"
        )
        self.assertTrue(any("scope" in e for e in errors))
        self.assertTrue(any("How to query" in e for e in errors))

    def test_pointer_card_without_tool_is_not_a_connector(self) -> None:
        self.assertFalse(is_connector({"type": "source"}))

    def test_no_card_no_query(self) -> None:
        code, out = run("source", "--tool", "grafana")
        self.assertEqual(code, 1)
        self.assertIn("kb-connect", out)


class MetricTest(unittest.TestCase):
    def test_ambiguous_word_lists_metrics(self) -> None:
        code, out = run("metric", "sales")
        self.assertEqual(code, 2)
        self.assertIn("sales-gross-sales", out)
        self.assertIn("sales-net-sales", out)

    def test_bad_date_is_refused(self) -> None:
        code, _ = run(
            "metric", "sales-net-sales", "--from", "2026-11-01' or 1=1 --", "--to", "2026-12-01"
        )
        self.assertEqual(code, 1)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_net_sales_november(self) -> None:
        code, out = run("metric", "sales-net-sales", "--from", "2026-11-01", "--to", "2026-12-01")
        self.assertEqual(code, 0)
        self.assertIn("4171.0", out)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_every_match_runs_with_a_row_per_channel(self) -> None:
        code, out = run("metric", "sales", "--from", "2026-11-01", "--to", "2026-12-01")
        self.assertEqual(code, 0, out)
        self.assertIn("6370.0", out)
        self.assertIn("4171.0", out)
        self.assertIn("store\t2288.0", out)
        self.assertIn("web\t1883.0", out)

    @unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
    def test_a_word_that_names_a_dimension_value_is_a_reading(self) -> None:
        code, out = run("metric", "store", "sales", "--from", "2026-11-01", "--to", "2026-12-01")
        self.assertEqual(code, 0, out)
        self.assertIn("sales-net-sales, channel = store: 2288.0", out)
        self.assertIn("sales-net-sales, everything: 4171.0  (leaves out: store)", out)
        self.assertLess(out.index("channel = store: 2288.0"), out.index("everything: 4171.0"))
        self.assertIn("The readings give different numbers", out)
        code, out = run("metric", "net", "sales", "--from", "2026-11-01", "--to", "2026-12-01")
        self.assertNotIn("Readings of the question", out)

    def test_a_dimension_splits_only_a_plain_aggregate(self) -> None:
        query = "select sum(x) as value from t where d >= '2026-11-01'"
        self.assertEqual(
            by_dimension(query, "channel"),
            "select channel, sum(x) as value from t where d >= '2026-11-01' group by 1 order by 1",
        )
        self.assertIsNone(by_dimension(query + " group by y", "channel"))
        self.assertIsNone(by_dimension(query, "channel; drop table t"))

    def test_metric_query_is_read(self) -> None:
        doc = Doc.load(KB.kb / "metrics" / "sales-net-sales.md")
        self.assertIn("{start}", metric_query(doc.body))


class ReadTest(unittest.TestCase):
    def test_toc_lists_sections_with_words(self) -> None:
        code, out = run("get", "sales-process-a-refund", "--toc")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"L24\s+\d+ words  ## Steps")
        self.assertIn("tokens)", out)

    def test_snippets_name_their_section(self) -> None:
        hit = search(KB, "refund above 200", n=1)[0]
        self.assertIn("Steps", {s.heading for s in hit.snippets})


class DocsTest(unittest.TestCase):
    def test_relative_links_resolve(self) -> None:
        link = re.compile(r"\]\(([^)#\s]+\.md)(?:#[^)]*)?\)")
        broken = [
            f"{page.relative_to(REPO)}: {target}"
            for page in (REPO / "docs").rglob("*.md")
            for target in link.findall(page.read_text(encoding="utf-8"))
            if not target.startswith("http") and not (page.parent / target).exists()
        ]
        self.assertEqual(broken, [])

    def test_nav_pages_exist(self) -> None:
        nav = re.findall(r'= "([a-z0-9/_-]+\.md)"', (REPO / "zensical.toml").read_text())
        self.assertTrue(nav)
        self.assertEqual([p for p in nav if not (REPO / "docs" / p).exists()], [])


if __name__ == "__main__":
    unittest.main()
