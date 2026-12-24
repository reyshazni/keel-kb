"""keel 1.4.0 and older owned the whole workspace AGENTS.md and named its KB on line 1."""

import re
from pathlib import Path
from typing import Any

from keel.own.safeio import read_text

# Settings entries keel 1.4.0 wrote that keel no longer owns. The conversion removes them once.
RETIRED: dict[str, dict[str, Any]] = {
    ".claude/settings.json": {"permissions": {"deny": ["Edit(/AGENTS.md)", "Edit(/CLAUDE.md)"]}}
}

_OWNER = re.compile(
    r"^<!-- Managed by keel\. `keel workspace` writes this file from (.+?)/keel\.yaml"
)


def legacy_owner(text: str) -> str | None:
    """Return the KB folder named by the old first line, else None."""
    found = _OWNER.match(text)
    return found.group(1) if found else None


_HOOK = re.compile(r"keel -C ([A-Za-z0-9][A-Za-z0-9._-]*) hook pre-tool")


def legacy_names(root: Path, settings_text: str) -> set[str]:
    """Return the KB folder names a 1.4.0 workspace may have used: the .md first lines and hooks."""
    owners = (legacy_owner(read_text(root / name)) for name in ("AGENTS.md", "CLAUDE.md"))
    return {n for n in (*owners, *_HOOK.findall(settings_text)) if n}


_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+")
# A code repository row is the one line keel wrote for each git folder next to the KB.
_REPO_ROW = re.compile(r"^\| `[A-Za-z0-9][A-Za-z0-9._-]*/` \| Code repository, its own git \|$")
_HEADER = "| Folder | What it is |"
_SEPARATOR = "|---|---|"
_TEXT = (
    "<!-- Managed by keel. `keel workspace` writes this file from {kb}/keel.yaml. -->",
    "# Workspace",
    (
        "Start your agent in this folder. It holds one knowledge base and the team's code "
        "repositories. This folder is not a git repository: `{kb}/` and each code repository have "
        "their own git."
    ),
    _HEADER,
    (
        "| `{kb}/` | The knowledge base. Follow `{kb}/AGENTS.md` and `{kb}/AGENTS.local.md` for "
        "every question and every change to knowledge |"
    ),
    (
        "- `keel` finds `{kb}/` from here. Paths it prints are relative to `{kb}/`, for example "
        "`{kb}/kb/docs/...`."
    ),
    (
        "- `keel` finds `{kb}/` from here. Paths it prints are relative to `{kb}/`. Add the prefix "
        "here: `kb/docs/x.md` is `{kb}/kb/docs/x.md`. Use the prefixed path in citation links."
    ),
    "- Run git for the KB inside it: `git -C {kb} status`.",
    (
        "- Before you change code in a repository, read its `AGENTS.md`, `CLAUDE.md`, or "
        "`README.md`, and follow it."
    ),
    "- Run git inside each repository: `git -C <folder> status`.",
    "@AGENTS.md",
    "@{kb}/AGENTS.md",
    "@{kb}/AGENTS.local.md",
)


def strip_legacy_md(text: str) -> tuple[str, bool]:
    """Remove the lines keel 1.4.0 or older wrote, and say if the user's own text remains.

    A line goes only when it matches what keel wrote, word for word, once per file. A line the
    user changed or repeated stays. Without the marker line on top, the KB folder is unknown and
    no line that names it goes.
    """
    kb = legacy_owner(text)
    keel_lines = {t.replace("{kb}", kb or "") for t in _TEXT if kb is not None or "{kb}" not in t}
    lines = _LINE.findall(text)
    # keel wrote each fixed line once, and the separator only under its own header, so a second
    # copy or a separator under the user's table is the user's.
    ours: list[bool] = []
    seen: set[str] = set()
    for ln in lines:
        s = ln.rstrip("\r\n")
        if _REPO_ROW.match(s):
            ours.append(True)
        elif s == _SEPARATOR:
            ours.append(bool(ours) and ours[-1] and lines[len(ours) - 1].rstrip("\r\n") == _HEADER)
        elif s in keel_lines and s not in seen:
            seen.add(s)
            ours.append(True)
        else:
            ours.append(False)
    kept: list[str] = []
    dropped = [False] * len(lines)
    for i, line in enumerate(lines):
        blank = not line.strip()
        dropped[i] = ours[i] or (
            blank and ((i > 0 and dropped[i - 1]) or (i + 1 < len(lines) and ours[i + 1]))
        )
        if not dropped[i]:
            kept.append(line)
    user = any(line.strip() for line in kept)
    return ("".join(kept) if user else ""), user
