"""The workspace around a KB: one agent session for the KB and the team's code repositories."""

import re
import shutil
import subprocess
from pathlib import Path

from keel.errors import KeelError
from keel.kb import Kb
from keel.project import ASSETS, Change, keel_wrote, managed_files, refuse_foreign

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MARKER = "<!-- Managed by keel. `keel workspace` writes this file from {kb}/keel.yaml. -->"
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


def workspace_files(kb: Kb) -> dict[str, str]:
    """Return the agent files for the KB's parent folder, by path relative to it."""
    name, agents = kb.home.name, kb.config.agents
    kb_files = managed_files(kb.config.mode, agents)
    hook = f'"keel -C {name} hook pre-tool"'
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
            files[rel] = kb_files[rel].replace('"keel hook pre-tool"', hook)
    if "claude" in agents:
        files["CLAUDE.md"] = (
            f"{MARKER.format(kb=name)}\n@AGENTS.md\n@{name}/AGENTS.md\n@{name}/AGENTS.local.md\n"
        )
        settings = kb_files[".claude/settings.json"].replace('"keel hook pre-tool"', hook)
        settings = settings.replace('"Edit(/', f'"Edit(/{name}/')
        rules = "".join(f',\n      "{rule}"' for rule in AGENT_CONFIG)
        files[".claude/settings.json"] = settings.replace('.mcp.json)"\n', f'.mcp.json)"{rules}\n')
    return files


def _clone(root: Path, url: str) -> str | None:
    dest = root / repo_folder(url)
    if dest.exists():
        return None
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
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        if old != new:
            changes.append(Change(rel, old, new))
    return changes


def is_set_up(kb: Kb) -> bool:
    path = kb.home.parent / "AGENTS.md"
    return path.is_file() and "`keel workspace`" in path.read_text(encoding="utf-8")


def workspace(kb: Kb, *, check: bool) -> tuple[list[str], list[Change]]:
    """Clone missing repositories from keel.yaml, then write the workspace's agent files."""
    root = kb.home.parent
    if root == Path(root.anchor) or root == Path.home().resolve():
        msg = f"{kb.home} sits in your home folder or the disk root. Move it into a team folder"
        raise KeelError(msg)
    cloned = [] if check else [n for url in kb.config.repos if (n := _clone(root, url))]
    changes = pending(kb)
    refuse_foreign(root, [c.path for c in changes if c.old and not keel_wrote(c.old)])
    if not check:
        for change in changes:
            path = root / change.path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(change.new, encoding="utf-8")
    return cloned, changes
