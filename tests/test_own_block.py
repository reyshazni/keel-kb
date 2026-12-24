"""Checks that the keel block survives odd line ends, a BOM, fences, and broken markers."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from keel import cli
from keel.errors import KeelError
from keel.own.block import BEGIN, END, block_body, find_block, put_block, strip_block

NAME = "AGENTS.md"
BLOCK = f"{BEGIN}\nbody\n{END}\n"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class BlockTest(unittest.TestCase):
    def test_lf_file_find_body_and_replace_touch_only_the_block(self) -> None:
        text = f"before\n\n{BLOCK}after\n"
        start = len("before\n\n")
        self.assertEqual(find_block(text, NAME), (start, start + len(BLOCK)))
        self.assertEqual(block_body(text, NAME), "body")
        self.assertEqual(put_block(text, "new", NAME), f"before\n\n{BEGIN}\nnew\n{END}\nafter\n")

    def test_crlf_file_gets_crlf_lines_and_round_trips(self) -> None:
        text = "mine\r\nrules\r\n"
        out = put_block(text, "a\nb", NAME)
        self.assertEqual(out, f"{text}\r\n{BEGIN}\r\na\r\nb\r\n{END}\r\n")
        self.assertNotIn("\n", out.replace("\r\n", ""))
        self.assertEqual(strip_block(out, NAME), text)
        self.assertEqual(block_body(out, NAME), "a\nb")

    def test_the_first_line_end_sets_the_eol(self) -> None:
        lf_first = "a\nb\r\n"
        self.assertTrue(put_block(lf_first, "x", NAME).endswith(f"{END}\n"))
        self.assertNotIn("\r\n", put_block(lf_first, "x", NAME)[len(lf_first) :])
        crlf_first = "a\r\nb\n"
        self.assertTrue(put_block(crlf_first, "x", NAME).endswith(f"{END}\r\n"))

    def test_no_final_newline_and_a_trailing_blank_line_round_trip(self) -> None:
        for text in ("mine", "mine\n\n", "mine\r\n\r\n", "mine\n \n"):
            out = put_block(text, "x", NAME)
            self.assertTrue(out.startswith(text), repr(text))
            self.assertEqual(strip_block(out, NAME), text, repr(text))

    def test_a_bom_stays_the_first_character(self) -> None:
        text = "\ufeff# mine\n"
        out = put_block(text, "x", NAME)
        self.assertEqual(out[0], "\ufeff")
        self.assertEqual(strip_block(out, NAME), text)
        self.assertEqual(strip_block(put_block("\ufeff", "x", NAME), NAME), "\ufeff")

    def test_a_bom_before_a_marker_on_the_first_line_still_counts(self) -> None:
        text = f"\ufeff{BLOCK}"
        self.assertEqual(find_block(text, NAME), (1, len(text)))
        self.assertEqual(put_block(text, "x", NAME).count(BEGIN), 1)

    def test_an_empty_file_gets_the_block_only(self) -> None:
        out = put_block("", "x", NAME)
        self.assertEqual(out, f"{BEGIN}\nx\n{END}\n")
        self.assertEqual(strip_block(out, NAME), "")

    def test_text_written_after_the_block_is_kept_and_not_joined(self) -> None:
        for eol in ("\n", "\r\n"):
            before = f"top{eol}"
            after = f"bottom{eol}"
            out = put_block(before, "x", NAME)
            stripped = strip_block(out + after, NAME)
            self.assertEqual(stripped, f"{before}{eol}{after}")
            self.assertTrue(stripped.startswith(before))
            self.assertTrue(stripped.endswith(after))

    def test_a_marker_inside_a_sentence_or_with_text_after_it_is_ignored(self) -> None:
        text = f"see {BEGIN} here\n{END} trailing\nx{END}\n"
        self.assertIsNone(find_block(text, NAME))
        out = put_block(text, "x", NAME)
        self.assertEqual(out.count(f"\n{BEGIN}\n"), 1)
        self.assertEqual(strip_block(out, NAME), text)

    def test_a_marker_inside_a_fence_is_ignored(self) -> None:
        for fence in ("```", "~~~", "````"):
            text = f"{fence}\n{BEGIN}\nx\n{END}\n{fence}\n"
            self.assertIsNone(find_block(text, NAME), fence)
            out = put_block(text, "y", NAME)
            self.assertEqual(strip_block(out, NAME), text, fence)

    def test_a_longer_fence_holds_a_shorter_one(self) -> None:
        text = f"````\n```\n{BEGIN}\nx\n{END}\n```\n````\nafter\n"
        self.assertIsNone(find_block(text, NAME))
        out = put_block(text, "y", NAME)
        self.assertEqual(strip_block(out, NAME), text)
        self.assertEqual(put_block(out, "y", NAME), out)

    def test_another_fence_character_does_not_close_a_fence(self) -> None:
        text = f"```\n~~~\n{BEGIN}\n{END}\n```\n"
        self.assertIsNone(find_block(text, NAME))

    def test_an_indented_fence_closes_and_a_marker_after_it_counts(self) -> None:
        text = f"```\ncode\n   ```\n{BLOCK}"
        self.assertEqual(find_block(text, NAME), (len("```\ncode\n   ```\n"), len(text)))

    def test_a_fence_opened_on_a_list_item_line_closes(self) -> None:
        for item, fence in (("1.", "```"), ("-", "```"), ("*", "```"), ("+", "```"), ("-", "~~~")):
            text = f"{item} {fence}sh\n   npm test\n   {fence}\n"
            with self.subTest(text=text):
                self.assertIsNone(find_block(text, NAME))
                out = put_block(text, "x", NAME)
                self.assertEqual(out, f"{text}\n{BEGIN}\nx\n{END}\n")
                self.assertEqual(strip_block(out, NAME), text)

    def test_a_tab_after_the_marker_or_before_the_closer_still_closes_the_fence(self) -> None:
        for head in (
            "-\t```sh\n\tnpm\n\t```\n",
            "1.\t```sh\n\tnpm\n\t```\n",
            "- ```sh\n\tnpm\n\t```\n",
        ):
            with self.subTest(head=head):
                self.assertIsNone(find_block(head, NAME))
                out = put_block(head, "x", NAME)
                self.assertEqual(out, f"{head}\n{BEGIN}\nx\n{END}\n")
                self.assertEqual(find_block(f"{head}{BLOCK}", NAME), (len(head), len(head + BLOCK)))

    def test_a_block_below_a_list_item_fence_is_found(self) -> None:
        head = "1. ```sh\n   npm test\n   ```\n"
        text = f"{head}{BLOCK}"
        self.assertEqual(find_block(text, NAME), (len(head), len(text)))

    def test_a_marker_inside_a_fence_a_list_item_opens_is_not_a_block(self) -> None:
        text = f"- ```sh\n  {BEGIN}\n  x\n  {END}\n  ```\n"
        self.assertIsNone(find_block(text, NAME))
        self.assertEqual(strip_block(put_block(text, "y", NAME), NAME), text)

    def test_a_list_item_line_inside_an_open_fence_does_not_close_it(self) -> None:
        text = f"````\n- ```sh\n{BEGIN}\nx\n{END}\n````\n"
        self.assertIsNone(find_block(text, NAME))

    def test_a_list_item_fence_never_closed_gets_the_block_added_unindented(self) -> None:
        for text in ("1. ```sh\n   npm test\n", f"- ~~~\n  {BEGIN}\n", "- ```sh\n  make"):
            with self.subTest(text=text):
                out = put_block(text, "x", NAME)
                self.assertEqual(out, f"{text}\n{BEGIN}\nx\n{END}\n")
                self.assertEqual(strip_block(out, NAME), text)

    def test_a_list_item_fence_ends_with_the_item_and_the_next_line_is_normal_text(self) -> None:
        mine = "- ```sh\n  make\n\n## Rules\nBe nice\n"
        out = put_block(mine, "x", NAME)
        self.assertEqual(out, f"{mine}\n{BEGIN}\nx\n{END}\n")
        self.assertEqual(strip_block(out, NAME), mine)
        above = f"{mine}{BLOCK}"
        self.assertEqual(find_block(above, NAME), (len(mine), len(above)))

    def test_the_line_that_ends_a_list_item_fence_can_open_a_fence(self) -> None:
        text = f"- ```sh\n  make\n~~~\n{BEGIN}\nx\n{END}\n~~~\n"
        self.assertIsNone(find_block(text, NAME))
        self.assertEqual(strip_block(put_block(text, "y", NAME), NAME), text)

    def test_an_unindented_fence_line_ends_the_item_and_opens_a_new_fence(self) -> None:
        for fence in ("```", "~~~"):
            text = f"- {fence}sh\n  make\n{fence}\n"
            with self.subTest(fence=fence):
                with self.assertRaises(KeelError):
                    put_block(text, "x", NAME)
                self.assertIsNone(find_block(f"{text}{BEGIN}\nx\n{END}\n{fence}\n", NAME))
        self.assertIsNone(find_block(f"\n* ~~~\n~~~\n{BEGIN}\nx\n{END}\n", NAME))
        with self.assertRaises(KeelError):
            put_block("-\t```\n```\n", "x", NAME)

    def test_a_closer_at_the_item_content_indent_still_closes_the_item_fence(self) -> None:
        for closer in ("  ```", "     ```"):
            text = f"- ```sh\n  make\n{closer}\n"
            with self.subTest(closer=closer):
                self.assertEqual(put_block(text, "x", NAME), f"{text}\n{BEGIN}\nx\n{END}\n")

    def test_a_fence_outside_a_list_indented_three_is_not_closed_by_five_spaces(self) -> None:
        for fence in ("```", "~~~"):
            text = f"   {fence}md\n     {fence}\n{BEGIN}\nx\n{END}\n   {fence}\n"
            with self.subTest(fence=fence):
                self.assertIsNone(find_block(text, NAME))
                self.assertEqual(strip_block(put_block(text, "y", NAME), NAME), text)

    def test_a_marker_with_spaces_or_tabs_around_it_counts(self) -> None:
        text = f"x\n  {BEGIN} \t\nbody\n   {END}  \n"
        self.assertEqual(find_block(text, NAME), (2, len(text)))
        self.assertEqual(block_body(text, NAME), "body")

    def test_a_marker_indented_four_columns_or_a_tab_is_an_example_not_a_block(self) -> None:
        example = "    {0}\n    mine\n    {1}\n"
        for lead in ("    ", "\t"):
            shown = example.replace("    ", lead)
            for text in (
                shown.format(BEGIN, END),
                f"- Example:\n\n{lead}```md\n{shown.format(BEGIN, END)}{lead}```\n",
                f"Example:\n\n{shown.format(BEGIN, END)}",
            ):
                self.assertIsNone(find_block(text, NAME), repr(text))
                put = put_block(text, "y", NAME)
                self.assertTrue(put.startswith(text), repr(text))
                self.assertEqual(find_block(put, NAME), (len(text) + 1, len(put)))

    def test_only_spaces_and_tabs_pad_a_marker(self) -> None:
        for pad in ("\u00a0", "\u2028", "\x0b", "\x0c"):
            text = f"{pad}{BEGIN}\n"
            self.assertIsNone(find_block(text, NAME), repr(pad))

    def test_a_broken_block_raises_by_name(self) -> None:
        for text in (
            f"a\n{BEGIN}\nb\n",
            f"a\n{END}\nb\n",
            f"{END}\nmid\n{BEGIN}\n",
            f"{BLOCK}\n{BLOCK}",
        ):
            for call in (
                lambda t: find_block(t, NAME),
                lambda t: put_block(t, "x", NAME),
                lambda t: strip_block(t, NAME),
                lambda t: block_body(t, NAME),
            ):
                with self.assertRaises(KeelError, msg=repr(text)) as caught:
                    call(text)
                self.assertIn(NAME, str(caught.exception))

    def test_adding_a_block_after_a_fence_that_is_never_closed_raises_by_name(self) -> None:
        for text in ("mine\n```\ncode\n", "~~~\nmore\n", f"```\n{BEGIN}\nx\n"):
            with self.assertRaises(KeelError, msg=repr(text)) as caught:
                put_block(text, "x", NAME)
            self.assertIn(NAME, str(caught.exception))
            self.assertIn("close", str(caught.exception))

    def test_a_block_before_a_fence_that_is_never_closed_is_found_and_replaced(self) -> None:
        tail = "```\nopen\n"
        text = f"mine\n{BLOCK}\n{tail}"
        start = len("mine\n")
        self.assertEqual(find_block(text, NAME), (start, start + len(BLOCK)))
        self.assertEqual(block_body(text, NAME), "body")
        self.assertEqual(put_block(text, "new", NAME), f"mine\n{BEGIN}\nnew\n{END}\n\n{tail}")
        self.assertEqual(strip_block(text, NAME), f"mine\n\n{tail}")

    def test_no_block_and_a_fence_that_is_never_closed_finds_nothing(self) -> None:
        text = f"mine\n```\n{BEGIN}\nx\n{END}\n"
        self.assertIsNone(find_block(text, NAME))
        self.assertIsNone(block_body(text, NAME))
        self.assertEqual(strip_block(text, NAME), text)

    def test_a_block_that_ends_inside_a_fence_that_is_never_closed_raises(self) -> None:
        text = f"{BEGIN}\nx\n```\n{END}\n"
        for call in (find_block, strip_block, block_body):
            with self.assertRaises(KeelError, msg=call.__name__) as caught:
                call(text, NAME)
            self.assertIn(NAME, str(caught.exception))


class WorkspaceBlockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.md = self.root / NAME

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def test_bytes_that_are_not_utf8_stay_equal_outside_the_block(self) -> None:
        mine = b"\xff\xfe my caf\xe9 rule\r\n"
        self.md.write_bytes(mine)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        data = self.md.read_bytes()
        self.assertTrue(data.startswith(mine + b"\r\n" + BEGIN.encode() + b"\r\n"), data)
        self.assertTrue(data.endswith(END.encode() + b"\r\n"))
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(self.md.read_bytes(), data)

    def test_a_broken_block_stops_keel_workspace_and_the_file_is_unchanged(self) -> None:
        for original in (f"mine\n{BEGIN}\nhalf\n", f"{BLOCK}\n{BLOCK}", "mine\n```\nopen\n"):
            self.md.write_bytes(original.encode())
            code, out = self.run_keel("workspace")
            self.assertEqual(code, 1, out)
            self.assertIn(NAME, out)
            self.assertEqual(self.md.read_bytes(), original.encode())
            self.assertEqual(sorted(self.root.glob("AGENTS.md.keel-backup-*")), [])


if __name__ == "__main__":
    unittest.main()
