"""Checks that keel doctor probes the hooks in the workspace's own agent files."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from typing import Any

from keel import cli

REPO = Path(__file__).resolve().parent.parent
CLAUDE = ".claude/settings.json"
CODEX = ".codex/hooks.json"
AGY = ".agents/hooks.json"
# Sorts before "keel", so a doctor that takes the first command alphabetically picks this one.
ALLOW = "echo allow"
GROUP = {"matcher": "Bash", "hooks": [{"type": "command", "command": ALLOW}]}
USER = {
    CLAUDE: {"hooks": {"PreToolUse": [GROUP]}},
    CODEX: {"hooks": {"PreToolUse": [GROUP]}},
    AGY: {"keel-guard": {"enabled": True, "PreToolUse": [GROUP]}},
}
BLOCKS = "the workspace hook blocks a write to the KB's raw/"


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


def groups(tree: dict[str, Any]) -> list[dict[str, Any]]:
    node = tree.get("hooks") or tree["keel-guard"]
    return node["PreToolUse"]  # type: ignore[no-any-return]


class DoctorWorkspaceHooksTest(unittest.TestCase):
    def setUp(self) -> None:
        path = f"{REPO / 'bin'}{os.pathsep}{os.environ['PATH']}"
        patch = unittest.mock.patch.dict("os.environ", {"PATH": path})
        patch.start()
        self.addCleanup(patch.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "payments-team"
        self.kb = self.root / "team-kb"
        keel("init", str(self.kb), "--mode", "local")

    def doctor(self) -> tuple[int, str]:
        return keel("-C", str(self.kb), "doctor")

    def set_up_workspace(self) -> None:
        for rel, tree in USER.items():
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(tree))
        code, out = keel("-C", str(self.kb), "workspace")
        self.assertEqual(code, 0, out)

    def test_every_agent_file_with_a_user_hook_first_is_probed(self) -> None:
        self.set_up_workspace()
        for rel in USER:
            self.assertEqual(
                groups(json.loads((self.root / rel).read_text()))[0], GROUP, rel
            )  # the user hook really comes first
        _, out = self.doctor()
        for agent in ("claude", "codex", "antigravity"):
            self.assertIn(f"[✓] hooks     {agent}: {BLOCKS}", out)

    def test_keel_hook_first_and_a_user_hook_second_is_blocked_too(self) -> None:
        self.set_up_workspace()
        for rel in USER:
            path = self.root / rel
            tree = json.loads(path.read_text())
            groups(tree).reverse()
            path.write_text(json.dumps(tree))
        _, out = self.doctor()
        for agent in ("claude", "codex", "antigravity"):
            self.assertIn(f"[✓] hooks     {agent}: {BLOCKS}", out)

    def test_a_deleted_keel_hook_in_the_workspace_file_fails(self) -> None:
        self.set_up_workspace()
        path = self.root / CLAUDE
        tree = json.loads(path.read_text())
        tree["hooks"]["PreToolUse"] = [GROUP]
        path.write_text(json.dumps(tree))
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"\[✗\] hooks\s+claude: .*workspace.*   fix: keel workspace")
        self.assertIn("[✓] hooks     claude: the hook blocks a write to raw/", out)  # the KB copy

    def test_a_broken_workspace_codex_file_fails_when_the_kb_copies_are_fine(self) -> None:
        self.set_up_workspace()
        (self.root / CODEX).write_text("{ not json")
        code, out = self.doctor()
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"\[✗\] hooks\s+codex: .*workspace.*   fix: keel workspace")
        self.assertIn("[✓] hooks     codex: the hook blocks a write to raw/", out)

    def test_a_workspace_that_is_not_set_up_is_not_probed(self) -> None:
        code, out = self.doctor()
        self.assertNotIn("workspace hook", out)
        self.assertIn("not set up", out)
        self.assertNotIn("[✗]", out)
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
