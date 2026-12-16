"""Checks that fail if keel init prompts misread answers or wait without a terminal."""

import contextlib
import io
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli, ui
from keel.agents import AGENTS


def answers(*replies: str) -> contextlib.ExitStack:
    stack = contextlib.ExitStack()
    stack.enter_context(unittest.mock.patch.object(ui, "interactive", return_value=True))
    stack.enter_context(unittest.mock.patch("builtins.input", side_effect=list(replies)))
    stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
    stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
    return stack


class PromptTest(unittest.TestCase):
    def test_choose_many(self) -> None:
        with answers("1,3"):
            self.assertEqual(ui.choose_many("?", AGENTS, AGENTS), ("claude", "antigravity"))
        with answers("9", "antigravity codex"):
            self.assertEqual(ui.choose_many("?", AGENTS, AGENTS), ("codex", "antigravity"))
        with answers(""):
            self.assertEqual(ui.choose_many("?", AGENTS, ("claude",)), ("claude",))

    def test_choose(self) -> None:
        with answers("2"):
            self.assertEqual(ui.choose("?", ("git", "local"), "git"), "local")
        with answers("nope", "local"):
            self.assertEqual(ui.choose("?", ("git", "local"), "git"), "local")

    def test_no_terminal_takes_defaults(self) -> None:
        with unittest.mock.patch.object(ui, "interactive", return_value=False):
            self.assertEqual(ui.choose("?", ("git", "local"), "git"), "git")
            self.assertEqual(ui.choose_many("?", AGENTS, ("codex",)), ("codex",))

    def test_init_asks_only_for_missing_flags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, answers("local", "2"):
            self.assertEqual(cli.main(["init", f"{tmp}/kb"]), 0)
            config = (Path(tmp) / "kb" / "keel.yaml").read_text()
            self.assertIn("mode: local", config)
            self.assertIn("agents: [codex]", config)
        with tempfile.TemporaryDirectory() as tmp, answers():
            argv = ["init", f"{tmp}/kb", "--mode", "git", "--agents", "codex", "--publish", "push"]
            self.assertEqual(cli.main(argv), 0)
            self.assertIn("publish: push", (Path(tmp) / "kb" / "keel.yaml").read_text())


if __name__ == "__main__":
    unittest.main()
