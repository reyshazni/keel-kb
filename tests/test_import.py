"""Checks that fail if keel import loses pages, links, sources, or history, or lets secrets in."""

import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from keel import cli
from keel.frontmatter import inline_list, parse_frontmatter
from keel.importer import Importer
from keel.kb import Doc, Kb

ENTITY = """---
title: Payments API
type: entity
tags: [work, active]
confidence: 0.9
sources: [raw/docs/payments.md]
related: [[ledger]]
---

The API talks to [[ledger|the ledger]] and [[missing-page]]. See [[ledger#Retries]].

![[diagram.png]]
"""
LEDGER = """---
title: Ledger
type: concept
---

Owner is the payments team (conf 0.9, src: raw/docs/payments.md, 2026-11-02)
Retries run hourly (conf 0.8, src: same, 2026-11-03)
"""
KEY_PAGE = (
    """---
title: Creds
type: entity
---

key AKIA"""
    "ABCDEFGHIJKLMNOP\n"
)


def keel(*argv: str) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        cli.main(list(argv))
    return out.getvalue()


class ImportTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.wiki = root / "old-wiki"
        for rel, text in {
            "index.md": "# Index\n",
            "log.md": "## [2026-11-01] ingest | Payments\n",
            "entities/payments-api.md": ENTITY,
            "concepts/ledger.md": LEDGER,
            "raw/docs/payments.md": "Payments owner: payments team. Retries hourly.\n",
            ".obsidian/app.json": "{}",
        }.items():
            (self.wiki / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.wiki / rel).write_text(text)
        (self.wiki / "raw" / "assets").mkdir()
        (self.wiki / "raw" / "assets" / "diagram.png").write_bytes(b"\x89PNG")
        self.home = root / "kb"
        keel("init", str(self.home), "--mode", "git")
        self.kb = Kb.load(self.home)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def importer(self) -> Importer:
        importer = Importer(self.kb, self.wiki, owner="me", classification="internal")
        importer.build_plan()
        return importer

    def imported(self, name: str, text: str) -> Doc:
        """Import the wiki with this extra page in entities/ and return its doc."""
        (self.wiki / "entities" / f"{name}.md").write_text(text)
        self.importer().apply(skip_blocked=False)
        return Kb.load(self.home).by_id()[name]

    def test_a_relation_that_names_no_page_is_kept(self) -> None:
        doc = self.imported(
            "memo", '---\ntitle: Memo\nsupersedes: ["[[ledger]]", the 2023 handbook]\n---\nText.\n'
        )
        self.assertEqual(doc.items("supersedes"), ["ledger"])
        self.assertEqual(doc.items("x_unresolved_supersedes"), ["the 2023 handbook"])

    def test_prose_between_rules_is_kept(self) -> None:
        text = "# T\nintro\n\n---\nstatus: we shipped it\nplain prose\n\n---\nrest"
        self.assertEqual(self.imported("prose", text).body.strip(), text)

    def test_frontmatter_lines_keel_cannot_read_are_kept(self) -> None:
        doc = self.imported("folded", "---\ntitle: F\nnotes: >\n  one\n  two\n# why\n---\nText.\n")
        self.assertEqual(doc.items("x_unread_frontmatter"), ["one", "two", "# why"])

    def test_a_blank_line_above_the_frontmatter_changes_nothing(self) -> None:
        doc = self.imported("blank", "\n---\ntags: [x, y]\n---\nText.\n")
        self.assertEqual((doc.field("x_tags"), doc.body.strip()), ("x, y", "Text."))

    def test_links_find_the_page_by_the_longest_path(self) -> None:
        for folder in ("x", "y"):
            (self.wiki / folder).mkdir()
            (self.wiki / folder / "page.md").write_text("Text.\n")
        doc = self.imported("links", "[[wiki/y/page]] [[../y/page]] | [[ledger\\|the book]] |\n")
        self.assertEqual(doc.body.strip(), "[[page-2]] [[page-2]] | the book [[ledger]] |")

    def test_a_link_with_a_folder_never_goes_to_the_root_page_unreported(self) -> None:
        for rel in ("page.md", "a/b/page.md"):
            (self.wiki / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.wiki / rel).write_text("Text.\n")
        (self.wiki / "links.md").write_text("[[page]] [[b/page]] [[z/page]]\n")
        plan = self.importer().plan
        page_ids = {
            p.source.relative_to(self.wiki.resolve()).as_posix(): p.doc_id for p in plan.pages
        }
        root, nested = page_ids["page.md"], page_ids["a/b/page.md"]
        body = next(p.body for p in plan.pages if p.doc_id == "links").split()
        self.assertEqual(body[:2], [f"[[{root}]]", f"[[{nested}]]"])
        self.assertEqual(len(plan.ambiguous_links["links"]), 1)

    def test_a_source_with_commas_stays_one_source(self) -> None:
        sources = [
            'audit of id-{s,p}-02, "read only", 2026-12-04',
            "Rey's note, it's from chat",
            "https://example.com/doc (fetched 2026-12-17, again 2026-12-18)",
            "plain text",
        ]
        page = self.wiki / "entities" / "commas.md"
        block = "".join(f"  - {s}\n" for s in sources)
        page.write_text(f"---\ntitle: Commas\nsources:\n{block}---\n\nText.\n")
        self.importer().apply(skip_blocked=False)
        doc = Kb.load(self.home).by_id()["commas"]
        self.assertEqual(doc.items("sources"), [sources[2]])
        self.assertEqual(doc.items("x_unresolved_sources"), [sources[0], sources[1], sources[3]])

    def test_a_list_value_is_quoted_where_yaml_needs_it(self) -> None:
        items = ["# note: x", "a: b", "see #3", "[[gone]]", "https://a.co/x#y", "plain"]
        text = inline_list(items)
        self.assertEqual(
            text, '["# note: x", "a: b", "see #3", "[[gone]]", https://a.co/x#y, plain]'
        )
        self.assertEqual(parse_frontmatter(f"---\nk: {text}\n---\n")[0]["k"], items)

    def test_an_inline_list_splits_only_outside_quotes(self) -> None:
        for raw, want in {
            '[a, "b, c", d]': ["a", "b, c", "d"],
            "['it''s, x', y]": ["it's, x", "y"],
            "[it's, Rey's]": ["it's", "Rey's"],
            '["a" b, c]': ['"a" b', "c"],
            '["open, b]': ['"open', "b"],
            "[]": [],
        }.items():
            with self.subTest(raw=raw):
                meta, _, _ = parse_frontmatter(f"---\nk: {raw}\n---\n")
                self.assertEqual(meta["k"], want)

    def test_a_horizontal_rule_is_not_frontmatter(self) -> None:
        ruled = "# Rules\n\nIntro.\n\n---\n\nNote: middle.\nMore.\n\n---\n\nEnd.\n"
        (self.wiki / "concepts" / "rules.md").write_text(ruled)
        late = "<!-- moved here -->\n---\ntitle: Late\n---\n\nBody.\n"
        (self.wiki / "concepts" / "late.md").write_text(late)
        pages = {p.doc_id: p for p in self.importer().plan.pages}
        self.assertEqual(pages["rules"].body.strip(), ruled.strip())
        self.assertEqual(pages["late"].meta["title"], "Late")
        self.assertIn("<!-- moved here -->", pages["late"].body)

    def test_plan_reports_every_loss(self) -> None:
        plan = self.importer().plan
        self.assertEqual(sorted(p.doc_id for p in plan.pages), ["ledger", "payments-api"])
        self.assertEqual(sorted(p.name for p in plan.history), ["index.md", "log.md"])
        self.assertEqual(plan.unresolved_links, {"payments-api": {"missing-page"}})
        self.assertEqual(plan.anchors_dropped, 1)
        report = "\n".join(plan.report())
        self.assertIn("LINK payments-api: missing-page", report)

    def test_apply_writes_a_lint_clean_kb(self) -> None:
        importer = self.importer()
        importer.apply(skip_blocked=False)
        api = (self.home / "kb" / "docs" / "entities" / "payments-api.md").read_text()
        self.assertIn("sources: [raw/import/old-wiki/docs/payments.md]", api)
        self.assertIn("[[ledger]]", api)
        self.assertIn("the ledger [[ledger]]", api)
        self.assertIn("x_confidence: 0.9", api)
        self.assertIn("x_tags: work, active", api)
        self.assertIn("](../../../raw/import/old-wiki/assets/diagram.png)", api)
        ledger = (self.home / "kb" / "docs" / "concepts" / "ledger.md").read_text()
        self.assertIn("payments team [^s1] (2026-11-02)", ledger)
        self.assertIn("hourly [^s1] (2026-11-03)", ledger)
        self.assertIn("[^s1]: raw/import/old-wiki/docs/payments.md", ledger)
        self.assertTrue((self.home / "raw" / "import" / "old-wiki" / "log.md").exists())
        keel("-C", str(self.home), "index")
        out = keel("-C", str(self.home), "lint")
        self.assertIn("0 errors", out, out)

    def test_secrets_block_apply(self) -> None:
        (self.wiki / "entities" / "creds.md").write_text(KEY_PAGE)
        importer = self.importer()
        self.assertIn("refused", importer.apply(skip_blocked=False)[0])
        importer.apply(skip_blocked=True)
        self.assertFalse((self.home / "kb" / "docs" / "entities" / "creds.md").exists())
        self.assertTrue((self.home / "kb" / "docs" / "entities" / "payments-api.md").exists())

    def test_a_changed_raw_file_is_reported_not_replaced(self) -> None:
        self.importer().apply(skip_blocked=False)
        (self.wiki / "raw" / "docs" / "payments.md").write_text("Changed upstream.\n")
        lines = self.importer().apply(skip_blocked=False)
        stored = self.home / "raw" / "import" / "old-wiki" / "docs" / "payments.md"
        self.assertIn("Retries hourly", stored.read_text())
        self.assertTrue(any("kept 1 raw/ files" in line for line in lines))

    def test_symlinks_never_bring_outside_files_in(self) -> None:
        outside = Path(self.tmp.name) / "id_rsa"
        outside.write_text("private key text\n")
        (self.wiki / "raw" / "innocent.md").symlink_to(outside)
        (self.wiki / "entities" / "linked.md").symlink_to(outside)
        importer = self.importer()
        self.assertEqual(len(importer.plan.outside), 2)
        importer.apply(skip_blocked=False)
        copied = [p for p in (self.home / "raw").rglob("*") if p.is_file()]
        self.assertFalse(any("private key" in p.read_text(errors="ignore") for p in copied))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_files_the_wiki_git_ignores_stay_out(self) -> None:
        (self.wiki / ".gitignore").write_text("raw/contracts/\n")
        (self.wiki / "raw" / "contracts").mkdir()
        (self.wiki / "raw" / "contracts" / "offer.md").write_text("salary 100\n")
        subprocess.run([str(shutil.which("git")), "init", "-q", str(self.wiki)], check=True)
        importer = self.importer()
        self.assertIn("IGNORED raw/contracts", importer.plan.report())
        importer.apply(skip_blocked=False)
        self.assertFalse(list((self.home / "raw").rglob("offer.md")))

    def test_secrets_in_raw_files_block_apply(self) -> None:
        (self.wiki / "raw" / "creds.txt").write_text(KEY_PAGE)
        importer = self.importer()
        self.assertIn("refused", importer.apply(skip_blocked=False)[0])
        lines = importer.apply(skip_blocked=True)
        self.assertEqual(lines[0], "wrote 2 docs, 2 raw files, 2 history files")
        self.assertFalse((self.home / "raw" / "import" / "old-wiki" / "creds.txt").exists())

    def test_setup_report_problems_are_fixed(self) -> None:
        old = (
            "---\ntitle: Old\ntype: adr\nstatus: superseded\nsuperseded_by: [[ledger]]\n---\n\nx\n"
        )
        (self.wiki / "concepts" / "old-decision.md").write_text(old)
        (self.wiki / "raw" / "docs" / "Intake Form.md").write_text("Owner: payments team.\n")
        tagged = "Owner (conf 0.9, src: raw/docs/Intake Form.md, 2026-11-02)\n"
        cites = "---\ntitle: Intake\ntype: note\nsources: [[[ledger]] Q6]\n---\n\n"
        (self.wiki / "concepts" / "intake.md").write_text(cites + tagged)
        meeting = "Meeting ID: 123 456 789 012 345\nPasscode: Ab3xYz9\n"
        (self.wiki / "raw" / "docs" / "meeting.md").write_text(meeting)
        importer = self.importer()
        pages = {p.doc_id: p for p in importer.plan.pages}
        self.assertEqual(pages["old-decision"].meta["superseded_by"], "ledger")
        self.assertEqual(pages["intake"].meta["related"], ["ledger"])
        self.assertNotIn("intake", importer.plan.unresolved_sources)
        (blocked,) = importer.plan.blocked_raw.values()
        self.assertTrue(blocked.secret)
        self.assertEqual(blocked.labels, ["meeting passcode (line 2)"])
        rel = blocked.rel
        report = "\n".join(importer.plan.report())
        self.assertIn(f"masking.allow in keel.yaml: {rel}", report)
        config = self.home / "keel.yaml"
        config.write_text(
            config.read_text().replace("  allow: []", f"  allow: [{rel}#meeting passcode]")
        )
        importer = Importer(Kb.load(self.home), self.wiki, owner="me", classification="internal")
        importer.build_plan()
        self.assertEqual(importer.plan.blocked_raw, {})
        importer.apply(skip_blocked=False)
        keel("-C", str(self.home), "index")
        out = keel("-C", str(self.home), "lint", "--warnings")
        self.assertIn("0 errors", out, out)
        self.assertIn("files from keel import are not cited yet", out)

    def test_a_pages_folder_warns_about_its_sibling_raw(self) -> None:
        pages = Path(self.tmp.name) / "wiki-root" / "wiki"
        pages.mkdir(parents=True)
        (pages.parent / "raw").mkdir()
        (pages / "a.md").write_text("---\ntitle: A\ntype: note\n---\n\nx\n")
        importer = Importer(self.kb, pages, owner="me", classification="internal")
        importer.build_plan()
        self.assertTrue(any("pass the parent folder" in n for n in importer.plan.notes))

    def test_importing_the_team_folder_skips_the_kb_itself(self) -> None:
        importer = Importer(self.kb, self.home.parent, owner="me", classification="internal")
        importer.build_plan()
        sources = [p.source for p in importer.plan.pages] + importer.plan.raw_files
        self.assertFalse(any(s.resolve().is_relative_to(self.home.resolve()) for s in sources))

    def test_domain_option_puts_every_page_in_one_domain(self) -> None:
        importer = Importer(self.kb, self.wiki, "me", "internal", domain="payments")
        importer.build_plan()
        self.assertEqual({p.domain for p in importer.plan.pages}, {"payments"})

    def test_masking_covers_frontmatter(self) -> None:
        config = self.home / "keel.yaml"
        config.write_text(config.read_text().replace("  errors: block", "  errors: mask"))
        card = "4111 1111 1111 1111"
        page = f"---\ntitle: Card {card}\nsummary: pays {card}\nowner_note: {card}\n---\n\nx\n"
        (self.wiki / "concepts" / "refund.md").write_text(page)
        importer = Importer(Kb.load(self.home), self.wiki, "me", "internal")
        importer.build_plan()
        refund = next(p for p in importer.plan.pages if p.doc_id == "refund")
        self.assertNotIn(card, str(refund.meta))
        self.assertIn("[masked card number]", refund.meta["x_owner_note"])

    def test_masking_leaves_what_allow_accepts(self) -> None:
        config = self.home / "keel.yaml"
        text = config.read_text().replace("  errors: block", "  errors: mask")
        config.write_text(text.replace("  allow: []", "  allow: [kb/docs/concepts/refund.md]"))
        card = "4111 1111 1111 1111"
        page = f"---\ntitle: Test card {card}\n---\n\nUse {card}.\n"
        (self.wiki / "concepts" / "refund.md").write_text(page)
        importer = Importer(Kb.load(self.home), self.wiki, "me", "internal")
        refund = next(p for p in importer.build_plan().pages if p.doc_id == "refund")
        self.assertIn(card, str(refund.meta["title"]))
        self.assertIn(card, refund.body)

    def test_ids_stay_unique(self) -> None:
        for rel in ("hr/Payroll.md", "ops/payroll.md"):
            (self.wiki / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.wiki / rel).write_text("---\ntitle: Payroll\ntype: note\n---\n\nx\n")
        (self.wiki / "ops" / "runbook.md").write_text("---\nid: pay-run\ntitle: R\n---\n\nx\n")
        taken = self.home / "kb" / "docs" / "finance" / "ledger.md"
        taken.parent.mkdir(parents=True)
        taken.write_text("---\nid: ledger\ntitle: L\ntype: note\n---\n\nx\n")
        importer = self.importer()
        ids = [p.doc_id for p in importer.plan.pages]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({"ledger-2", "pay-run", "payroll", "payroll-2"} <= set(ids), ids)
        report = "\n".join(importer.plan.report())
        self.assertIn("ID concepts/ledger.md: ledger is taken, the doc gets id ledger-2", report)
        importer.apply(skip_blocked=False)
        self.assertTrue((self.home / "kb" / "docs" / "concepts" / "ledger-2.md").exists())
        # A second run finds its own docs, not new clashes.
        self.assertEqual(len(self.importer().plan.renamed), 2)

    def test_pages_with_one_name_are_told_apart_by_path(self) -> None:
        for rel, text in {
            "concepts/refund.md": "Concept.\n",
            "entities/refund.md": "Entity.\n",
            "a.md": (
                "---\ntitle: A\nsources:\n  - '[[concepts/refund]]'\n  - '[[no-source]]'\n"
                "depends_on:\n  - '[[no-page]]'\n---\n\nSee [[entities/refund]].\n"
            ),
            "b.md": "See [[refund]].\n",
        }.items():
            (self.wiki / rel).write_text(text)
        plan = self.importer().plan
        pages = {p.doc_id: p for p in plan.pages}
        self.assertIn("See [[refund-2]].", pages["a"].body)
        self.assertEqual(pages["a"].meta["related"], ["refund"])
        self.assertEqual(plan.unresolved_links["a"], {"no-source", "no-page"})
        self.assertIn("AMBIGUOUS b: refund (refund or refund-2, linked to refund)", plan.report())

    def test_supersedes_stays_a_relation(self) -> None:
        page = "---\ntitle: New ledger\nsupersedes: [[ledger]]\n---\n\nx\n"
        (self.wiki / "concepts" / "new-ledger.md").write_text(page)
        self.importer().apply(skip_blocked=False)
        doc = Kb.load(self.home).by_id()["new-ledger"]
        self.assertEqual(doc.items("supersedes"), ["ledger"])
        self.assertNotIn("x_supersedes", doc.meta)
        keel("-C", str(self.home), "index")
        self.assertIn("0 errors", keel("-C", str(self.home), "lint"))
        out = keel("-C", str(self.home), "graph", "neighbors", "new-ledger")
        self.assertIn("--supersedes--> ledger", out)

    def test_edited_docs_are_never_overwritten(self) -> None:
        self.importer().apply(skip_blocked=False)
        doc = self.home / "kb" / "docs" / "concepts" / "ledger.md"
        doc.write_text(doc.read_text() + "\nA human edit.\n")
        lines = self.importer().apply(skip_blocked=False)
        self.assertIn("A human edit.", doc.read_text())
        self.assertTrue(any("kept 1 existing docs" in line for line in lines))

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_repo_paths_are_pinned_to_a_commit(self) -> None:
        repo = Path(self.tmp.name) / "repo" / "infra"
        (repo / "deploy").mkdir(parents=True)
        (repo / "deploy" / "app.yaml").write_text("replicas: 3\n")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run([*git, "init", "-q"], check=True)
        subprocess.run(
            [*git, "remote", "add", "origin", "https://example.com/infra.git"], check=True
        )
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "x"], check=True)
        sources_line = "sources: [repo/infra/deploy/app.yaml, kubectl get pods]"
        page = f"---\ntitle: App\ntype: entity\n{sources_line}\n---\n\nx\n"
        (self.wiki / "entities" / "app.md").write_text(page)
        app = next(p for p in self.importer().plan.pages if p.doc_id == "app")
        sources = app.meta["sources"]
        self.assertIsInstance(sources, list)
        self.assertEqual(app.meta["x_unresolved_sources"], ["kubectl get pods"])
        self.assertRegex(
            sources[0], r"^repo:https://example.com/infra.git@[0-9a-f]{40}:deploy/app.yaml$"
        )


if __name__ == "__main__":
    unittest.main()
