"""Checks that keel workspace keeps the user's text in AGENTS.md and owns only one block."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from keel import cli, workspace
from keel.errors import KeelError
from keel.kb import Kb, today
from keel.own.block import BEGIN, END, block_body, put_block, strip_block
from keel.own.record import RECORD, Record, load_record, save_record
from keel.own.safeio import write_text


def keel(*argv: str) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


class AgentsMdTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "payments-team"
        self.kb_home = self.root / "team-kb"
        keel("init", str(self.kb_home), "--mode", "local")
        self.md = self.root / "AGENTS.md"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_keel(self, *argv: str) -> tuple[int, str]:
        return keel("-C", str(self.kb_home), *argv)

    def backups(self) -> list[Path]:
        return sorted(self.root.glob("AGENTS.md.keel-backup-*"))

    def stamp(self) -> str:
        return f"AGENTS.md.keel-backup-{today():%Y%m%d}"

    def test_adds_one_block_after_the_users_text_and_backs_it_up(self) -> None:
        original = "# My rules\n\n- Use tabs.\n"
        self.md.write_text(original)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        text = self.md.read_text()
        self.assertTrue(text.startswith(original + "\n" + BEGIN + "\n"), text)
        self.assertTrue(text.endswith(END + "\n"))
        self.assertIn("team-kb", text)
        self.assertEqual((self.root / self.stamp()).read_bytes(), original.encode())
        record = json.loads((self.root / ".keel" / "workspace.json").read_text())
        self.assertEqual(record["kb"], "team-kb")
        self.assertIn("AGENTS.md", record["touched"])

    def test_creates_the_file_with_only_the_block(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        text = self.md.read_text()
        self.assertTrue(text.startswith(BEGIN))
        self.assertEqual(strip_block(text, "AGENTS.md"), "")
        self.assertEqual(self.backups(), [])

    def test_strip_block_gives_back_the_original(self) -> None:
        for original in ("rule\n", "rule without eol", "a\n\nb\n"):
            self.md.unlink(missing_ok=True)
            shutil.rmtree(self.root / ".keel", ignore_errors=True)
            self.md.write_text(original)
            self.assertEqual(self.run_keel("workspace")[0], 0)
            self.assertEqual(strip_block(self.md.read_text(), "AGENTS.md"), original)

    def test_later_runs_change_nothing_and_keep_rules_around_the_block(self) -> None:
        self.md.write_text("first\n")
        self.run_keel("workspace")
        text = self.md.read_text()
        self.md.write_text("before\n" + text + "after\n")
        wanted = self.md.read_text()
        for _ in range(2):
            for cmd in ("workspace", "upgrade"):
                code, out = self.run_keel(cmd)
                self.assertEqual(code, 0, out)
            self.assertEqual(self.md.read_text(), wanted)
        for cmd in ("workspace", "upgrade"):
            self.assertEqual(self.run_keel(cmd, "--check")[0], 0)
        self.assertEqual(len(self.backups()), 1)

    def test_user_text_that_looks_like_keels_is_still_the_users(self) -> None:
        original = "Managed by keel? No. Mine: hook pre-tool stays.\n"
        self.md.write_text(original)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        self.assertEqual(strip_block(self.md.read_text(), "AGENTS.md"), original)

    def test_deleted_block_comes_back_without_a_second_backup(self) -> None:
        self.md.write_text("mine\n")
        self.run_keel("workspace")
        self.md.write_text("mine\n")
        code, out = self.run_keel("upgrade", "--check")
        self.assertEqual(code, 1)
        self.assertIn("AGENTS.md", out)
        self.assertEqual(self.run_keel("upgrade")[0], 0)
        self.assertIn(BEGIN, self.md.read_text())
        self.assertEqual(len(self.backups()), 1)
        self.assertTrue(workspace.is_set_up(Kb.load(self.kb_home)))
        other = self.root / "client-kb"
        keel("init", str(other), "--mode", "local")
        code, out = keel("-C", str(other), "workspace")
        self.assertEqual(code, 1)
        self.assertIn("team-kb", out)

    def test_edit_inside_the_block_is_restored_and_outside_stays(self) -> None:
        self.md.write_text("mine\n")
        self.run_keel("workspace")
        self.md.write_text(self.md.read_text().replace("# Workspace", "# Workspace EDITED") + "z\n")
        code, out = self.run_keel("workspace", "--check", "--diff")
        self.assertEqual(code, 1)
        self.assertIn("EDITED", out)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        text = self.md.read_text()
        self.assertNotIn("EDITED", text)
        self.assertEqual(strip_block(text, "AGENTS.md"), "mine\n\nz\n")

    def test_backup_never_overwrites_an_earlier_one(self) -> None:
        taken = self.root / self.stamp()
        taken.write_text("older backup")
        self.md.write_text("mine\n")
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(taken.read_text(), "older backup")
        self.assertEqual((self.root / (self.stamp() + "-2")).read_text(), "mine\n")

    def test_failed_replace_leaves_the_file_and_no_temp_file(self) -> None:
        self.md.write_text("mine\n")
        real = os.replace

        def fake(src: str, dst: str, *args: object, **kwargs: object) -> None:
            if Path(dst).name == "AGENTS.md":
                msg = "disk says no"
                raise OSError(msg)
            real(src, dst, *args, **kwargs)  # type: ignore[arg-type]

        with unittest.mock.patch("os.replace", side_effect=fake):
            code, _ = self.run_keel("workspace")
        self.assertEqual(code, 1)
        self.assertEqual(self.md.read_text(), "mine\n")
        stray = [p.name for p in self.root.iterdir() if p.name.startswith(".") and p.is_file()]
        self.assertEqual(stray, [])

    def test_file_modes(self) -> None:
        self.md.write_text("mine\n")
        self.md.chmod(0o600)
        self.run_keel("workspace")
        self.assertEqual(self.md.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.root / self.stamp()).stat().st_mode & 0o777, 0o600)
        self.md.chmod(0o644)
        self.md.write_text(self.md.read_text().replace("# Workspace", "# W2"))
        self.run_keel("workspace")
        self.assertEqual(self.md.stat().st_mode & 0o777, 0o644)
        self.md.unlink()
        old = os.umask(0o022)
        try:
            self.run_keel("workspace")
        finally:
            os.umask(old)
        self.assertEqual(self.md.stat().st_mode & 0o777, 0o644)

    def test_a_link_stays_a_link(self) -> None:
        target = Path(self.tmp.name) / "shared-rules.md"
        target.write_text("shared\n")
        self.md.symlink_to(target)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertTrue(self.md.is_symlink())
        self.assertEqual(target.read_text().count(BEGIN), 1)
        self.assertEqual(strip_block(target.read_text(), "AGENTS.md"), "shared\n")

    def notes(self) -> list[str]:
        return workspace.plan(Kb.load(self.kb_home))[0].notes

    def test_a_link_out_of_the_workspace_gets_a_note_naming_the_file_and_its_target(self) -> None:
        target = Path(self.tmp.name) / "shared-rules.md"
        target.write_text("shared\n")
        self.md.symlink_to(target)
        (note,) = [n for n in self.notes() if "outside this workspace" in n]
        self.assertIn("AGENTS.md", note)
        self.assertIn(str(target.resolve()), note)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertEqual(target.read_text().count(BEGIN), 1)

    def test_a_link_inside_the_workspace_gets_no_such_note(self) -> None:
        (self.root / "rules.md").write_text("shared\n")
        self.md.symlink_to("rules.md")
        self.assertEqual([n for n in self.notes() if "outside this workspace" in n], [])

    def test_a_renamed_or_deleted_kb_folder_gives_the_workspace_to_the_next_kb(self) -> None:
        self.run_keel("workspace")
        path = self.root / ".keel" / "workspace.json"
        record = json.loads(path.read_text())
        mine = {"at": ["permissions", "deny"], "value": "Edit(/old-kb-only/**)"}
        record["added"] = {".claude/settings.json": [mine]}
        path.write_text(json.dumps(record))
        settings = self.root / ".claude" / "settings.json"
        data = json.loads(settings.read_text())
        data["permissions"]["deny"].append(mine["value"])
        settings.write_text(json.dumps(data))
        renamed = self.root / "new-kb"
        shutil.move(self.kb_home, renamed)
        self.assertEqual(keel("-C", str(renamed), "workspace")[0], 0)
        after = json.loads(path.read_text())
        self.assertEqual(after["kb"], "new-kb")
        self.assertNotIn(mine, after["added"][".claude/settings.json"])
        self.assertNotIn(mine["value"], json.loads(settings.read_text())["permissions"]["deny"])
        shutil.rmtree(renamed)
        third = self.root / "third-kb"
        keel("init", str(third), "--mode", "local")
        self.assertEqual(keel("-C", str(third), "workspace")[0], 0)
        self.assertEqual(json.loads(path.read_text())["kb"], "third-kb")

    def test_a_file_the_user_puts_over_keels_gets_one_backup_and_no_second(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        mine = {"AGENTS.md": "# My agents\n", "CLAUDE.md": "# My claude\n"}
        for rel, text in mine.items():
            (self.root / rel).write_text(text)
        self.assertEqual(self.run_keel("workspace")[0], 0)
        for rel, text in mine.items():
            found = sorted(self.root.glob(f"{rel}.keel-backup-*"))
            self.assertEqual([p.read_bytes() for p in found], [text.encode()])
            (self.root / rel).write_text(strip_block((self.root / rel).read_text(), rel))
        self.assertEqual(self.run_keel("workspace")[0], 0)
        for rel in mine:
            self.assertEqual(len(sorted(self.root.glob(f"{rel}.keel-backup-*"))), 1)

    def test_a_user_line_added_to_keels_own_file_is_kept_without_a_backup(self) -> None:
        self.assertEqual(self.run_keel("workspace")[0], 0)
        for rel in ("AGENTS.md", "CLAUDE.md"):
            path = self.root / rel
            path.write_text(
                path.read_text().replace("# Workspace", "# Workspace EDITED") + "mine\n"
            )
        self.assertEqual(self.run_keel("workspace")[0], 0)
        for rel in ("AGENTS.md", "CLAUDE.md"):
            text = (self.root / rel).read_text()
            self.assertNotIn("EDITED", text)
            self.assertTrue(strip_block(text, rel).endswith("mine\n"))
            self.assertEqual(sorted(self.root.glob(f"{rel}.keel-backup-*")), [])

    def test_a_record_from_before_the_fix_still_loads_and_runs(self) -> None:
        save_record(self.root, Record(kb="team-kb", touched=["AGENTS.md", "CLAUDE.md"]))
        self.assertEqual(load_record(self.root).touched, ["AGENTS.md", "CLAUDE.md"])  # type: ignore[union-attr]
        self.assertEqual(self.run_keel("workspace")[0], 0)

    def test_the_record_names_a_file_only_after_its_backup_exists(self) -> None:
        self.md.write_text("mine\n")
        seen: list[bool] = []

        def spy(root: Path, record: object) -> None:
            if "AGENTS.md" in record.touched:  # type: ignore[attr-defined]
                seen.append(bool(self.backups()))
            save_record(root, record)  # type: ignore[arg-type]

        with unittest.mock.patch("keel.workspace.save_record", side_effect=spy):
            self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertTrue(seen)
        self.assertTrue(all(seen))
        self.assertIn("AGENTS.md", load_record(self.root).touched)  # type: ignore[union-attr]

    def test_a_1_4_0_file_keeps_the_users_added_line_and_is_backed_up(self) -> None:
        original = (
            "<!-- Managed by keel. `keel workspace` writes this file from team-kb/keel.yaml. -->\n"
            "# Workspace\nold keel text\n- my own rule\n"
        )
        self.md.write_text(original)
        code, out = self.run_keel("workspace")
        self.assertEqual(code, 0, out)
        text = self.md.read_text()
        self.assertEqual((self.root / self.stamp()).read_bytes(), original.encode())
        user = strip_block(text, "AGENTS.md")
        self.assertIn("old keel text\n- my own rule\n", user)
        self.assertNotIn("Managed by keel", user)
        self.assertNotIn("# Workspace", user)
        self.assertEqual(text.count(BEGIN), 1)

    def test_block_body_gives_the_text_between_the_markers(self) -> None:
        self.assertIsNone(block_body("mine\n", "AGENTS.md"))
        self.run_keel("workspace")
        body = block_body(self.md.read_text(), "AGENTS.md")
        self.assertTrue(body and body.startswith("# Workspace") and "team-kb" in body)
        self.assertEqual(block_body(f"{BEGIN}\r\na\r\nb\r\n{END}\r\n", "x"), "a\nb")

    def test_a_record_that_is_broken_or_from_a_newer_keel_is_refused_by_name(self) -> None:
        path = self.root / RECORD
        path.parent.mkdir()
        for text in ("{not json", '{"kb": "team-kb"}', '{"kb": "team-kb", "version": 2}'):
            path.write_text(text)
            with self.assertRaises(KeelError) as caught:
                load_record(self.root)
            self.assertIn("workspace.json", str(caught.exception))
            self.assertEqual(self.run_keel("workspace")[0], 1)

    def test_a_block_added_to_user_text_leaves_one_note(self) -> None:
        self.md.write_text("mine\n")
        run = workspace.workspace(Kb.load(self.kb_home), check=False)
        self.assertEqual(len(run.notes), 1)
        self.assertIn("AGENTS.md", run.notes[0])
        self.assertEqual(workspace.workspace(Kb.load(self.kb_home), check=False).notes, [])

    def test_strip_block_keeps_the_eol_before_a_block_that_has_user_text_after_it(self) -> None:
        text = put_block("A\n", "body", "x")
        self.assertEqual(strip_block(text + "B\n", "x"), "A\n\nB\n")
        self.assertEqual(strip_block(text, "x"), "A\n")

    @unittest.skipIf(os.name == "nt" or os.geteuid() == 0, "needs a folder that refuses writes")
    def test_a_read_only_folder_is_a_keel_error_and_the_file_is_unchanged(self) -> None:
        folder = Path(self.tmp.name) / "locked"
        folder.mkdir()
        (folder / "a.md").write_text("mine\n")
        folder.chmod(0o500)
        try:
            with self.assertRaises(KeelError) as caught:
                write_text(folder / "a.md", "new\n")
            with self.assertRaises(KeelError):
                write_text(folder / "sub" / "b.md", "new\n")
        finally:
            folder.chmod(0o700)
        self.assertIn("unchanged", str(caught.exception))
        self.assertEqual((folder / "a.md").read_text(), "mine\n")

    def test_the_record_keeps_legacy_and_added_around_a_crash(self) -> None:
        self.run_keel("workspace")
        path = self.root / RECORD
        record = json.loads(path.read_text())
        record["legacy"] = True
        mine = {"at": ["permissions", "deny"], "value": "Edit(/old-kb-only/**)"}
        record["added"] = {".claude/settings.json": [mine]}
        path.write_text(json.dumps(record))
        settings = self.root / ".claude" / "settings.json"
        data = json.loads(settings.read_text())
        data["permissions"]["deny"].append(mine["value"])
        settings.write_text(json.dumps(data))
        self.md.write_text("mine\n")
        with unittest.mock.patch("keel.workspace.apply_changes", side_effect=KeelError("boom")):
            self.assertEqual(self.run_keel("workspace")[0], 1)
        crashed = json.loads(path.read_text())
        self.assertTrue(crashed["legacy"])
        self.assertEqual(crashed["added"], record["added"])
        self.assertEqual(self.run_keel("workspace")[0], 0)
        self.assertFalse(json.loads(path.read_text())["legacy"])


if __name__ == "__main__":
    unittest.main()
