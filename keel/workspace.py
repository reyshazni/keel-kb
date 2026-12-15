"""The workspace around a KB: one agent session for the KB and the team's code repositories."""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from keel.agents import AGENTS, CLAUDE, agents_named
from keel.errors import KeelError
from keel.kb import Kb
from keel.project import (
    ASSETS,
    Change,
    apply_changes,
    foreign_paths,
    keel_wrote,
    managed_files,
    refuse_foreign,
)

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MARKER = "<!-- Managed by keel. `keel workspace` writes this file from {kb}/keel.yaml. -->"
_OWNER = re.compile(r"`keel workspace` writes this file from (.+?)/keel\.yaml")
HOOK = "keel hook pre-tool"
# Agent settings at the workspace root, which the guard keeps away from the agent.
AGENT_CONFIG = (
    "Edit(/.claude/settings.json)",
    "Edit(/.claude/settings.local.json)",
    "Edit(/.claude/skills/kb-*/**)",
    "Edit(/.codex/**)",
    "Edit(/.agents/**)",
    "Edit(/.mcp.json)",
    "Edit(/AGENTS.md)",
    "Edit(/CLAUDE.md)",
)


def repo_folder(url: str) -> str:
    """Return the folder a clone of this URL goes in, for example payments-service."""
    name = url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1].removesuffix(".git")
    if not SAFE_NAME.match(name):
        msg = f"keel.yaml repos: cannot make a folder name from '{url}'"
        raise KeelError(msg)
    return name


def _agents_md(kb: Kb, repos: list[str]) -> str:
    rows = "\n".join(f"| `{repo}/` | Code repository, its own git |" for repo in repos)
    text = (ASSETS / "workspace-AGENTS.md").read_text(encoding="utf-8")
    return text.replace("{{kb}}", kb.home.name).replace("{{repos}}\n", rows + "\n" if rows else "")


def _json(text: str, fix: Callable[[str], str], deny: tuple[str, ...] = ()) -> str:
    """Rewrite every string in a JSON file with fix, and add deny rules to its permissions."""

    def walk(node: object) -> object:
        if isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        if isinstance(node, list):
            return [walk(value) for value in node]
        return fix(node) if isinstance(node, str) else node

    config = walk(json.loads(text))
    if deny and isinstance(config, dict):
        config["permissions"]["deny"] += deny
    return json.dumps(config, indent=2, ensure_ascii=False) + "\n"


def workspace_files(kb: Kb, agents: tuple[str, ...] | None = None) -> dict[str, str]:
    """Return the agent files for the KB's parent folder, by path relative to it."""
    name = kb.home.name
    agents = kb.config.agents if agents is None else agents
    kb_files = managed_files(kb.config.mode, agents)
    hook = f"keel -C {name} hook pre-tool"
    files = {
        rel: text
        for rel, text in kb_files.items()
        if rel.startswith((".claude/skills/", ".agents/skills/"))
    }
    files["AGENTS.md"] = _agents_md(kb, _code_repos(kb))
    for agent in agents_named(agents):
        # Claude Code also needs CLAUDE.md and deny rules; the others only need the hook.
        if agent is CLAUDE:
            files |= _claude_files(name, kb_files[agent.hook_file], hook)
        else:
            files[agent.hook_file] = _json(
                kb_files[agent.hook_file], lambda s: hook if s == HOOK else s
            )
    return files


def _code_repos(kb: Kb) -> list[str]:
    """Return the git repositories next to the KB folder, by folder name."""
    root = kb.home.parent
    return sorted(
        p.parent.name for p in root.glob("*/.git") if p.parent != kb.home and p.parent.is_dir()
    )


def _claude_files(name: str, settings: str, hook: str) -> dict[str, str]:
    """Return CLAUDE.md and Claude Code settings that point into the KB folder."""

    def fix(s: str) -> str:
        return hook if s == HOOK else s.replace("Edit(/", f"Edit(/{name}/", 1)

    claude_md = (
        f"{MARKER.format(kb=name)}\n@AGENTS.md\n@{name}/AGENTS.md\n@{name}/AGENTS.local.md\n"
    )
    return {"CLAUDE.md": claude_md, ".claude/settings.json": _json(settings, fix, AGENT_CONFIG)}


def _clone(root: Path, url: str) -> str:
    dest = root / repo_folder(url)
    git = shutil.which("git")
    if git is None:
        msg = "git not found. keel workspace needs git to clone the repositories in keel.yaml"
        raise KeelError(msg)
    out = subprocess.run(
        [git, "-c", "protocol.ext.allow=never", "clone", "-q", "--", url, str(dest)],
        capture_output=True,
        text=True,
        check=False,
    )
    if out.returncode != 0:
        msg = f"git clone {url}: {out.stderr.strip()}"
        raise KeelError(msg)
    return dest.name


def pending(kb: Kb) -> list[Change]:
    """Return workspace files that differ, and keel's files for agents no longer configured."""
    root = kb.home.parent
    files = workspace_files(kb)
    changes = []
    for rel, new in files.items():
        old = _read(root / rel)
        if old != new:
            changes.append(Change(rel, old, new))
    for rel in sorted(workspace_files(kb, AGENTS).keys() - files.keys()):
        old = _read(root / rel)
        if keel_wrote(old):
            changes.append(Change(rel, old, ""))
    return changes


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def set_up_for(root: Path) -> str | None:
    """Return the KB folder name that `keel workspace` set this folder up for, else None."""
    path = root / "AGENTS.md"
    found = path.is_file() and _OWNER.search(path.read_text(encoding="utf-8", errors="replace"))
    return found.group(1) if found else None


def is_set_up(kb: Kb) -> bool:
    return set_up_for(kb.home.parent) == kb.home.name


def _repos(kb: Kb, *, check: bool) -> tuple[list[str], list[str]]:
    """Clone the missing repositories, and say why any of them was skipped."""
    root, cloned, skipped, seen = kb.home.parent, [], [], set()
    for url in kb.config.repos:
        name = repo_folder(url)
        if name == kb.home.name:
            skipped.append(f"{url}: {name}/ is the KB folder")
        elif name in seen:
            skipped.append(f"{url}: another repository in keel.yaml uses {name}/")
        elif (root / name).exists() and not (root / name / ".git").exists():
            skipped.append(f"{url}: {name}/ exists and is not a git repository")
        elif not (root / name).exists() and not check:
            cloned.append(_clone(root, url))
        seen.add(name)
    return cloned, skipped


def workspace(kb: Kb, *, check: bool) -> tuple[list[str], list[Change], list[str]]:
    """Clone missing repositories from keel.yaml, then write the workspace's agent files."""
    _check_workspace(kb)
    cloned, skipped = _repos(kb, check=check)
    changes = pending(kb)
    root = kb.home.parent
    refuse_foreign(root, foreign_paths(changes))
    if not check:
        apply_changes(root, changes)
    return cloned, changes, skipped


def _check_workspace(kb: Kb) -> None:
    """Refuse a home or root parent folder, a folder name hooks cannot use, or another KB's."""
    root, name = kb.home.parent, kb.home.name
    if root == Path(root.anchor) or root == Path.home().resolve():
        msg = f"{kb.home} sits in your home folder or the disk root. Move it into a team folder"
        raise KeelError(msg)
    if not SAFE_NAME.match(name):
        msg = (
            f"the KB folder name '{name}' has characters that break agent hooks. Use letters, "
            "digits, '.', '_', and '-': rename the folder, for example team-kb"
        )
        raise KeelError(msg)
    other = set_up_for(root)
    if other not in {None, name}:
        msg = f"{root} is the workspace of {other}/. One folder holds one KB's workspace"
        raise KeelError(msg)
