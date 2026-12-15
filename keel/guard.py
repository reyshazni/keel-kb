"""Write guard for agent hooks: refuse edits to raw/, caches, generated files, and keel's files."""

import contextlib
import fnmatch
import functools
import re
import shlex
from pathlib import Path

from keel.kb import CONFIG, Kb
from keel.project import managed_files

PROTECTED_DIRS = ("raw", "data", ".index")
GENERATED = ("kb/index.md", "kb/docs/*/INDEX*.md", "registry.yaml")
# Agent settings can switch hooks off or add MCP servers, so only a person edits them.
AGENT_CONFIG = (".claude/*.json", ".codex/*", ".agents/*.json", ".mcp.json")
WORKSPACE_CONFIG = (*AGENT_CONFIG, ".agents/*", ".claude/skills/kb-*", "AGENTS.md", "CLAUDE.md")
# One example path per protected kind, to tell whether a folder holds something protected.
HOME_SAMPLES = (CONFIG, ".mcp.json", ".claude/settings.local.json", ".codex/config.toml")
ROOT_SAMPLES = (*PROTECTED_DIRS, "kb/index.md", "registry.yaml")
WORKSPACE_SAMPLES = ("AGENTS.md", "CLAUDE.md", ".claude/settings.json", ".codex/hooks.json")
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
    "rm rmdir mv tee touch mkdir truncate chmod chown unzip patch unlink shred".split()
)
# These write only their destination: the last argument, or the folder after -t.
COPIERS = frozenset({"cp", "rsync", "ln", "install"})
# Prefixes that run the next word as the command, and shell keywords before a command.
WRAPPERS = frozenset(
    "sudo env command nice nohup time timeout xargs exec { ! if then else do".split()
)
WRAPPER_FLAGS = frozenset({"-n", "-u", "-g", "-s", "-k", "-I"})
# Options that name the file a download or copy writes.
OUTPUT_OPTIONS = {"curl": ("-o", "--output"), "wget": ("-O", "--output-document"), "dd": ("of=",)}
GIT_WRITES = frozenset("rm mv clean restore checkout reset stash".split())
SHELLS = frozenset({"sh", "bash", "zsh"})
INTERPRETERS = frozenset({"python", "python3", "perl", "ruby", "node", *SHELLS})
_PUNCTUATION = "();<>|&\n"
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_WRITE_HINT = re.compile(
    r"""['"][wa]b?\+?['"]|['"]\+?>|open\([^)]*,\s*(?:mode\s*=\s*)?['"][^'"]*[wax+]"""
    r"|write|unlink|remove|rmtree|rename|replace|mkdir|touch|copy|move|truncate|chmod|symlink"
)
# Codex apply_patch headers, and unified diff headers.
_PATCH_PATH = re.compile(
    r"^(?:\*\*\* (?:Add|Update|Delete) File: +|\*\*\* Move to: +|(?:---|\+\+\+) (?:[ab]/)?)"
    r"(.+?)\s*$",
    re.MULTILINE,
)


@functools.cache
def _managed(mode: str, agents: tuple[str, ...]) -> frozenset[str]:
    return frozenset(rel.lower() for rel in managed_files(mode, agents))


def _rel(path: Path, base: Path) -> str | None:
    """Return path below base in lower case, else None. Case-insensitive disks ignore case."""
    full, top = path.as_posix().lower(), base.as_posix().lower().rstrip("/")
    if full == top:
        return ""
    return full[len(top) + 1 :] if full.startswith(top + "/") else None


def _matches(rel: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatchcase(rel, p.lower()) for p in patterns)


def protected_reason(kb: Kb, path: Path) -> str | None:
    """Say why an agent must not write this path, or a folder that holds one, or None if it may."""
    path = path.resolve()
    if reason := _path_reason(kb, path):
        return reason
    samples = [
        kb.home / rel for rel in (*_managed(kb.config.mode, kb.config.agents), *HOME_SAMPLES)
    ]
    samples += [kb.root / rel for rel in ROOT_SAMPLES]
    samples += [kb.home.parent / rel for rel in WORKSPACE_SAMPLES]
    for sample in samples:
        if _rel(sample, path) and (reason := _path_reason(kb, sample)):
            return reason
    return None


def _path_reason(kb: Kb, path: Path) -> str | None:
    rel_home = _rel(path, kb.home)
    if rel_home is None:
        # The workspace's own agent files sit next to the KB; code there is the agent's to change.
        rel_root = _rel(path, kb.home.parent)
        if rel_root and _matches(rel_root, WORKSPACE_CONFIG):
            return f"{rel_root} is the workspace's agent configuration. Run keel workspace"
        return None
    managed = _managed(kb.config.mode, kb.config.agents)
    if rel_home in managed:
        return f"{rel_home} is managed by keel. Put your changes in AGENTS.local.md"
    if rel_home == CONFIG:
        return f"{CONFIG} is your KB's configuration. Edit it yourself"
    if _matches(rel_home, AGENT_CONFIG):
        return f"{rel_home} is agent configuration. Ask the user to edit it"
    rel = _rel(path, kb.root)
    return None if rel is None else _kb_reason(rel)


def _kb_reason(rel: str) -> str | None:
    top = rel.split("/", 1)[0]
    if top == "raw":
        return f"{rel} is in raw/. Originals enter only through keel ingest, capture, or import"
    if top in PROTECTED_DIRS:
        return f"{rel} is a cache. keel index rebuilds it"
    if _matches(rel, GENERATED):
        return f"{rel} is generated. Run keel index"
    return None


def _tokens(command: str) -> list[str]:
    """Split a command like the shell: quotes honored, operators as their own tokens."""
    lex = shlex.shlex(command, posix=True, punctuation_chars=_PUNCTUATION)
    lex.whitespace_split = True
    lex.whitespace = " \t\r"
    lex.commenters = ""
    tokens: list[str] = []
    # An unclosed quote: the shell refuses to run the rest anyway.
    with contextlib.suppress(ValueError):
        tokens.extend(lex)
    return tokens


def _segments(command: str) -> list[tuple[list[str], list[str]]]:
    """Return each simple command as its words and its redirect targets."""
    segments: list[tuple[list[str], list[str]]] = []
    words: list[str] = []
    targets: list[str] = []
    tokens = iter(_tokens(command))
    for token in tokens:
        if token and not token.strip(_PUNCTUATION):
            if ">" in token:
                if words and words[-1].isdigit():
                    words.pop()
                targets.append(next(tokens, ""))
            elif "<" in token:
                next(tokens, "")
            else:
                segments.append((words, targets))
                words, targets = [], []
        else:
            words.append(token)
    segments.append((words, targets))
    return segments


def _unwrap(words: list[str]) -> list[str]:
    """Drop variable assignments and wrappers such as sudo, env, and timeout before a command."""
    while words:
        name = Path(words[0]).name
        if _ASSIGNMENT.match(words[0]):
            words = words[1:]
            continue
        if name not in WRAPPERS:
            break
        words = words[1:]
        while words and words[0].startswith("-"):
            words = words[2:] if words[0] in WRAPPER_FLAGS else words[1:]
        if name == "timeout":
            words = words[1:]
    return words


def _option(words: list[str], *names: str) -> list[str]:
    """Return the values of options like -o PATH, -oPATH, or --output=PATH."""
    values = []
    for i, word in enumerate(words):
        for name in names:
            if word == name and i + 1 < len(words):
                values.append(words[i + 1])
            elif name.startswith("--") and word.startswith(name + "="):
                values.append(word.split("=", 1)[1])
            elif not name.startswith("--") and word.startswith(name) and len(word) > len(name):
                values.append(word[len(name) :])
    return values


def _write_targets(words: list[str]) -> list[str]:
    """Return the paths a known writing command changes."""
    program, args = Path(words[0]).name, words[1:]
    plain = [w for w in args if not w.startswith("-")]
    if program in WRITERS or (program == "sed" and any(w.startswith("-i") for w in args)):
        return plain
    if program in COPIERS:
        folder = [] if program == "rsync" else _option(args, "-t", "--target-directory")
        return folder or plain[-1:]
    if program in OUTPUT_OPTIONS:
        return _option(args, *OUTPUT_OPTIONS[program])
    return _other_targets(program, args)


def _other_targets(program: str, args: list[str]) -> list[str]:
    """Return what find deletes, tar extracts into, or git changes."""
    if program == "find" and ("-delete" in args or {"-exec", "-execdir"} & set(args)):
        end = next((i for i, w in enumerate(args) if w.startswith(("-", "(", "!"))), len(args))
        return args[:end] or ["."]
    short = [
        w.lstrip("-") for i, w in enumerate(args) if (i == 0 or w[:1] == "-") and w[:2] != "--"
    ]
    if program == "tar" and (any("x" in f for f in short) or "--extract" in args):
        return _option(args, "-C", "--directory") or ["."]
    if program == "git":
        while args and args[0] in {"-C", "-c"}:
            args = args[2:]
        if args and args[0] in GIT_WRITES:
            return [w for w in args[1:] if not w.startswith("-")]
    return []


def _bash_reason(kb: Kb, command: str, cwd: Path) -> str | None:
    """Best-effort check of a shell command; lint's raw hash check is the backstop."""
    for segment, targets in _segments(command):
        words = _unwrap(segment)
        program = Path(words[0]).name if words else "keel"
        if program == "cd" and len(words) > 1:
            cwd = (cwd / words[1]).resolve()
        elif reason := _segment_reason(kb, program, words, targets, cwd):
            return reason
    return None


def _segment_reason(
    kb: Kb, program: str, words: list[str], targets: list[str], cwd: Path
) -> str | None:
    if program == "keel":
        return None
    shell_c = program in SHELLS and "-c" in words[:-1]
    if shell_c and (reason := _bash_reason(kb, words[words.index("-c") + 1], cwd)):
        return reason
    if program in INTERPRETERS and not shell_c and cwd.resolve().is_relative_to(kb.home):
        text = " ".join(words).lower()
        mentioned = [d for d in PROTECTED_DIRS if f"{d}/" in text]
        if mentioned and _WRITE_HINT.search(text):
            return f"a {program} command that writes to {mentioned[0]}/ may change originals"
    for target in targets + _write_targets(words):
        if target and (reason := protected_reason(kb, cwd / target)):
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
