"""Checks that fail if ingest or capture lets a secret through, loses data, or crashes."""

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from keel import cli
from keel.db import run_select
from keel.errors import KeelError
from keel.kb import Config, Kb, today

KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class IngestEdgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "kb"
        keel("init", str(self.home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def ingest(self, path: Path, *args: str) -> tuple[int, str]:
        return keel("-C", str(self.home), "ingest", str(path), *args)

    def write(self, name: str, text: str) -> Path:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def raw_files(self) -> list[str]:
        raw = self.home / "raw"
        return sorted(
            p.name
            for p in raw.rglob("*")
            if p.is_file() and p.name not in {"MANIFEST.csv", ".gitkeep"}
        )

    def configure(self, line: str) -> None:
        config = self.home / "keel.yaml"
        config.write_text(config.read_text() + line + "\n")

    def test_csv_gate_reads_every_row_and_the_header(self) -> None:
        rows = "".join(f"{i},ok\n" for i in range(6000))
        late = self.write("late.csv", f"id,note\n{rows}6001,key {KEY}\n")
        code, out = self.ingest(late, "--domain", "ops")
        self.assertEqual((code, "cloud access key ID" in out), (1, True), out)
        header = self.write("header.csv", f"id,{KEY}\n1,ok\n")
        code, out = self.ingest(header, "--domain", "ops")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.raw_files(), [])
        self.assertFalse((self.home / "kb" / "data-dictionary").exists())

    def test_a_secret_the_converter_drops_still_blocks(self) -> None:
        page = self.write("page.html", f"<p>Visible</p><!-- key {KEY} -->\n")
        converted: tuple[str, str, list[Path], Path] = ("Visible\n", "markitdown", [], self.root)
        with mock.patch("keel.ingest._to_markdown", return_value=converted):
            code, out = self.ingest(page, "--domain", "ops")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.raw_files(), [])
        # A binary original is scanned only through its converted text.
        pdf = self.root / "scan.pdf"
        pdf.write_bytes(bytes(range(128, 256)) * 100 + KEY.encode())
        with mock.patch("keel.ingest._to_markdown", return_value=converted):
            code, out = self.ingest(pdf, "--domain", "ops")
        self.assertEqual(code, 0, out)

    def test_a_bad_manifest_changes_nothing(self) -> None:
        manifest = self.home / "raw" / "MANIFEST.csv"
        headless = "raw/a.md,abc,file:a.md,2026-01-01,internal\n"
        manifest.write_text(headless)
        note = self.write("note.md", "# Note\n\nPlain text.\n")
        code, out = self.ingest(note, "--domain", "ops")
        self.assertEqual(code, 1, out)
        self.assertIn("path,sha256,origin", out)
        self.assertEqual(manifest.read_text(), headless)
        self.assertEqual(self.raw_files(), [])
        manifest.write_text(
            "path,sha256,origin,ingested_at,classification,note\nraw/a.md,a,f,d,c,x\n"
        )
        code, out = self.ingest(note, "--domain", "ops")
        self.assertEqual(code, 0, out)
        lines = manifest.read_text().splitlines()
        self.assertTrue(lines[0].endswith("source_modified,note"), lines[0])
        self.assertTrue(lines[1].endswith(",x"), lines[1])
        self.assertEqual(len(lines), 3)

    def test_a_manifest_saved_with_a_byte_order_mark_still_works(self) -> None:
        note = self.write("note.md", "# Note\n\nPlain text.\n")
        self.assertEqual(self.ingest(note, "--domain", "ops")[0], 0)
        manifest = self.home / "raw" / "MANIFEST.csv"
        manifest.write_text(manifest.read_text(), encoding="utf-8-sig")
        other = self.write("other.md", "# Other\n\nPlain text.\n")
        code, out = self.ingest(other, "--domain", "ops")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ERROR raw", keel("-C", str(self.home), "lint")[1])
        self.assertEqual(len(manifest.read_text().splitlines()), 3)

    def test_tables_survive_refusals_and_name_clashes(self) -> None:
        orders = self.write("a/order.csv", "id,total\n1,10\n")
        self.assertEqual(self.ingest(orders, "--domain", "sales")[0], 0)
        kb = Kb.load(self.home)
        orders.write_text(f"id,total\n1,10\n2,{KEY}\n")
        self.assertEqual(self.ingest(orders, "--domain", "sales")[0], 1)
        self.assertEqual(run_select(kb, 'select count(*) from "order"', 5)[1], [(1,)])
        other = self.write("b/order.csv", "id,total\n7,70\n8,80\n")
        code, out = self.ingest(other, "--domain", "ops")
        self.assertEqual(code, 1, out)
        self.assertIn("--table <name>", out)
        self.assertEqual(run_select(kb, 'select count(*) from "order"', 5)[1], [(1,)])
        self.assertEqual(self.ingest(other, "--domain", "ops", "--table", "group")[0], 0)
        # A changed version of the same file reloads its own table.
        orders.write_text("id,total\n1,10\n2,20\n")
        self.assertEqual(self.ingest(orders, "--domain", "sales")[0], 0)
        self.assertEqual(run_select(kb, 'select count(*) from "order"', 5)[1], [(2,)])
        card = (self.home / "kb" / "data-dictionary" / "data-order.md").read_text()
        dated = f"raw/sales/order-{today().isoformat()}.csv"
        self.assertIn(f"sources: [{dated}]", card)
        self.assertIn(f"Loaded from `{dated}`", card)
        code, out = self.ingest(orders, "--domain", "sales", "--table", "123")
        self.assertEqual(code, 1)
        self.assertIn("must start with a letter", out)

    def test_versions_and_drafts(self) -> None:
        note = self.write("note.md", "# Note\n\nfirst\n")
        for text in ("second", "third", "fourth"):
            self.assertEqual(self.ingest(note, "--domain", "ops")[0], 0)
            note.write_text(f"# Note\n\n{text}\n")
        self.assertEqual(len(self.raw_files()), 3)
        self.assertTrue(any(n.endswith("-2.md") for n in self.raw_files()), self.raw_files())
        drafts = sorted((self.home / "inbox").glob("*.md"))
        code, out = self.ingest(note, "--domain", "ops")
        self.assertEqual(code, 0, out)
        code, out = self.ingest(note, "--domain", "ops")
        self.assertIn("draft unchanged", out)
        self.assertEqual(len(list((self.home / "inbox").glob("*.md"))), len(drafts) + 1)

    def test_domains_must_be_real(self) -> None:
        note = self.write("note.md", "# Note\n\nPlain text.\n")
        for domain in ("", "!!!"):
            code, out = self.ingest(note, "--domain", domain)
            self.assertEqual(code, 1, domain)
            self.assertIn("needs letters or digits", out)
        config = self.home / "keel.yaml"
        config.write_text(config.read_text().replace("domains: []", "domains: [sales, ops]"))
        code, out = self.ingest(note, "--domain", "hr")
        self.assertEqual(code, 1)
        self.assertIn("Use one of: sales, ops", out)
        wiki = self.root / "wiki"
        wiki.mkdir()
        code, out = keel("-C", str(self.home), "import", str(wiki), "--domain", "")
        self.assertEqual(code, 1, out)
        self.assertEqual(self.ingest(note, "--domain", "ops")[0], 0)

    def test_pii_allow_reaches_ingest_and_capture(self) -> None:
        note = self.write("note.md", f"# Note\n\nkey {KEY}\n")
        self.assertEqual(self.ingest(note, "--domain", "ops")[0], 1)
        chat = f"raw/chat/{today().isoformat()}-k.md"
        config = self.home / "keel.yaml"
        allow = f"  allow: [inbox/note.md#cloud access key ID, {chat}]"
        config.write_text(config.read_text().replace("  allow: []", allow))
        self.assertEqual(self.ingest(note, "--domain", "ops")[0], 0)
        with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(f"key {KEY}".encode()))):
            code, out = keel("-C", str(self.home), "capture", "--title", "k")
        self.assertEqual(code, 0, out)

    def test_capture_refuses_bytes_and_os_errors_print_one_line(self) -> None:
        stdin = io.TextIOWrapper(io.BytesIO(b"\xff\xfe\x00bad"))
        with mock.patch("sys.stdin", stdin):
            code, out = keel("-C", str(self.home), "capture", "--title", "x")
        self.assertEqual(code, 1)
        self.assertIn("capture takes UTF-8 text", out)
        (self.home / "raw" / "chat").write_text("not a folder")
        with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(b"hello"))):
            code, out = keel("-C", str(self.home), "capture", "--title", "x")
        self.assertEqual(code, 1)
        self.assertIn("✗ error", out)
        self.assertNotIn("Traceback", out)

    def test_config_numbers_must_be_whole(self) -> None:
        config = self.home / "keel.yaml"
        base = config.read_text()
        for key, value in (
            ("  keep", "-1"),
            ("  keep", "two"),
            ("review_months", "0"),
            ("review_months", "1.5"),
        ):
            config.write_text(re.sub(rf"^{key}: .*$", f"{key}: {value}", base, flags=re.MULTILINE))
            with self.assertRaises(KeelError) as caught:
                Config.load(config)
            name = "masking.keep" if key == "  keep" else key
            self.assertIn(f"keel.yaml {name}: must be a whole number", str(caught.exception))
