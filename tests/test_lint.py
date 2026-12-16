"""Checks that fail if lint misses provenance gaps, open conflicts, or retyped commands."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from keel import cli
from keel.ingest import capture
from keel.kb import Kb

NOTE = """---
id: ops-{slug}
title: {title}
summary: A test note.
type: {kind}
domain: ops
status: active
sources: [{sources}]
{extra}---

{body}
"""


class DomainTest(unittest.TestCase):
    def test_setting_domains_keeps_a_new_kb_lint_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                cli.main(["init", f"{tmp}/kb", "--mode", "git", "--agents", "codex"])
                config = Path(tmp) / "kb" / "keel.yaml"
                config.write_text(config.read_text().replace("domains: []", "domains: [pay]"))
                code = cli.main(["-C", f"{tmp}/kb", "lint"])
            self.assertEqual(code, 0, out.getvalue())


class ProvenanceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["init", str(self.home), "--mode", "local"])
        self.kb = Kb.load(self.home)
        self.raw_a = self.kb.rel(capture(self.kb, "Restart with: systemctl restart app", "a", "me"))
        self.raw_b = self.kb.rel(capture(self.kb, "The app owner is the ops lead.", "b", "me"))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def note(
        self, slug: str, body: str, sources: str = "", kind: str = "note", extra: str = ""
    ) -> None:
        folder = self.home / "kb" / "docs" / "ops"
        folder.mkdir(parents=True, exist_ok=True)
        text = NOTE.format(
            slug=slug, title=slug, kind=kind, sources=sources, extra=extra, body=body
        )
        (folder / f"ops-{slug}.md").write_text(text)

    def lint(self) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["-C", str(self.home), "lint", "--warnings"])
        return out.getvalue()

    def test_footnotes_must_resolve_to_sources(self) -> None:
        both = f"{self.raw_a}, {self.raw_b}"
        self.note(
            "good", f"Restart it.[^a] Ask ops.[^b]\n\n[^a]: {self.raw_a}\n[^b]: {self.raw_b}", both
        )
        self.note("bad", "Claim.[^x] Other.[^y]\n\n[^y]: raw/chat/other.md", self.raw_a)
        self.note("bare", "Two sources, no footnotes.", both)
        out = self.lint()
        self.assertNotIn("ops/ops-good.md", out)
        self.assertIn("footnote [^x] has no definition", out)
        self.assertIn("footnote [^y] cites 'raw/chat/other.md', which is not in sources", out)
        self.assertIn("ops-bare.md: several sources but no footnotes", out)

    def test_uncited_capture_is_flagged(self) -> None:
        self.note("one", "Restart it.", self.raw_a)
        out = self.lint()
        self.assertIn(f"{self.raw_b} is captured but no doc cites it", out)
        self.assertNotIn(f"{self.raw_a} is captured", out)

    def test_duplicate_manifest_rows_are_flagged(self) -> None:
        rows = self.kb.manifest.read_text().splitlines()
        self.kb.manifest.write_text("\n".join([*rows, rows[1], rows[0]]) + "\n")
        out = self.lint()
        self.assertIn(f"{self.raw_a} is listed 2 times in raw/MANIFEST.csv", out)
        self.assertIn("raw/MANIFEST.csv repeats its header row", out)
        self.assertNotIn("path listed in MANIFEST but missing", out)

    def test_open_conflict_is_flagged(self) -> None:
        self.note("old", "Owner: ops lead.", self.raw_b)
        self.note("new", "Owner: platform lead.", self.raw_b, extra="contradicts: [ops-old]\n")
        self.assertIn("open conflict with ops-old", self.lint())

    def test_sop_commands_must_be_copied(self) -> None:
        self.note("copied", "```sh\nsystemctl restart app\n```", self.raw_a, kind="sop")
        self.note("retyped", "```sh\nsudo systemctl restart my-app\n```", self.raw_a, kind="sop")
        out = self.lint()
        self.assertNotIn("ops-copied.md: code block", out)
        retyped = "ops-retyped.md: code block `sudo systemctl restart my-app`"
        self.assertIn(f"{retyped} is not in any raw source", out)


class ClassificationTest(unittest.TestCase):
    def test_docs_above_the_ceiling_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(["init", str(home), "--mode", "local"])
            config = home / "keel.yaml"
            config.write_text(
                config.read_text().replace(
                    "max_classification: confidential", "max_classification: internal"
                )
            )
            folder = home / "kb" / "docs" / "ops"
            folder.mkdir(parents=True)
            meta = "id: ops-pay\ntitle: Pay\nsummary: s\ntype: note\nstatus: active"
            meta += "\nclassification: confidential"
            (folder / "ops-pay.md").write_text(f"---\n{meta}\n---\n\nx\n")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = cli.main(["-C", str(home), "lint"])
            self.assertEqual(code, 1)
            self.assertIn("above this KB's max_classification 'internal'", out.getvalue())


if __name__ == "__main__":
    unittest.main()
