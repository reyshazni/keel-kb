"""Checks that a workspace from keel 1.4.0 or older converts to blocks and loses no user line."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli, workspace
from keel.errors import KeelError
from keel.kb import Kb, today
from keel.own.block import BEGIN, END, block_body, strip_block
from keel.own.record import RECORD, load_record

# Text keel wrote, harvested from the git history of keel/assets/workspace-AGENTS.md and
# keel/workspace.py. Each tuple is (versions, the text with {kb} and {repos} to fill in).
MARKER = "<!-- Managed by keel. `keel workspace` writes this file from {kb}/keel.yaml. -->\n"
_HEAD = (
    "# Workspace\n\n"
    "Start your agent in this folder. It holds one knowledge base and the team's code "
    "repositories. This folder is not a git repository: `{kb}/` and each code repository have "
    "their own git.\n\n"
    "| Folder | What it is |\n|---|---|\n"
    "| `{kb}/` | The knowledge base. Follow `{kb}/AGENTS.md` and `{kb}/AGENTS.local.md` for every "
    "question and every change to knowledge |\n"
    "{repos}\n\n"
)
_FIRST = (
    "- `keel` finds `{kb}/` from here. Paths it prints are relative to `{kb}/`, for example "
    "`{kb}/kb/docs/...`.\n"
)
_LATER = (
    "- `keel` finds `{kb}/` from here. Paths it prints are relative to `{kb}/`. Add the prefix "
    "here: `kb/docs/x.md` is `{kb}/kb/docs/x.md`. Use the prefixed path in citation links.\n"
    "- Run git for the KB inside it: `git -C {kb} status`.\n"
)
_TAIL = (
    "- Before you change code in a repository, read its `AGENTS.md`, `CLAUDE.md`, or "
    "`README.md`, and follow it.\n"
    "- Run git inside each repository: `git -C <folder> status`.\n"
)
VERSIONS = {"1.0.x": _FIRST, "1.1.0 to 1.4.0": _LATER}
CLAUDE_MD = MARKER + "@AGENTS.md\n@{kb}/AGENTS.md\n@{kb}/AGENTS.local.md\n"
REPO_ROW = "| `payments-service/` | Code repository, its own git |\n"


def legacy_agents(bullets: str = _LATER, *, repos: bool = False) -> str:
    text = MARKER + _HEAD + bullets + _TAIL
    return text.replace("{repos}\n", REPO_ROW if repos else "").replace("{kb}", "team-kb")


def legacy_claude() -> str:
    return CLAUDE_MD.replace("{kb}", "team-kb")


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class LegacyMdTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.agents = self.root / "AGENTS.md"
        self.claude = self.root / "CLAUDE.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def legacy(self, agents: str | None = None, claude: str | None = None) -> None:
        self.agents.write_text(agents if agents is not None else legacy_agents())
        self.claude.write_text(claude if claude is not None else legacy_claude())

    def convert(self) -> workspace.Run:
        return workspace.workspace(Kb.load(self.kb_home), check=False)

    def backups(self, name: str) -> list[Path]:
        return sorted(self.root.glob(f"{name}.keel-backup-*"))

    def only_block(self, path: Path) -> None:
        text = path.read_text()
        self.assertTrue(text.startswith(BEGIN + "\n"), text)
        self.assertTrue(text.endswith(END + "\n"), text)
        self.assertEqual(strip_block(text, path.name), "")

    def test_unchanged_files_become_only_a_block_with_no_backup(self) -> None:
        self.legacy()
        run = self.convert()
        self.only_block(self.agents)
        self.only_block(self.claude)
        self.assertEqual(self.backups("AGENTS.md") + self.backups("CLAUDE.md"), [])
        self.assertEqual(run.notes, [])
        record = load_record(self.root)
        assert record is not None
        self.assertEqual(record.claude, "imports")
        self.assertFalse(record.legacy)
        self.assertEqual(
            (block_body(self.claude.read_text(), "CLAUDE.md") or "")[:11], "@AGENTS.md\n"
        )

    def test_every_older_version_unchanged_becomes_only_a_block(self) -> None:
        for label, bullets in VERSIONS.items():
            with self.subTest(version=label):
                for f in (self.agents, self.claude, self.root / RECORD):
                    f.unlink(missing_ok=True)
                self.legacy(legacy_agents(bullets, repos=True))
                self.convert()
                self.only_block(self.agents)
                self.only_block(self.claude)
                self.assertEqual(self.backups("AGENTS.md"), [])

    def test_agents_md_keeps_added_user_lines_and_is_backed_up(self) -> None:
        original = legacy_agents() + "- Use tabs.\n- Never touch prod.\n"
        self.legacy(agents=original)
        run = self.convert()
        text = self.agents.read_text()
        self.assertIn("- Use tabs.\n- Never touch prod.\n", text)
        self.assertNotIn("# Workspace\n\nStart your agent", strip_block(text, "AGENTS.md"))
        self.assertNotIn("Managed by keel", strip_block(text, "AGENTS.md"))
        self.assertEqual(text.count(BEGIN), 1)
        (backup,) = self.backups("AGENTS.md")
        self.assertEqual(backup.read_text(), original)
        self.assertTrue(any("AGENTS.md" in n for n in run.notes), run.notes)
        self.assertEqual(self.backups("CLAUDE.md"), [])

    def test_claude_md_keeps_added_user_lines_and_is_backed_up(self) -> None:
        original = legacy_claude() + "Answer in Spanish.\n@docs/style.md\n"
        self.legacy(claude=original)
        run = self.convert()
        text = self.claude.read_text()
        self.assertEqual(strip_block(text, "CLAUDE.md"), "Answer in Spanish.\n@docs/style.md\n")
        (backup,) = self.backups("CLAUDE.md")
        self.assertEqual(backup.read_text(), original)
        self.assertTrue(any("CLAUDE.md" in n for n in run.notes), run.notes)

    def test_a_line_the_user_changed_stays_and_the_file_is_named(self) -> None:
        mine = "- Run git inside each repository, with -C: `git -C <folder> status`.\n"
        original = legacy_agents().replace(_TAIL.splitlines(keepends=True)[1], mine)
        self.legacy(agents=original)
        run = self.convert()
        text = strip_block(self.agents.read_text(), "AGENTS.md")
        self.assertEqual(text, mine)
        (backup,) = self.backups("AGENTS.md")
        self.assertEqual(backup.read_text(), original)
        self.assertTrue(any("AGENTS.md" in n for n in run.notes), run.notes)

    def test_repository_rows_are_removed_as_keels(self) -> None:
        self.legacy(agents=legacy_agents(repos=True) + "| `mine/` | My own folder |\n")
        self.convert()
        text = strip_block(self.agents.read_text(), "AGENTS.md")
        self.assertEqual(text, "| `mine/` | My own folder |\n")

    def test_a_user_table_below_keels_text_keeps_its_separator(self) -> None:
        table = "| Env | Owner |\n|---|---|\n| prod | me |\n"
        self.legacy(agents=legacy_agents() + table)
        self.convert()
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), table)

    def test_a_second_copy_of_a_line_keel_wrote_once_is_the_users(self) -> None:
        extra = "# Workspace\n- Run git for the KB inside it: `git -C team-kb status`.\n"
        self.legacy(agents=legacy_agents() + extra)
        self.convert()
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), extra)

    def test_a_crash_on_the_second_file_then_a_new_run_loses_nothing(self) -> None:
        agents = legacy_agents() + "- Use tabs.\n"
        claude = legacy_claude() + "Answer in Spanish.\n"
        self.legacy(agents=agents, claude=claude)
        real = os.replace

        def fail_on_claude(src: object, dst: object) -> None:
            if Path(str(dst)).name == "CLAUDE.md":
                raise OSError(5, "disk error")
            real(src, dst)  # type: ignore[arg-type]

        with (
            unittest.mock.patch("os.replace", side_effect=fail_on_claude),
            self.assertRaises(KeelError),
        ):
            self.convert()
        self.assertEqual(self.claude.read_text(), claude)
        record = load_record(self.root)
        assert record is not None
        self.assertTrue(record.legacy)
        self.convert()
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), "- Use tabs.\n")
        self.assertEqual(strip_block(self.claude.read_text(), "CLAUDE.md"), "Answer in Spanish.\n")
        record = load_record(self.root)
        assert record is not None
        self.assertFalse(record.legacy)
        self.assertEqual([b.read_text() for b in self.backups("AGENTS.md")], [agents])
        # The failed run and the new run each copied the file: both copies are the original.
        self.assertEqual({b.read_text() for b in self.backups("CLAUDE.md")}, {claude})

    def test_a_renamed_kb_folder_converts_and_keeps_user_text(self) -> None:
        self.legacy(
            agents=legacy_agents() + "- Use tabs.\n", claude=legacy_claude() + "Be brief.\n"
        )
        self.kb_home = self.kb_home.rename(self.root / "new-kb")
        self.convert()
        for path, user in ((self.agents, "- Use tabs.\n"), (self.claude, "Be brief.\n")):
            text = path.read_text()
            self.assertNotIn("team-kb", text)
            self.assertIn("new-kb/AGENTS.md", text)
            self.assertEqual(strip_block(text, path.name), user)
            self.assertEqual(len(self.backups(path.name)), 1)
        after = (self.agents.read_text(), self.claude.read_text())
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual((self.agents.read_text(), self.claude.read_text()), after)

    def test_a_renamed_kb_folder_converts_with_no_user_text(self) -> None:
        self.legacy()
        self.kb_home = self.kb_home.rename(self.root / "new-kb")
        self.convert()
        for path in (self.agents, self.claude):
            self.only_block(path)
            self.assertNotIn("team-kb", path.read_text())
            self.assertEqual(self.backups(path.name), [])

    def test_a_crash_after_agents_md_on_a_renamed_workspace_finishes_on_the_next_run(self) -> None:
        agents, claude = legacy_agents() + "- Use tabs.\n", legacy_claude() + "Be brief.\n"
        self.legacy(agents=agents, claude=claude)
        self.kb_home = self.kb_home.rename(self.root / "new-kb")
        real = os.replace

        def fail_on_claude(src: object, dst: object) -> None:
            if Path(str(dst)).name == "CLAUDE.md":
                raise OSError(5, "disk error")
            real(src, dst)  # type: ignore[arg-type]

        with (
            unittest.mock.patch("os.replace", side_effect=fail_on_claude),
            self.assertRaises(KeelError),
        ):
            self.convert()
        self.assertNotIn("team-kb", self.agents.read_text())
        self.convert()
        for path in (self.agents, self.claude):
            self.assertNotIn("team-kb", path.read_text())
        self.assertEqual(strip_block(self.claude.read_text(), "CLAUDE.md"), "Be brief.\n")
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), "- Use tabs.\n")

    def test_two_conversions_on_one_day_keep_the_first_backup(self) -> None:
        original = legacy_agents() + "- Use tabs.\n"
        self.legacy(agents=original)
        self.convert()
        (first,) = self.backups("AGENTS.md")
        first_text = first.read_text()
        (self.root / RECORD).unlink()
        self.agents.write_text(original)
        self.convert()
        self.assertEqual(strip_block(self.agents.read_text(), "AGENTS.md"), "- Use tabs.\n")
        stamp = f"AGENTS.md.keel-backup-{today():%Y%m%d}"
        self.assertEqual([b.name for b in self.backups("AGENTS.md")], [stamp, stamp + "-2"])
        self.assertEqual(first.read_text(), first_text)

    def test_after_conversion_upgrade_and_workspace_change_nothing(self) -> None:
        self.legacy(
            agents=legacy_agents() + "- Use tabs.\n", claude=legacy_claude() + "Be brief.\n"
        )
        self.assertEqual(self.run_keel("workspace")[0], 0)
        after = (self.agents.read_text(), self.claude.read_text())
        for _ in range(2):
            self.assertEqual(self.run_keel("upgrade")[0], 0)
            self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual((self.agents.read_text(), self.claude.read_text()), after)
        self.assertEqual(strip_block(after[0], "AGENTS.md"), "- Use tabs.\n")
        self.assertEqual(strip_block(after[1], "CLAUDE.md"), "Be brief.\n")
        self.assertEqual(len(self.backups("AGENTS.md")), 1)

    def test_a_legacy_workspace_counts_as_set_up_and_refuses_a_second_kb(self) -> None:
        self.legacy()
        self.assertTrue(workspace.is_set_up(Kb.load(self.kb_home)))
        other = self.root / "other-kb"
        keel("init", str(other), "--mode", "local")
        code, out = keel("-C", str(other), "workspace")
        self.assertEqual(code, 1, out)
        self.assertIn("team-kb", out)
        self.assertEqual(json.loads(json.dumps(self.agents.read_text())), legacy_agents())


if __name__ == "__main__":
    unittest.main()
