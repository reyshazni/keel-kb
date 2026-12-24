"""Checks that fail if PII toggles, per-rule actions, or masking styles stop working."""

import contextlib
import io
import json
import re
import tempfile
import time
import unittest
from pathlib import Path

from keel import cli
from keel.errors import KeelError
from keel.ingest import capture
from keel.kb import Kb
from keel.pii import Masking, load_pii

CARD = "4111 1111 1111 1111"
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class DefaultPackTest(unittest.TestCase):
    def test_meeting_ids_are_not_cards_and_passcodes_are_secrets(self) -> None:
        scanner = load_pii((Path(__file__).parent.parent / "keel" / "pii",), ("secrets", "payment"))

        def labels(text: str) -> list[str]:
            return [f.label for f in scanner.scan(text)]

        self.assertEqual(labels("Meeting ID: 123 456 789 012 345"), [])
        self.assertEqual(labels("card 4111 1111 1111 1111"), ["card number"])
        self.assertEqual(labels("amex 3782 822463 10005"), ["card number"])
        self.assertEqual(labels("Passcode: Ab3xYz9"), ["meeting passcode"])
        teams = "https://teams.microsoft.com/l/meetup-join/x?p=Ab3xYz9"
        self.assertEqual(labels(teams), ["meeting link passcode"])
        self.assertEqual(labels("https://blog.example.com/?p=1234"), [])
        for placeholder in ("[REDACTED]", "<passcode>", "****", "REDACTED", "xxxxxx"):
            self.assertEqual(labels(f"Passcode: {placeholder}"), [], placeholder)
        self.assertEqual(scanner.scan("a\nPasscode: Ab3xYz9")[0].lines, (2,))


class IndonesiaPackTest(unittest.TestCase):
    def test_a_nik_needs_a_real_province_and_birth_date(self) -> None:
        scanner = load_pii((Path(__file__).parent.parent / "keel" / "pii",), ("indonesia",))

        def labels(text: str) -> list[str]:
            return [f.label for f in scanner.scan(text)]

        self.assertEqual(labels("NIK 3201015505900001"), ["NIK (16 digits)"])  # woman, day 15
        self.assertEqual(labels("NIK 3201011205900001"), ["NIK (16 digits)"])
        for account in ("1234567890123456", "3201013505900001", "3201011213900001"):
            self.assertEqual(labels(f"account {account}"), [], account)


class PackRulesTest(unittest.TestCase):
    folder = Path(__file__).parent.parent / "keel" / "pii"

    def labels(self, text: str) -> list[str]:
        return [f.label for f in load_pii((self.folder,), ("secrets", "payment")).scan(text)]

    def test_code_timestamps_and_skus_do_not_block(self) -> None:
        for text in (
            'api_key=os.getenv("K1")',
            'secret = config.get("s3cret")',
            "password = settings.db_pass1",
            "created 1734567890127",
            "SKU AB12CDEF GHIJ KLMN",
            "hash DE12ABCD1234EFGH5678",
        ):
            self.assertEqual(self.labels(text), [], text)
        for text, label in (
            ("password=Hunter2abc", "credential-looking string"),
            ('api_key: "sk_live_abc123def"', "credential-looking string"),
            ("GB82 WEST 1234 5698 7654 32", "IBAN"),
            ("DE89370400440532013000", "IBAN"),
            ("5555555555554444", "card number"),
            ("2223003122003222", "card number"),
            ("6011111111111117", "card number"),
        ):
            self.assertEqual(self.labels(text), [label], text)

    def test_adversarial_input_scans_fast(self) -> None:
        seeds = ("token=", "a.", "a-", "zoom.us/", "passcode=", "-----BEGIN A ", "4111 ", "1")
        text = "".join(seed * (125_000 // len(seed)) for seed in seeds)
        for pack in sorted(p.stem for p in self.folder.glob("*.json")):
            scanner = load_pii((self.folder,), (pack,))
            start = time.perf_counter()
            scanner.scan(text)
            self.assertLess(time.perf_counter() - start, 2, pack)

    def test_a_bad_pack_names_its_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pack = Path(tmp) / "mine.json"
            for content, problem in (
                ("{not json", "invalid JSON"),
                ("[]", "must be a JSON object"),
                ('{"errors": {}}', '"errors" must be a list'),
                ('{"errors": [["only label"]]}', "each rule must be"),
                ('{"errors": [["x", "("]]}', "invalid regex"),
                ('{"errors": [["x", "a", "luhnn"]]}', "check must be luhn or iban or nik"),
            ):
                pack.write_text(content)
                with self.assertRaises(KeelError) as caught:
                    load_pii((Path(tmp),), ("mine",))
                self.assertIn(str(pack), str(caught.exception))
                self.assertIn(problem, str(caught.exception))


class MaskingTest(unittest.TestCase):
    def test_styles(self) -> None:
        self.assertEqual(Masking("keep-ends", 3).apply("card", CARD), "411" + "*" * 13 + "111")
        self.assertEqual(Masking("keep-ends", 4).apply("card", CARD), "4111" + "*" * 11 + "1111")
        self.assertEqual(Masking("keep-ends", 3).apply("pin", "12345"), "*****")
        self.assertEqual(Masking("stars").apply("card", "1234"), "****")
        self.assertEqual(Masking("redact").apply("card", CARD), "[REDACTED]")
        self.assertEqual(Masking("label").apply("card number", CARD), "[masked card number]")


class PolicyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        keel("init", str(self.home), "--mode", "local")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_a_secret_points_to_the_keychain(self) -> None:
        source = Path(self.tmp.name) / "notes.md"
        source.write_text("deploy key AKIA" + "ABCDEFGHIJKLMNOP\n")
        code, out = keel("-C", str(self.home), "ingest", str(source), "--domain", "ops")
        self.assertEqual(code, 1)
        self.assertIn("keel hints secrets", out)
        code, out = keel("hints", "secrets")
        self.assertEqual(code, 0)
        self.assertIn("security add-generic-password", out)
        self.assertIn("secret-tool store", out)

    def configure(self, **settings: str) -> Kb:
        """Set keys of the masking: block in keel.yaml."""
        config = self.home / "keel.yaml"
        text = config.read_text()
        for key, value in settings.items():
            text = re.sub(rf"^  {key}: .*$", f"  {key}: {value}", text, count=1, flags=re.MULTILINE)
        config.write_text(text)
        return Kb.load(self.home)

    def test_empty_pack_list_turns_checks_off(self) -> None:
        kb = self.configure(packs="[]")
        self.assertEqual(kb.pii.scan(f"{CARD} {KEY}"), [])

    def test_off_action_skips_a_level(self) -> None:
        kb = self.configure(packs="[secrets, payment]", errors="off")
        self.assertEqual([f.label for f in kb.pii.scan(f"card {CARD}")], [])

    def test_mask_on_capture_keeps_the_ends(self) -> None:
        kb = self.configure(packs="[secrets, payment]", errors="mask", style="keep-ends")
        path = capture(kb, f"refund to card {CARD}", "refund", "me")
        self.assertIn("411" + "*" * 13 + "111", path.read_text())
        self.assertNotIn(CARD, path.read_text())

    def test_mask_never_hides_a_secret_in_a_stored_original(self) -> None:
        self.configure(packs="[secrets, payment]", errors="mask")
        note = Path(self.tmp.name) / "note.md"
        note.write_text(f"card {CARD}\n")
        code, out = keel("-C", str(self.home), "ingest", str(note), "--domain", "ops")
        self.assertEqual(code, 1)
        self.assertIn("blocked", out)

    def test_rule_action_overrides_the_level(self) -> None:
        (self.home / "pii").mkdir()
        rule = ["employee ID", "EMP-\\d{6}", None, "mask"]
        (self.home / "pii" / "staff.json").write_text(json.dumps({"errors": [rule]}))
        kb = self.configure(packs="[secrets, payment, staff]", style="redact")
        path = capture(kb, "owner EMP-123456", "owner", "me")
        self.assertIn("owner [REDACTED]", path.read_text())
        with self.assertRaises(KeelError):
            capture(kb, f"key {KEY}", "key", "me")

    def test_lint_fix_pii_masks_docs(self) -> None:
        self.configure(packs="[secrets, payment, infra]", warnings="mask", style="stars")
        doc = self.home / "kb" / "docs" / "ops" / "ops-db.md"
        doc.parent.mkdir(parents=True)
        meta = "id: ops-db\ntitle: DB\nsummary: s\ntype: note\nstatus: draft"
        doc.write_text(f"---\n{meta}\n---\n\nPrimary at 10.0.0.12\n")
        code, out = keel("-C", str(self.home), "lint")
        self.assertEqual(code, 1)
        self.assertIn("unmasked private IP address", out)
        code, out = keel("-C", str(self.home), "lint", "--mask")
        self.assertEqual(code, 0, out)
        self.assertIn("Primary at *********", doc.read_text())

    def test_lint_mask_leaves_what_allow_accepts(self) -> None:
        self.configure(packs="[infra]", warnings="mask", allow="[kb/docs/ops/ops-db.md]")
        doc = self.home / "kb" / "docs" / "ops" / "ops-db.md"
        doc.parent.mkdir(parents=True)
        meta = "id: ops-db\ntitle: DB\nsummary: s\ntype: note\nstatus: draft"
        doc.write_text(f"---\n{meta}\n---\n\nPrimary at 10.0.0.12\n")
        code, out = keel("-C", str(self.home), "lint", "--mask")
        self.assertEqual(code, 0, out)
        self.assertIn("Primary at 10.0.0.12", doc.read_text())


if __name__ == "__main__":
    unittest.main()
