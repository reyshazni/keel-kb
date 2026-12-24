"""Write guard for agent hooks: refuse edits to raw/, caches, generated files, and keel's files."""

import contextlib
import fnmatch
import functools
import re
import shlex
from collections.abc import Callable
from pathlib import Path

from keel.agents import FILE_TOOLS, PATCH_TOOLS, SETTINGS, SHELL_TOOLS
from keel.errors import KeelError
from keel.kb import CONFIG, Config, Kb, find_home
from keel.own.record import RECORD
from keel.project import managed_files

BLOCKED = 2  # the exit code a hook uses to block a tool call
PROTECTED_DIRS = ("raw", "data", ".index")
GENERATED = ("kb/index.md", "kb/docs/*/INDEX*.md", "registry.yaml")
# Agent settings can switch hooks off or add MCP servers, so only a person edits them.
AGENT_CONFIG = (*SETTINGS, ".mcp.json")
WORKSPACE_CONFIG = (*AGENT_CONFIG, ".agents/*", ".claude/skills/kb-*", RECORD)
# One example path per protected kind, to tell whether a folder holds something protected.
HOME_SAMPLES = (CONFIG, ".mcp.json", ".claude/settings.local.json", ".codex/config.toml")
ROOT_SAMPLES = (*PROTECTED_DIRS, "kb/index.md", "registry.yaml")
WORKSPACE_SAMPLES = (RECORD, ".claude/settings.json", ".codex/hooks.json")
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
GIT_WRITES = frozenset("rm mv clean restore checkout reset stash".split())
# Options before a git subcommand that take a value, such as git -C path.
GIT_GLOBAL_OPTIONS = frozenset({"-C", "-c"})
SHELLS = frozenset({"sh", "bash", "zsh"})
INTERPRETERS = frozenset({"python", "python3", "perl", "ruby", "node", *SHELLS})
_PUNCTUATION = "();<>|&\n"
_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# A heredoc start, such as <<EOF, <<'EOF', or <<-EOF. Group 2 is the end word.
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
_WORD = re.compile(r"[\w./-]+")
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
        return _workspace_reason(kb, path)
    if reason := _home_reason(kb, rel_home):
        return reason
    rel = _rel(path, kb.root)
    return None if rel is None else _kb_reason(rel)


def _workspace_reason(kb: Kb, path: Path) -> str | None:
    # The workspace's AGENTS.md, CLAUDE.md, and code sit next to the KB and are the agent's to change.
    rel = _rel(path, kb.home.parent)
    if rel and _matches(rel, WORKSPACE_CONFIG):
        return f"{rel} is the workspace's agent configuration. Run keel workspace"
    return None


def _home_reason(kb: Kb, rel: str) -> str | None:
    """Say why a path next to keel.yaml is keel's, the user's, or agent configuration."""
    if rel in _managed(kb.config.mode, kb.config.agents):
        return f"{rel} is managed by keel. Put your changes in AGENTS.local.md"
    if rel == CONFIG:
        return f"{CONFIG} is your KB's configuration. Edit it yourself"
    if _matches(rel, AGENT_CONFIG):
        return f"{rel} is agent configuration. Ask the user to edit it"
    return None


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
            elif (value := _attached(word, name)) is not None:
                values.append(value)
    return values


def _attached(word: str, name: str) -> str | None:
    """Return the value glued to an option, as in --output=PATH or -oPATH."""
    prefix = f"{name}=" if name.startswith("--") else name
    return word[len(prefix) :] if word.startswith(prefix) and len(word) > len(name) else None


def _plain(args: list[str]) -> list[str]:
    return [w for w in args if not w.startswith("-")]


def _last_plain(args: list[str]) -> list[str]:
    return _plain(args)[-1:]


def _sed_targets(args: list[str]) -> list[str]:
    return _plain(args) if any(w.startswith("-i") for w in args) else []


def _copy_targets(args: list[str]) -> list[str]:
    """Return the destination: the folder after -t, else the last argument."""
    return _option(args, "-t", "--target-directory") or _last_plain(args)


def _find_targets(args: list[str]) -> list[str]:
    """Return the start paths of a find that deletes or runs a command."""
    if "-delete" not in args and not {"-exec", "-execdir"} & set(args):
        return []
    end = next((i for i, w in enumerate(args) if w.startswith(("-", "(", "!"))), len(args))
    return args[:end] or ["."]


def _tar_targets(args: list[str]) -> list[str]:
    """Return the folder a tar extracts into."""
    return (_option(args, "-C", "--directory") or ["."]) if _tar_extracts(args) else []


def _tar_extracts(args: list[str]) -> bool:
    # The first word may hold short flags without a dash, as in tar xf.
    short = [
        w.lstrip("-") for i, w in enumerate(args) if (i == 0 or w[:1] == "-") and w[:2] != "--"
    ]
    return "--extract" in args or any("x" in flags for flags in short)


def _git_targets(args: list[str]) -> list[str]:
    """Return the paths of a git subcommand that changes the work tree."""
    while args and args[0] in GIT_GLOBAL_OPTIONS:
        args = args[2:]
    return _plain(args[1:]) if args and args[0] in GIT_WRITES else []


# Program name to a function that returns the paths its arguments write.
TARGET_FINDERS: dict[str, Callable[[list[str]], list[str]]] = {
    **dict.fromkeys(WRITERS, _plain),
    **dict.fromkeys(COPIERS, _copy_targets),
    "rsync": _last_plain,
    "sed": _sed_targets,
    "curl": lambda args: _option(args, "-o", "--output"),
    "wget": lambda args: _option(args, "-O", "--output-document"),
    "dd": lambda args: _option(args, "of="),
    "find": _find_targets,
    "tar": _tar_targets,
    "git": _git_targets,
}


def _without_heredoc_text(command: str) -> str:
    """Drop heredoc bodies, which are text, unless a shell or interpreter on that line runs them."""
    lines, kept = command.split("\n"), []
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        if any(Path(w).name in INTERPRETERS for w in _WORD.findall(line)):
            continue
        for _, end in _HEREDOC.findall(line):
            while i < len(lines) and lines[i].strip() != end:
                i += 1
            i += 1
    return "\n".join(kept)


def _bash_reason(kb: Kb, command: str, cwd: Path) -> str | None:
    """Best-effort check of a shell command; lint's raw hash check is the backstop."""
    for segment, redirects in _segments(_without_heredoc_text(command)):
        words = _unwrap(segment)
        program = Path(words[0]).name if words else "keel"
        if program == "cd" and len(words) > 1:
            cwd = (cwd / words[1]).resolve()
        elif reason := _segment_reason(kb, program, words, redirects, cwd):
            return reason
    return None


def _segment_reason(
    kb: Kb, program: str, words: list[str], redirects: list[str], cwd: Path
) -> str | None:
    if program == "keel":
        return None
    if reason := _inline_reason(kb, program, words, cwd):
        return reason
    finder = TARGET_FINDERS.get(program)
    targets = redirects + (finder(words[1:]) if finder else [])
    return next((r for t in targets if t and (r := protected_reason(kb, cwd / t))), None)


def _inline_reason(kb: Kb, program: str, words: list[str], cwd: Path) -> str | None:
    """Check the code a command runs inline: a shell's -c string, or an interpreter's script."""
    if program in SHELLS and "-c" in words[:-1]:
        return _bash_reason(kb, words[words.index("-c") + 1], cwd)
    if program in INTERPRETERS and cwd.resolve().is_relative_to(kb.home):
        return _script_reason(program, words)
    return None


def _script_reason(program: str, words: list[str]) -> str | None:
    """Flag an inline script that seems to write below a protected folder."""
    text = " ".join(words).lower()
    mentioned = [d for d in PROTECTED_DIRS if f"{d}/" in text]
    if mentioned and _WRITE_HINT.search(text):
        return f"a {program} command that writes to {mentioned[0]}/ may change originals"
    return None


def _patch_reason(kb: Kb, patch: str, cwd: Path) -> str | None:
    """Check every file a Codex apply_patch adds, updates, deletes, or moves to."""
    targets = _PATCH_PATH.findall(patch)
    return next((r for t in targets if (r := protected_reason(kb, cwd / t))), None)


def check_tool_call(kb: Kb, tool: str, tool_input: dict[str, object], cwd: Path) -> str | None:
    """Return why this tool call must be blocked, or None to let it run."""
    if field := FILE_TOOLS.get(tool):
        return protected_reason(kb, cwd / str(tool_input.get(field, "")))
    if field := SHELL_TOOLS.get(tool):
        return _bash_reason(kb, str(tool_input.get(field, "")), cwd)
    if field := PATCH_TOOLS.get(tool):
        return _patch_reason(kb, str(tool_input.get(field, "")), cwd)
    return None


def decide(event: object, folder: Path | None) -> tuple[str | None, bool]:
    """Return why the event's tool call must be blocked, and whether it came from Antigravity."""
    if not isinstance(event, dict):
        raise TypeError(event)
    # Antigravity sends toolCall and ignores exit codes, so it gets a JSON decision.
    antigravity = "toolCall" in event
    if antigravity:
        tool, tool_input = _tool_call(event["toolCall"], "name", "args")
    else:
        tool, tool_input = _tool_call(event, "tool_name", "tool_input")
    cwd = Path(event.get("cwd") or Path.cwd())
    return _hook_reason(_hook_folder(folder, cwd), cwd, tool, tool_input), antigravity


def _tool_call(call: object, name_key: str, input_key: str) -> tuple[str, dict[str, object]]:
    """Return the tool name and its input, or raise TypeError for any other shape."""
    if not isinstance(call, dict):
        raise TypeError(call)
    tool = call.get(name_key) or ""
    tool_input = call.get(input_key) or {}
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        raise TypeError(tool_input)
    return tool, tool_input


def _hook_folder(folder: Path | None, cwd: Path) -> Path | None:
    """Find -C from the agent's cwd or a parent of it, then from keel's own cwd."""
    # Antigravity runs hooks in the folder of hooks.json, and agents cd into code repositories.
    if folder is None:
        return None
    for base in (cwd, *cwd.parents, Path.cwd()):
        if (base / folder / CONFIG).is_file():
            return base / folder
    return cwd / folder


def _hook_reason(
    folder: Path | None, cwd: Path, tool: str, tool_input: dict[str, object]
) -> str | None:
    try:
        home = find_home(folder or cwd)
    except KeelError:
        return None
    try:
        kb = Kb(home, Config.load(home / CONFIG))
    except (KeelError, ValueError) as e:
        return f"{CONFIG} does not load: {e}. Fix it, then retry"
    return check_tool_call(kb, tool, tool_input, cwd)
