"""Checks that fail if an agent entry in keel/agents.py is incomplete, so adding one is safe."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from keel import cli, guard
from keel.agents import REGISTRY
from keel.project import ASSETS


class RegistryTest(unittest.TestCase):
    def test_every_agent_entry_is_complete(self) -> None:
        for agent in REGISTRY.values():
            with self.subTest(agent=agent.name):
                self.assertIn(agent.hook_file, agent.files)
                for asset in agent.files.values():
                    self.assertTrue((ASSETS / asset).is_file(), asset)
                self.assertTrue(agent.settings)
                self.assertTrue(agent.file_tools or agent.shell_tools or agent.patch_tools)

    def test_the_guard_blocks_each_agents_probe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "kb"
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(["init", str(home), "--mode", "local"])
            for agent in REGISTRY.values():
                with self.subTest(agent=agent.name):
                    reason, _ = guard.decide({**agent.probe, "cwd": str(home)}, None)
                    self.assertIsNotNone(reason)


if __name__ == "__main__":
    unittest.main()
