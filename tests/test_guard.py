"""Checks that fail if the write guard lets an agent change originals, caches, or keel's files."""

import contextlib
import io
import json
import tempfile
import unittest
import unittest.mock
from collections.abc import Mapping
from pathlib import Path

from keel import cli
from keel.guard import check_tool_call
from keel.kb import Kb


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "kb"
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["init", str(self.home), "--mode", "git"])
        self.kb = Kb.load(self.home)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def blocked(self, tool: str, **tool_input: str) -> bool:
        return check_tool_call(self.kb, tool, dict(tool_input), self.home) is not None

    def test_file_tools(self) -> None:
        for path in (
            "raw/x.md",
            "data/kb.duckdb",
            "kb/index.md",
            "kb/docs/sales/INDEX.md",
            "AGENTS.md",
            ".claude/settings.json",
            ".claude/skills/kb-add/SKILL.md",
            ".agents/skills/kb-add/SKILL.md",
            ".codex/hooks.json",
            ".agents/hooks.json",
            ".claude/settings.local.json",
            ".codex/config.toml",
            ".agents/mcp_config.json",
            ".mcp.json",
        ):
            self.assertTrue(self.blocked("Write", file_path=path), path)
        for path in ("kb/docs/sales/refund.md", "AGENTS.local.md", "kb/docs/sales/notes.json"):
            self.assertFalse(self.blocked("Edit", file_path=path), path)

    def test_bash(self) -> None:
        for command in (
            "cp ~/x.pdf raw/x.pdf",
            "echo hi > raw/a.md",
            "sed -i s/a/b/ raw/a.md",
            "rm -rf data",
            "python3 -c \"open('raw/a','w')\"",
            "cd kb && echo x >> index.md",
        ):
            self.assertTrue(self.blocked("Bash", command=command), command)
        for command in (
            "keel ingest ~/x.pdf --domain sales",
            "cat raw/a.md",
            "rg refund raw/",
            "echo hi > /tmp/x",
            "git diff 2>&1 | head",
        ):
            self.assertFalse(self.blocked("Bash", command=command), command)

    def test_keel_yaml_and_case_variants(self) -> None:
        for path in ("keel.yaml", "KEEL.yaml", "RAW/x", "Raw/x", ".CLAUDE/settings.json"):
            self.assertTrue(self.blocked("Write", file_path=path), path)
        for command in ("echo 'format: 9' >> keel.yaml", "cp f RAW/x", "echo > .Claude/x.json"):
            self.assertTrue(self.blocked("Bash", command=command), command)
        reason = check_tool_call(self.kb, "Write", {"file_path": "keel.yaml"}, self.home)
        self.assertEqual(reason, "keel.yaml is your KB's configuration. Edit it yourself")

    def test_folders_that_hold_protected_files(self) -> None:
        for command in (
            "rm -rf .claude",
            "mv .claude x",
            "cp f .claude/",
            "rsync /tmp/s/ .claude/",
            "rm -rf .codex",
            "rm -rf .",
            "mv raw/x /tmp/y",
        ):
            self.assertTrue(self.blocked("Bash", command=command), command)

    def test_shell_redirects_and_quotes(self) -> None:
        for command in (
            "echo x >| raw/x",
            "echo x &> raw/x",
            "echo x 2> raw/x",
            "echo x 1>raw/x",
            'echo x > "raw/x"',
            "echo x > 'raw/a b'",
            'echo x > "r"aw/x',
            "dd if=/dev/zero of=raw/x",
        ):
            self.assertTrue(self.blocked("Bash", command=command), command)
        for command in ('echo "a > raw/x"', 'git commit -m "fix > raw/x"', "cp a b 2>/dev/null"):
            self.assertFalse(self.blocked("Bash", command=command), command)

    def test_heredoc_text_is_text_unless_it_runs(self) -> None:
        text = "cat <<'EOF' | pbcopy\nthe guard keeps > raw/x and rm AGENTS.md\nEOF\necho done"
        self.assertFalse(self.blocked("Bash", command=text))
        for command in (
            "bash <<'EOF'\nrm raw/x\nEOF",
            "cat <<EOF | sh\nrm raw/x\nEOF",
            "cat <<'EOF' | pbcopy\nnote\nEOF\nrm raw/x",
            "cat > raw/x <<'EOF'\nnew text\nEOF",
        ):
            self.assertTrue(self.blocked("Bash", command=command), command)

    def test_wrappers_and_other_writers(self) -> None:
        for command in (
            "sudo rm raw/x",
            "env A=1 rm raw/x",
            "timeout 5 rm raw/x",
            "nice -n 5 rm raw/x",
            "xargs rm raw/x",
            "command rm raw/x",
            "{ rm raw/x; }",
            "unlink raw/x",
            "shred raw/x",
            "truncate -s 0 raw/x",
            "find raw -name x -delete",
            "find raw -exec rm {} ;",
            "curl -o raw/x https://example.com",
            "curl --output=raw/x https://example.com",
            "wget -O raw/x https://example.com",
            "git rm raw/x",
            "git checkout -- raw/x",
            "git restore raw/x",
            "tar xzf a.tgz -C raw",
            'bash -c "rm raw/x"',
        ):
            self.assertTrue(self.blocked("Bash", command=command), command)
        for command in ("git checkout main", "tar czf /tmp/a.tgz raw", "find raw -name x"):
            self.assertFalse(self.blocked("Bash", command=command), command)

    def test_reads_of_raw_are_allowed(self) -> None:
        for command in (
            "cp raw/x /tmp/y",
            "cp -r raw /tmp/b",
            "rsync -a raw/ /tmp/b/",
            "ln -s raw/x /tmp/l",
            "python3 -c \"print(open('raw/x').read())\"",
            "python3 -m json.tool .index/x",
        ):
            self.assertFalse(self.blocked("Bash", command=command), command)
        self.assertTrue(
            self.blocked("Bash", command="python3 -c \"import os; os.remove('raw/x')\"")
        )

    def test_added_code_repositories_stay_writable(self) -> None:
        for path in ("../repos/svc/data/seed.sql", "../repos/svc/AGENTS.md", "../repos/svc/raw/x"):
            self.assertFalse(self.blocked("Write", file_path=path), path)
        svc = "cd ../repos/svc && "
        self.assertFalse(self.blocked("Bash", command=svc + "rm -rf data"))
        self.assertFalse(
            self.blocked("Bash", command=svc + "python3 manage.py loaddata data/x.json")
        )
        self.assertTrue(self.blocked("Bash", command=svc + "rm -rf ../../kb/raw"))

    def test_codex_patches(self) -> None:
        def patch(path: str) -> str:
            return f"*** Begin Patch\n*** Update File: {path}\n@@\n-a\n+b\n*** End Patch\n"

        self.assertTrue(self.blocked("apply_patch", command=patch("raw/a.md")))
        self.assertTrue(self.blocked("apply_patch", command="--- a/AGENTS.md\n+++ b/AGENTS.md\n"))
        moved = "*** Update File: kb/docs/a.md\n*** Move to: raw/a.md\n"
        self.assertTrue(self.blocked("apply_patch", command=moved))
        self.assertFalse(self.blocked("apply_patch", command=patch("kb/docs/sales/refund.md")))
        self.assertTrue(self.blocked("apply_patch", command="*** Add File:   raw/a.md\n"))
        self.assertTrue(self.blocked("apply_patch", command="--- raw/a.md\n+++ raw/a.md\n"))

    def test_antigravity_tools(self) -> None:
        self.assertTrue(self.blocked("write_file", Path="raw/x.md", Content="x"))
        self.assertTrue(self.blocked("edit_file", Path=str(self.home / "AGENTS.md")))
        self.assertTrue(self.blocked("run_command", CommandLine="rm -rf .index"))
        self.assertFalse(self.blocked("edit_file", Path="kb/docs/sales/refund.md"))

    def test_every_hook_matches_its_write_tools(self) -> None:
        tools = {
            ".claude/settings.json": ("PreToolUse", ["Edit", "Write", "MultiEdit", "Bash"]),
            ".codex/hooks.json": ("PreToolUse", ["Bash", "apply_patch"]),
            ".agents/hooks.json": ("PreToolUse", ["write_file", "edit_file", "run_command"]),
        }
        for rel, (event, names) in tools.items():
            config = json.loads((self.home / rel).read_text())
            (entry,) = (config.get("hooks") or config["keel-guard"])[event]
            self.assertEqual(entry["hooks"][0]["command"], "keel hook pre-tool", rel)
            for name in names:
                self.assertRegex(name, f"^(?:{entry['matcher']})$", rel)

    def test_hook_exit_codes(self) -> None:
        def hook(event: Mapping[str, object]) -> int:
            stdin, err = io.StringIO(json.dumps(event)), io.StringIO()
            with contextlib.redirect_stderr(err), unittest.mock.patch("sys.stdin", stdin):
                return cli.main(["hook", "pre-tool"])

        blocked = {
            "cwd": str(self.home),
            "tool_name": "Write",
            "tool_input": {"file_path": "raw/x"},
        }
        allowed = {**blocked, "tool_input": {"file_path": "kb/docs/a.md"}}
        self.assertEqual(hook(blocked), 2)
        self.assertEqual(hook(allowed), 0)
        self.assertEqual(hook({**blocked, "cwd": self.tmp.name}), 0)

    def test_hook_folder_is_relative_to_the_agent_cwd(self) -> None:
        event = {
            "cwd": self.tmp.name,
            "tool_name": "Write",
            "tool_input": {"file_path": "kb/raw/x"},
        }
        stdin, err = io.StringIO(json.dumps(event)), io.StringIO()
        with contextlib.redirect_stderr(err), unittest.mock.patch("sys.stdin", stdin):
            self.assertEqual(cli.main(["-C", "kb", "hook", "pre-tool"]), 2)

    def hook(self, event: object, *argv: str) -> tuple[int, str]:
        stdin, err = io.StringIO(json.dumps(event)), io.StringIO()
        with contextlib.redirect_stderr(err), unittest.mock.patch("sys.stdin", stdin):
            return cli.main([*argv, "hook", "pre-tool"]), err.getvalue()

    def test_hook_blocks_when_keel_yaml_does_not_load(self) -> None:
        config = self.home / "keel.yaml"
        config.write_text(config.read_text().replace("keel/v1", "keel/v9"))
        event = {"cwd": str(self.home), "tool_name": "Write", "tool_input": {"file_path": "a"}}
        code, err = self.hook(event)
        self.assertEqual(code, 2)
        self.assertIn("keel.yaml does not load", err)

    def test_hook_finds_the_kb_from_a_code_repository(self) -> None:
        svc = Path(self.tmp.name) / "svc"
        svc.mkdir()
        event = {
            "cwd": str(svc),
            "tool_name": "Bash",
            "tool_input": {"command": "rm -rf ../kb/raw"},
        }
        self.assertEqual(self.hook(event, "-C", "kb")[0], 2)

    def test_hook_refuses_malformed_input(self) -> None:
        call = {"cwd": str(self.home), "tool_name": "Write"}
        events: tuple[object, ...] = (
            [],
            "x",
            None,
            {**call, "tool_input": "raw/x"},
            {**call, "cwd": 5, "tool_input": {}},
            {"cwd": str(self.home), "toolCall": {"name": "write_file", "args": "x"}},
            {**call, "tool_input": {"file_path": "raw/\0x"}},
        )
        for event in events:
            self.assertEqual(self.hook(event), (1, "keel hook: unexpected input\n"), event)

    def test_antigravity_hook_answers_in_json(self) -> None:
        def hook(path: str) -> tuple[int, str]:
            call = {"name": "write_file", "args": {"Path": path, "Content": "x"}}
            event = {"cwd": str(self.home), "toolCall": call}
            stdin, out = io.StringIO(json.dumps(event)), io.StringIO()
            with contextlib.redirect_stdout(out), unittest.mock.patch("sys.stdin", stdin):
                return cli.main(["hook", "pre-tool"]), out.getvalue()

        code, out = hook("raw/x.md")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["decision"], "deny")
        self.assertEqual(hook("kb/docs/a.md"), (0, ""))


if __name__ == "__main__":
    unittest.main()
