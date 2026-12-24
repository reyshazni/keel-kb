"""Checks that a crashed system stops a benchmark, instead of scoring as no hits."""

import os
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from bench import answers, beir


class BenchFailureTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_a_failed_keel_search_raises(self) -> None:
        with self.assertRaises(subprocess.CalledProcessError):
            beir.keel_search(self.root / "missing")("refund")

    def test_a_failed_agent_run_is_not_an_answer(self) -> None:
        fake = self.root / "claude"
        fake.write_text("#!/bin/sh\necho 'not signed in' >&2\nexit 1\n")
        fake.chmod(0o755)
        path = f"{self.root}{os.pathsep}{os.environ['PATH']}"
        with (
            unittest.mock.patch.dict("os.environ", {"PATH": path}),
            self.assertRaisesRegex(RuntimeError, "not signed in"),
        ):
            answers.claude("q", self.root, [])


if __name__ == "__main__":
    unittest.main()
