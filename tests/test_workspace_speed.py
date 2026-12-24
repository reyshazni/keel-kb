"""Checks that fail if keel workspace gets slow on a big workspace with the user's own files."""

import contextlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path

from keel import cli

BOUND_SECONDS = 2.0
REPOS = 50
BIG_FILE_BYTES = 250 * 1024
SETTINGS_LINES = 5000
SETTINGS_FILES = (".claude/settings.json", ".codex/hooks.json", ".agents/hooks.json")


def keel(*argv: str) -> tuple[int, str, float]:
    out = io.StringIO()
    start = time.perf_counter()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue(), time.perf_counter() - start


class WorkspaceSpeedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name) / "big-team"
        self.kb_home = root / "team-kb"
        code, out, _ = keel("init", str(self.kb_home), "--mode", "local")
        self.assertEqual(code, 0, out)
        for i in range(REPOS):
            (root / f"service-{i:02d}" / ".git").mkdir(parents=True)
        line = "- a note the user wrote by hand, kept as it is.\n"
        notes = line * (BIG_FILE_BYTES // len(line))
        (root / "AGENTS.md").write_text(notes)
        (root / "CLAUDE.md").write_text(notes)
        # Indent 1 prints one line per key, plus the two braces.
        settings = json.dumps({f"key{i}": i for i in range(SETTINGS_LINES - 2)}, indent=1)
        for rel in SETTINGS_FILES:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(settings)

    def run_within_bound(self, *argv: str) -> None:
        code, out, seconds = keel("-C", str(self.kb_home), *argv)
        self.assertEqual(code, 0, out)
        self.assertLess(seconds, BOUND_SECONDS, f"{argv} took {seconds:.2f}s")

    def test_first_run_with_50_repositories_is_fast(self) -> None:
        self.run_within_bound("workspace")

    def test_second_run_with_no_change_is_fast(self) -> None:
        self.run_within_bound("workspace")
        self.run_within_bound("workspace")

    def test_check_is_fast(self) -> None:
        self.run_within_bound("workspace")
        self.run_within_bound("workspace", "--check")


if __name__ == "__main__":
    unittest.main()
