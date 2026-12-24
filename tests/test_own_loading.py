"""Checks that keel decides from the user's files whether Claude Code loads AGENTS.md."""

import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel.own.block import put_block
from keel.own.loading import Facts, decide, probe


class LoadingTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.home = self.top / "home"
        self.ws = self.home / "ws"
        self.ws.mkdir(parents=True)
        env = unittest.mock.patch.dict(os.environ, {"HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)

    def put(self, path: str, text: str = "mine\n") -> None:
        file = self.top / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def run_probe(self) -> tuple[Facts, tuple[str, str | None]]:
        facts = probe(self.ws, ceiling=self.top)
        return facts, decide(facts)

    def assert_notice(self, got: tuple[str, str | None]) -> None:
        self.assertEqual(got[0], "own")
        self.assertIn("AGENTS.md", got[1] or "")
        self.assertIn("Claude Code", got[1] or "")

    def test_no_agent_file_imports(self) -> None:
        self.assertEqual(self.run_probe()[1], ("imports", None))

    def test_agents_md_alone_imports(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.assertEqual(self.run_probe()[1], ("imports", None))

    def test_hidden_by_a_file_makes_own_with_notice(self) -> None:
        for hider in ("home/ws/CLAUDE.local.md", "home/ws/.claude/CLAUDE.md", "home/CLAUDE.md"):
            with self.subTest(hider=hider):
                self.put("home/ws/AGENTS.md")
                self.put(hider)
                facts, got = self.run_probe()
                self.assertTrue(facts.hidden)
                self.assert_notice(got)
                (self.top / hider).unlink()

    def test_user_level_claude_md_never_hides(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put("home/.claude/CLAUDE.md")
        facts, got = self.run_probe()
        self.assertFalse(facts.hidden)
        self.assertEqual(got, ("imports", None))

    def test_same_names_above_the_home_folder_hide(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put(".claude/CLAUDE.md")
        self.assert_notice(self.run_probe()[1])

    def test_block_only_claude_md_counts_as_absent(self) -> None:
        self.put("home/ws/CLAUDE.md", put_block("", "@AGENTS.md", "CLAUDE.md"))
        facts, _ = self.run_probe()
        self.assertFalse(facts.imports)
        self.assertFalse(facts.claude_md)

    def test_block_only_hider_counts_as_absent(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put("home/ws/CLAUDE.local.md", put_block("", "x", "CLAUDE.local.md"))
        self.assertEqual(self.run_probe()[1], ("imports", None))

    def test_unparsable_parent_file_is_all_the_users(self) -> None:
        for text in ("```\nnever closed\n", "<!-- BEGIN:keel -->\n"):
            with self.subTest(text=text):
                self.put("home/ws/AGENTS.md")
                self.put("home/CLAUDE.md", text)
                facts, got = self.run_probe()
                self.assertTrue(facts.hidden)
                self.assert_notice(got)

    def test_claude_md_alone_is_own(self) -> None:
        self.put("home/ws/CLAUDE.md")
        self.assertEqual(self.run_probe()[1], ("own", None))

    def test_both_files_without_import_is_own(self) -> None:
        self.put("home/ws/CLAUDE.md")
        self.put("home/ws/AGENTS.md")
        self.assertEqual(self.run_probe()[1], ("own", None))

    def test_import_line_makes_user(self) -> None:
        for line in ("@AGENTS.md", "@./AGENTS.md"):
            with self.subTest(line=line):
                self.put("home/ws/AGENTS.md")
                self.put("home/ws/CLAUDE.md", f"# Notes\n{line}\n")
                facts, got = self.run_probe()
                self.assertTrue(facts.imports)
                self.assertEqual(got, ("user", None))

    def test_import_inside_a_fence_is_not_an_import(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put("home/ws/CLAUDE.md", "```\n@AGENTS.md\n```\n")
        facts, got = self.run_probe()
        self.assertFalse(facts.imports)
        self.assertEqual(got, ("own", None))

    def test_import_inside_a_longer_fence_that_holds_a_shorter_one_is_not_an_import(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put("home/ws/CLAUDE.md", "````\n```\n@AGENTS.md\n```\n````\n")
        facts, got = self.run_probe()
        self.assertFalse(facts.imports)
        self.assertEqual(got, ("own", None))

    def test_import_inside_a_fence_a_list_item_opens_is_not_an_import(self) -> None:
        self.put("home/ws/AGENTS.md")
        self.put("home/ws/CLAUDE.md", "1. ```sh\n   @AGENTS.md\n   ```\n")
        self.assertFalse(self.run_probe()[0].imports)

    def test_links_between_the_two_files_are_own(self) -> None:
        for src, dst in (("AGENTS.md", "CLAUDE.md"), ("CLAUDE.md", "AGENTS.md")):
            with self.subTest(link=f"{dst} -> {src}"):
                self.put(f"home/ws/{src}")
                (self.ws / dst).symlink_to(src)
                facts, got = self.run_probe()
                self.assertTrue(facts.linked)
                self.assertEqual(got, ("own", None))
                (self.ws / dst).unlink()
                (self.ws / src).unlink()


if __name__ == "__main__":
    unittest.main()
