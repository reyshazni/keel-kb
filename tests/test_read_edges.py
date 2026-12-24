"""Edge cases in search, get, graph, metric, eval, and lint that once crashed or misled."""

import shutil
import tempfile
import unittest
from pathlib import Path
from threading import Thread
from urllib.request import ProxyHandler, build_opener

from keel import graph, graph_view
from keel.connectors import connector_problems
from keel.db import has_duckdb
from keel.fts import SearchIndex
from keel.kb import Kb
from keel.search import search, search_many
from keel.text import fold, tokenize
from tests.test_cli import HAS_DB, run, run_in, run_main

NOTE = (
    "---\nid: {id}\ntitle: {title}\nsummary: A test note.\ntype: note\nstatus: active\n"
    "{extra}---\n\n{body}\n"
)


class TempKb(unittest.TestCase):
    """A fresh local-mode KB per test, with a helper to write notes."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        run_main("init", str(self.home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def note(self, doc_id: str, body: str, title: str = "Note", extra: str = "") -> Path:
        path = self.home / "kb" / "docs" / f"{doc_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(NOTE.format(id=doc_id, title=title, extra=extra, body=body))
        return path

    def keel(self, *argv: str) -> tuple[int, str]:
        return run_in(str(self.home), *argv)

    def ids(self, query: str) -> list[str]:
        return [h.id for h in search(Kb.load(self.home), query)]


class SearchEdgeTest(TempKb):
    def test_index_survives_a_moved_kb_and_notices_a_rename(self) -> None:
        self.note("ops-bike-wash", "Wash the bike with soap.")
        self.keel("index")
        moved = Path(self.tmp.name) / "moved"
        shutil.move(self.home, moved)
        self.home = moved
        index = SearchIndex.open(Kb.load(moved))
        self.assertIsNotNone(index)
        if index:
            index.close()
        self.assertEqual(self.ids("soap"), ["ops-bike-wash"])
        old = moved / "kb" / "docs" / "ops-bike-wash.md"
        old.rename(old.with_name("ops-cleaning.md"))
        self.assertIsNone(SearchIndex.open(Kb.load(moved)))
        self.assertEqual(self.ids("soap"), ["ops-bike-wash"])

    def test_accents_fold_on_latin_letters_only(self) -> None:
        self.note("ops-garantia", "La garantía cubre la devolución del cuadro.")
        self.assertEqual(self.ids("garantia"), ["ops-garantia"])
        self.keel("index")
        self.assertEqual(self.ids("devolucion"), ["ops-garantia"])
        self.assertEqual(self.ids("GARANTÍA"), ["ops-garantia"])
        self.assertEqual(fold("ガイドが料金"), "ガイドが料金")
        self.assertEqual(tokenize("Café déjà"), ["cafe", "deja"])

    def test_repeated_words_and_punctuation_add_nothing(self) -> None:
        self.note("ops-refund", "A refund needs a receipt.")
        kb = Kb.load(self.home)
        once = search(kb, "refund receipt")[0].score
        self.assertEqual(search(kb, "refund " * 50 + "receipt")[0].score, once)
        for query in ("???", "... --", "//"):
            self.assertEqual(search(kb, query), [], query)

    def test_notes_without_an_id_stay_apart(self) -> None:
        for word in ("apples", "pears"):
            path = self.home / "kb" / "docs" / f"{word}.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"# {word}\n\nAll about {word}.\n")
        hits = search_many(Kb.load(self.home), ["apples", "pears"])
        self.assertEqual([h.path for h in hits], ["kb/docs/apples.md", "kb/docs/pears.md"])

    def test_glossary_with_bad_bytes_still_reads(self) -> None:
        glossary = self.home / "kb" / "glossary.md"
        glossary.write_bytes(glossary.read_bytes() + b"\n| wash | lavado, l\xffx | clean it |\n")
        self.note("ops-bike-wash", "Wash the bike.")
        self.assertEqual(self.ids("lavado"), ["ops-bike-wash"])
        self.assertEqual(self.keel("index")[0], 0)
        self.assertEqual(self.keel("graph", "neighbors", "lavado")[0], 0)

    def test_counts_must_be_positive(self) -> None:
        for argv in (
            ("search", "x", "-n", "0"),
            ("search", "x", "-n", "-3"),
            ("graph", "neighbors", "x", "--limit", "0"),
            ("graph", "neighbors", "x", "--depth", "0"),
            ("eval", "-k", "0"),
        ):
            code, out = self.keel(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn("1 or more", out)


class GetEdgeTest(TempKb):
    def test_toc_and_section_skip_code_and_note_repeats(self) -> None:
        self.note("ops-plain", "No headings here.")
        code, out = self.keel("get", "ops-plain", "--toc")
        self.assertEqual(code, 0, out)
        self.assertIn("(no headings)", out)
        body = "## Steps\none\n```sh\n# not a heading\n```\n## Steps\ntwo\n"
        self.note("ops-steps", body)
        _, out = self.keel("get", "ops-steps", "--toc")
        self.assertNotIn("not a heading", out)
        _, out = self.keel("get", "ops-steps", "--section", "steps")
        self.assertIn("one", out)
        self.assertNotIn("two", out)
        self.assertIn("2 headings match", out)

    def test_a_longer_fence_holds_a_shorter_one(self) -> None:
        inner = "```\n# not a heading\n<<<<<<< HEAD\n```\n"
        self.note("ops-nested", f"## Steps\n````md\n{inner}````\n~~~\n{inner}~~~\n## End\n")
        _, out = self.keel("get", "ops-nested", "--toc")
        self.assertIn("## End", out)
        self.assertNotIn("not a heading", out)
        _, out = self.keel("lint")
        self.assertNotIn("conflict markers", out)

    def test_bad_line_ranges_and_binary_files_are_refused(self) -> None:
        self.note("ops-short", "one\ntwo")
        for span in ("5:2", "0:0", "99:"):
            code, out = self.keel("get", "ops-short", "--lines", span)
            self.assertEqual(code, 1, span)
            self.assertIn("This doc has lines 1 to", out)
        (self.home / "blob.bin").write_bytes(b"DUCK\x00\x01")
        code, out = self.keel("get", "blob.bin")
        self.assertEqual(code, 1)
        self.assertIn("not a text file", out)

    def test_a_byte_order_mark_keeps_the_frontmatter(self) -> None:
        path = self.note("ops-bom", "Body text.")
        path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
        self.assertIn("ops-bom", Kb.load(self.home).by_id())


class IndexEdgeTest(TempKb):
    def test_an_emptied_domain_loses_its_generated_index(self) -> None:
        self.note("ops-a", "First.", extra="domain: hr\n")
        self.keel("move", "ops-a", "--domain", "hr")
        folder = self.home / "kb" / "docs" / "hr"
        self.assertTrue((folder / "INDEX.md").is_file())
        copy = folder / "INDEX-notes.md"
        copy.write_text((folder / "INDEX.md").read_text() + "My own line.\n")
        self.keel("move", "ops-a", "--domain", "ops")
        self.assertFalse((folder / "INDEX.md").exists())
        self.assertTrue(copy.is_file())
        (folder / "INDEX.md").write_text("Written by a person.\n")
        self.keel("index")
        self.assertTrue((folder / "INDEX.md").is_file())

    def test_a_pipe_in_a_title_adds_no_column(self) -> None:
        self.note("ops-a", "First.", title="A | B")
        self.keel("move", "ops-a", "--domain", "ops")
        index = (self.home / "kb" / "docs" / "ops" / "INDEX.md").read_text()
        self.assertIn("| [A / B](ops-a.md) |", index)


class GraphEdgeTest(TempKb):
    def test_every_edge_to_a_neighbor_is_shown(self) -> None:
        built: graph.Graph = {
            "nodes": {},
            "edges": [("b", "links_to", "a"), ("a", "depends_on", "b"), ("a", "part_of", "b")],
        }
        lines = "\n".join(graph.neighbors(built, "a", 1, None, 15))
        for edge in ("<--links_to--", "--depends_on-->", "--part_of-->"):
            self.assertIn(edge, lines)

    def test_view_marks_missing_notes_and_stays_one_safe_file(self) -> None:
        self.note("ops-a", "See [[ops-gone]].", title="A </script><b>")
        code, out = self.keel("graph", "view", "--save")
        self.assertEqual(code, 0)
        page = Path(out.strip()).read_text(encoding="utf-8")
        self.assertNotIn("/*KEEL_DATA*/", page)
        self.assertNotIn("A </script>", page)
        self.assertNotIn('src="http', page)
        self.assertIn('"id": "ops-gone", "kind": "ghost"', page)
        self.assertIn('"wantedBy": ["ops-a"]', page)

    def test_links_in_code_make_no_edge_and_no_missing_note(self) -> None:
        self.note("ops-a", "Write `[[ops-gone]]` or:\n```md\n[[ops-b]]\n```\n")
        self.note("ops-b", "B.")
        data = graph_view.page_data(Kb.load(self.home))
        self.assertEqual({n["id"] for n in data["nodes"]}, {"ops-a", "ops-b", "glossary"})
        self.assertEqual(data["links"], [])

    def test_a_link_after_a_nested_fence_makes_an_edge(self) -> None:
        self.note("ops-a", "````md\n```\n````\n\n[[ops-b]]\n\n```sh\nls\n```\n")
        self.note("ops-b", "B.")
        links = graph_view.page_data(Kb.load(self.home))["links"]
        self.assertEqual([(x["source"], x["target"]) for x in links], [("ops-a", "ops-b")])

    def test_live_view_serves_the_page_and_a_version_that_follows_edits(self) -> None:
        note = self.note("ops-a", "First.")
        # Port 0 asks the system for any free port, so the test never clashes with a running view.
        server = graph_view.serve(Kb.load(self.home), 0)
        Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        # No proxy: a system proxy would answer for 127.0.0.1 instead of the test server.
        get = build_opener(ProxyHandler({})).open
        try:
            page = get(f"{base}/").read().decode()
            before = get(f"{base}/version").read().decode()
            note.write_text(note.read_text().replace("First.", "Second, longer."))
            after = get(f"{base}/version").read().decode()
        finally:
            server.shutdown()
            server.server_close()
        self.assertIn('"id": "ops-a"', page)
        self.assertNotEqual(before, after)

    def test_only_the_glossary_itself_is_never_an_orphan(self) -> None:
        self.note("billing-glossary", "Nobody links here.")
        self.keel("index")
        out = self.keel("graph", "orphans")[1]
        self.assertIn("billing-glossary", out)
        self.assertEqual(len(out.splitlines()), 1)

    def test_exports_keep_every_node_apart(self) -> None:
        node = graph.Node(kind="term", title="", summary="", status="", domain="", path="")
        built = graph.Graph(
            nodes={"term:日本": node, "term:中国": node, 'term:5" disk': node},
            edges=[("term:日本", "related", "term:中国")],
        )
        mermaid = graph.to_mermaid(built)
        self.assertEqual(len({line.split("((")[0] for line in mermaid[1:4]}), 3, mermaid)
        self.assertIn("  n0 -->|related| n1", mermaid)
        self.assertIn('  "term:5\\" disk" [', "\n".join(graph.to_dot(built)))

    def test_a_damaged_cache_is_rebuilt(self) -> None:
        self.note("ops-a", "See [[ops-b|the b note]].")
        self.note("ops-b", "B.")
        cache = self.home / ".index" / "graph.json"
        for text in ("{}", "[]", '{"nodes": {}, "edges": [[1, 2]]}', '{"nodes": {"x": 1}}'):
            cache.write_text(text)
            code, out = self.keel("graph", "neighbors", "ops-a")
            self.assertEqual(code, 0, text)
            self.assertIn("--links_to--> ops-b", out)


class MetricEdgeTest(TempKb):
    def test_period_must_be_whole_and_ordered(self) -> None:
        cases = {
            ("--from", "2026-11-01", "--to", "2026-10-01"): "--from must be before --to",
            ("--from", "2026-11-01", "--to", "2026-11-01"): "--from must be before --to",
            ("--from", "2026-11-01"): "go together",
            ("--to", "2026-11-01"): "go together",
            ("--from", "20261101", "--to", "2026-12-01"): "YYYY-MM-DD",
            ("--from", "2026-W44-1", "--to", "2026-12-01"): "YYYY-MM-DD",
        }
        for argv, message in cases.items():
            code, out = run("metric", "sales-net-sales", *argv)
            self.assertEqual(code, 1, argv)
            self.assertIn(message, out)

    @unittest.skipUnless(HAS_DB, "needs duckdb")
    def test_an_accented_value_counts_as_named(self) -> None:
        home = Path(self.tmp.name) / "demo"
        run_main("init", str(home), "--demo")
        orders = home / "raw" / "sales" / "orders.csv"
        orders.write_text(orders.read_text().replace(",store,", ",Café,"), encoding="utf-8")
        run_in(str(home), "index")
        period = ("--from", "2026-10-01", "--to", "2026-12-01")
        code, out = run_in(str(home), "metric", "revenue", "cafe", "nope", *period)
        self.assertEqual(code, 0, out)
        self.assertIn("channel = Café: ", out)
        self.assertIn("(leaves out: cafe)", out)
        self.assertIn("'nope' names no metric", out)
        self.assertNotIn("'cafe' names no metric", out)

    def test_external_query_gets_the_dates(self) -> None:
        metric = self.home / "kb" / "metrics" / "ops-rides.md"
        metric.parent.mkdir(parents=True)
        metric.write_text(
            "---\nid: ops-rides\ntitle: Rides\nsummary: x\ntype: metric\nstatus: active\n"
            "engine: external\nunit: rides\n---\n\n## Query\n\n```sql\n"
            "select count(*) from rides where day >= {start} and day < {end}\n```\n"
        )
        code, out = self.keel("metric", "ops-rides", "--from", "2026-11-01", "--to", "2026-12-01")
        self.assertEqual(code, 0, out)
        self.assertIn("day >= '2026-11-01' and day < '2026-12-01'", out)


class EvalEdgeTest(TempKb):
    def golden(self, text: str) -> tuple[int, str]:
        (self.home / "evals").mkdir(exist_ok=True)
        (self.home / "evals" / "golden.jsonl").write_text(text, encoding="utf-8")
        return self.keel("eval")

    def test_bad_lines_name_the_line(self) -> None:
        self.note("ops-wash", "Wash the bike.")
        for line, problem in (
            ("{not json", "invalid JSON"),
            ("[1, 2]", "must be a JSON object"),
            ('{"expect_ids": ["ops-wash"]}', 'needs "q"'),
            ('{"q": null, "expect_ids": ["ops-wash"]}', 'needs "q"'),
        ):
            code, out = self.golden(f"// header\n{line}\n")
            self.assertEqual(code, 1, line)
            self.assertIn(f"evals/golden.jsonl line 2: {problem}", out)

    def test_bom_comments_and_unknown_ids(self) -> None:
        self.note("ops-wash", "Wash the bike.")
        text = '﻿  // indented comment\n{"q": "wash", "expect_ids": ["ops-wash"]}\n'
        text += '{"q": "paint", "expect_ids": ["ops-paint"]}\n'
        code, out = self.golden(text)
        self.assertIn("(1/2)", out)
        self.assertIn("unknown id ops-paint", out)
        self.assertEqual(code, 1)


class LintEdgeTest(TempKb):
    def lint(self) -> str:
        return self.keel("lint")[1]

    def test_impossible_date_is_an_error_not_a_crash(self) -> None:
        self.note("ops-date", "Body.", extra="review_by: 2026-02-30\n")
        self.assertIn("review_by 2026-02-30 must be a real date", self.lint())
        self.assertEqual(self.keel("stale")[0], 0)

    def test_an_impossible_verify_date_is_an_error(self) -> None:
        errors, _ = connector_problems({"tool": "jira", "last_verified": "2026-02-30"}, "")
        self.assertIn("last_verified must be a real YYYY-MM-DD date", errors)

    def test_links_in_code_are_ignored_and_odd_links_checked(self) -> None:
        self.note("ops-b", "B.")
        body = (
            "Use `[[ops-nope]]` or:\n```md\n[[ops-nope]] [x](nope.md) [^9]\n```\n"
            "See [[ops-b|the b note]] and [[ops-gone|gone]] and [a](my file.md)."
        )
        self.note("ops-a", body)
        out = self.lint()
        self.assertNotIn("ops-nope", out)
        self.assertNotIn("nope.md", out)
        self.assertNotIn("[^9]", out)
        self.assertNotIn("unknown [[ops-b]]", out)
        self.assertIn("unknown [[ops-gone]]", out)
        self.assertIn("broken link my file.md", out)

    def test_manifest_shapes(self) -> None:
        manifest = self.home / "raw" / "MANIFEST.csv"
        (self.home / "raw" / "folder").mkdir()
        manifest.write_text("﻿path,sha256,origin\nraw/folder,x,file:x\n", encoding="utf-8")
        self.assertIn("raw/folder in MANIFEST is not a file", self.lint())
        manifest.write_text("file,sha256\nraw/a.md,x\n")
        self.assertIn("raw/MANIFEST.csv has no path column", self.lint())
        manifest.unlink()
        (self.home / "raw" / "a.md").write_text("a")
        self.assertIn("raw/MANIFEST.csv is missing", self.lint())


@unittest.skipUnless(has_duckdb(), "needs duckdb")
class TableEdgeTest(TempKb):
    def test_a_table_goes_when_its_raw_file_goes(self) -> None:
        csv = Path(self.tmp.name) / "stock.csv"
        csv.write_text("sku,qty\na,1\n")
        self.keel("ingest", str(csv), "--domain", "ops")
        self.assertEqual(self.keel("sql", "select * from stock")[0], 0)
        (self.home / "raw" / "ops" / "stock.csv").unlink()
        self.assertIn("stock (no raw file)", self.keel("index")[1])
        self.assertEqual(self.keel("sql", "select * from stock")[0], 1)


@unittest.skipUnless(HAS_DB, "needs duckdb and bin/keel index")
class SqlEdgeTest(unittest.TestCase):
    def test_a_trailing_comment_is_allowed(self) -> None:
        code, out = run("sql", "select 1 as one -- a comment")
        self.assertEqual(code, 0, out)
        self.assertIn("one", out)


if __name__ == "__main__":
    unittest.main()
