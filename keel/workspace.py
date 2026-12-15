"""The workspace around a KB: one agent session for the KB and the team's code repositories."""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from keel.errors import KeelError
from keel.kb import Kb
from keel.project import ASSETS, Change, keel_wrote, managed_files, refuse_foreign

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


def workspace_files(kb: Kb) -> dict[str, str]:
    """Return the agent files for the KB's parent folder, by path relative to it."""
    name, agents = kb.home.name, kb.config.agents
    kb_files = managed_files(kb.config.mode, agents)
    hook = f"keel -C {name} hook pre-tool"
    root = kb.home.parent
    repos = sorted(
        p.parent.name for p in root.glob("*/.git") if p.parent != kb.home and p.parent.is_dir()
    )
    files = {
        rel: text
        for rel, text in kb_files.items()
        if rel.startswith((".claude/skills/", ".agents/skills/"))
    }
    files["AGENTS.md"] = _agents_md(kb, repos)
    for rel in (".codex/hooks.json", ".agents/hooks.json"):
        if rel in kb_files:
            files[rel] = _json(kb_files[rel], lambda s: hook if s == HOOK else s)
    if "claude" in agents:
        files["CLAUDE.md"] = (
            f"{MARKER.format(kb=name)}\n@AGENTS.md\n@{name}/AGENTS.md\n@{name}/AGENTS.local.md\n"
        )

        def fix(s: str) -> str:
            return hook if s == HOOK else s.replace("Edit(/", f"Edit(/{name}/", 1)

        files[".claude/settings.json"] = _json(kb_files[".claude/settings.json"], fix, AGENT_CONFIG)
    return files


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
    root = kb.home.parent
    changes = []
    for rel, new in workspace_files(kb).items():
        path = root / rel
        old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        if old != new:
            changes.append(Change(rel, old, new))
    return changes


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
    cloned, skipped = _repos(kb, check=check)
    changes = pending(kb)
    refuse_foreign(root, [c.path for c in changes if c.old and not keel_wrote(c.old)])
    if not check:
        for change in changes:
            path = root / change.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(change.new, encoding="utf-8")
    return cloned, changes, skipped
