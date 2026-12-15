"""Checks that fail if keel doctor misses a broken setup or leaks names into its report."""

import contextlib
import io
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli

REPO = Path(__file__).resolve().parent.parent


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class DoctorTest(unittest.TestCase):
    def setUp(self) -> None:
        # The hooks call keel from PATH, as an agent does: use this checkout's keel.
        path = f"{REPO / 'bin'}{os.pathsep}{os.environ['PATH']}"
        self.patch = unittest.mock.patch.dict("os.environ", {"PATH": path})
        self.patch.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "acme-secret-client"
        keel("init", str(self.home), "--mode", "local", "--name", "Acme Secret Client")

    def tearDown(self) -> None:
        self.tmp.cleanup()
        self.patch.stop()

    def test_a_new_kb_passes_and_the_report_names_nothing(self) -> None:
        note = self.home / "kb" / "docs" / "ops" / "ops-a.md"
        note.parent.mkdir(parents=True)
        note.write_text("---\nid: ops-a\n---\nwrite to jane.doe@corp.example\n")
        code, out = keel("-C", str(self.home), "doctor")
        self.assertIn("[✓] hooks     claude: the hook blocks a write to raw/", out)
        for leak in ("acme", "Secret", "jane", str(Path.home()), self.tmp.name):
            self.assertNotIn(leak, out)
        self.assertEqual(code, 1, out)  # the note above fails lint
        self.assertIn("[✗] lint", out)

    def test_a_missing_hook_file_is_a_problem(self) -> None:
        (self.home / ".claude" / "settings.json").unlink()
        code, out = keel("-C", str(self.home), "doctor")
        self.assertEqual(code, 1)
        self.assertIn("claude: .claude/settings.json is missing   fix: keel upgrade", out)

    def test_works_outside_a_kb(self) -> None:
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        code, out = keel("-C", str(empty), "doctor")
        self.assertIn("no keel.yaml", out)
        self.assertIn("Environment", out)
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
