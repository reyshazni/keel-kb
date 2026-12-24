"""Whether Claude Code loads the workspace AGENTS.md, judged from the user's own files."""

import re
from dataclasses import dataclass
from pathlib import Path

from keel.errors import KeelError
from keel.own.block import strip_block
from keel.own.safeio import read_text

_FENCE = re.compile(r"^ {0,3}(```|~~~)")
_IMPORT = re.compile(r"(?<!\S)@(\./)?AGENTS\.md(?!\S)")
_NOTICE = (
    "Claude Code does not read AGENTS.md here, because another Claude file hides it. "
    "Add a line `@AGENTS.md` to your CLAUDE.md so Claude Code loads it."
)


@dataclass(frozen=True)
class Facts:
    agents_md: bool
    claude_md: bool
    imports: bool
    hidden: bool
    linked: bool


def _mine(path: Path) -> str:
    """Return the user's text in the file: everything outside keel's block.

    Reading never fails on content. When the block cannot be parsed, all the text is the user's.
    """
    text = read_text(path)
    try:
        return strip_block(text, path.name)
    except KeelError:
        return text


def _imports(text: str) -> bool:
    fenced = False
    for line in text.splitlines():
        if _FENCE.match(line):
            fenced = not fenced
        elif not fenced and _IMPORT.search(line):
            return True
    return False


def probe(root: Path, ceiling: Path | None = None) -> Facts:
    """Read the workspace folder and its parents up to ceiling (default the disk root)."""
    root = root.resolve()
    stop = ceiling.resolve() if ceiling else None
    home = Path.home().resolve()
    hidden = False
    for folder in (root, *root.parents):
        # ~/.claude/CLAUDE.md is the user-level file, which never hides AGENTS.md.
        names = ["CLAUDE.local.md"] + ([] if folder == home else [".claude/CLAUDE.md"])
        if folder != root:
            names.append("CLAUDE.md")
        hidden = hidden or any(_mine(folder / n).strip() for n in names)
        if folder == stop:
            break
    agents, claude = root / "AGENTS.md", root / "CLAUDE.md"
    claude_text = _mine(claude)
    return Facts(
        agents_md=bool(_mine(agents).strip()),
        claude_md=bool(claude_text.strip()),
        imports=_imports(claude_text),
        hidden=hidden,
        linked=agents.exists() and claude.exists() and agents.samefile(claude),
    )


def decide(facts: Facts) -> tuple[str, str | None]:
    """Return (mode, notice): "imports" keel adds the import, "user" the user did, "own" neither."""
    if facts.linked or (facts.claude_md and not facts.imports):
        return "own", None
    if facts.imports:
        return "user", None
    if facts.agents_md and facts.hidden:
        return "own", _NOTICE
    return "imports", None
