"""Write guard for agent hooks: refuse edits to raw/, caches, generated files, and keel's files."""

import fnmatch
import re
import shlex
from pathlib import Path

from keel.kb import Kb
from keel.project import managed_files

PROTECTED_DIRS = ("raw", "data", ".index")
GENERATED = ("kb/index.md", "kb/docs/*/INDEX*.md", "registry.yaml")
# Agent settings can switch hooks off or add MCP servers, so only a person edits them.
AGENT_CONFIG = (".claude/*.json", ".codex/*", ".agents/*.json", ".mcp.json")
WORKSPACE_CONFIG = (*AGENT_CONFIG, ".agents/*", ".claude/skills/kb-*", "AGENTS.md", "CLAUDE.md")
# Tool name to the input field with the path: Claude Code, then Antigravity.
FILE_TOOLS = {
    "Edit": "file_path",
    "Write": "file_path",
    "MultiEdit": "file_path",
    "NotebookEdit": "notebook_path",
    "write_file": "Path",
    "edit_file": "Path",
}
# Shell tool name to the input field with the command: Claude Code and Codex, then Antigravity.
SHELL_TOOLS = {"Bash": "command", "run_command": "CommandLine"}
WRITERS = frozenset(
    "cp mv rm rmdir tee touch mkdir ln truncate dd install chmod chown rsync unzip tar "
    "patch".split()
)
INTERPRETERS = frozenset({"python", "python3", "perl", "ruby", "node", "sh", "bash", "zsh"})
_SEGMENT = re.compile(r"&&|\|\||[;|\n]")
_REDIRECT = re.compile(r"(?<![0-9&<])>>?\s*([^\s&|;<>]+)")
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# Codex apply_patch headers, and unified diff headers.
_PATCH_PATH = re.compile(
    r"^(?:\*\*\* (?:Add|Update|Delete) File: |\*\*\* Move to: |(?:---|\+\+\+) [ab]/)(.+?)\s*$",
    re.MULTILINE,
)


def _managed(kb: Kb) -> set[str]:
    return set(managed_files(kb.config.mode, kb.config.agents))


def protected_reason(kb: Kb, path: Path) -> str | None:
    """Say why an agent must not write this path, or None if it may."""
    path = path.resolve()
    root = kb.home.parent
    if not path.is_relative_to(kb.home):
        # The workspace's own agent files sit next to the KB; code there is the agent's to change.
        rel_root = path.relative_to(root).as_posix() if path.is_relative_to(root) else None
        if rel_root and any(fnmatch.fnmatch(rel_root, p) for p in WORKSPACE_CONFIG):
            return f"{rel_root} is the workspace's agent configuration. Run keel workspace"
        return None
    rel_home = path.relative_to(kb.home).as_posix()
    if rel_home in _managed(kb):
        return f"{rel_home} is managed by keel. Put your changes in AGENTS.local.md"
    if any(fnmatch.fnmatch(rel_home, pattern) for pattern in AGENT_CONFIG):
        return f"{rel_home} is agent configuration. Ask the user to edit it"
    return _kb_reason(kb, path) if path.is_relative_to(kb.root) else None


def _kb_reason(kb: Kb, path: Path) -> str | None:
    rel = path.relative_to(kb.root).as_posix()
    top = rel.split("/", 1)[0]
    if top == "raw":
        return f"{rel} is in raw/. Originals enter only through keel ingest, capture, or import"
    if top in PROTECTED_DIRS:
        return f"{rel} is a cache. keel index rebuilds it"
    if any(fnmatch.fnmatch(rel, pattern) for pattern in GENERATED):
        return f"{rel} is generated. Run keel index"
    return None


def _words(segment: str) -> list[str]:
    try:
        words = shlex.split(segment)
    except ValueError:
        words = segment.split()
    while words and _ASSIGNMENT.match(words[0]):
        words.pop(0)
    return words


def _bash_reason(kb: Kb, command: str, cwd: Path) -> str | None:
    """Best-effort check of a shell command; lint's raw hash check is the backstop."""
    for segment in _SEGMENT.split(command):
        words = _words(segment)
        if not words or Path(words[0]).name == "keel":
            continue
        program = Path(words[0]).name
        if program == "cd" and len(words) > 1:
            cwd = (cwd / words[1]).resolve()
            continue
        targets = _REDIRECT.findall(segment)
        if program in WRITERS or (program == "sed" and any(w.startswith("-i") for w in words)):
            targets += [w for w in words[1:] if not w.startswith("-")]
        if program in INTERPRETERS and cwd.resolve().is_relative_to(kb.home):
            mentioned = [d for d in PROTECTED_DIRS if f"{d}/" in segment]
            if mentioned:
                return f"a {program} command that touches {mentioned[0]}/ may change originals"
        for target in targets:
            if reason := protected_reason(kb, cwd / target):
                return reason
    return None


def _patch_reason(kb: Kb, patch: str, cwd: Path) -> str | None:
    """Check every file a Codex apply_patch adds, updates, deletes, or moves to."""
    for target in _PATCH_PATH.findall(patch):
        reason = protected_reason(kb, cwd / target)
        if reason:
            return reason
    return None


def check_tool_call(kb: Kb, tool: str, tool_input: dict[str, object], cwd: Path) -> str | None:
    """Return why this tool call must be blocked, or None to let it run."""
    if field := FILE_TOOLS.get(tool):
        return protected_reason(kb, cwd / str(tool_input.get(field, "")))
    if field := SHELL_TOOLS.get(tool):
        return _bash_reason(kb, str(tool_input.get(field, "")), cwd)
    if tool == "apply_patch":
        return _patch_reason(kb, str(tool_input.get("command", "")), cwd)
    return None
