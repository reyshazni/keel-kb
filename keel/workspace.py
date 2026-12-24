"""The workspace around a KB: one agent session for the KB and the team's code repositories."""

import json
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from keel.agents import AGENTS, CLAUDE, agents_named
from keel.errors import KeelError
from keel.kb import CONFIG, Kb
from keel.own.legacy import legacy_owner
from keel.own.record import Record, load_record, save_record
from keel.own.safeio import read_text
from keel.project import (
    ASSETS,
    Change,
    apply_changes,
    foreign_paths,
    keel_wrote,
    managed_files,
    refuse_foreign,
)
from keel.wsplan import Plan, backup_files
from keel.wsplan.markdown import md_plan

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MARKER = "<!-- Managed by keel. `keel workspace` writes this file from {kb}/keel.yaml. -->"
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


def _agents_body(kb: Kb, repos: list[str]) -> str:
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


def plan(kb: Kb) -> Plan:
    """Return what `keel workspace` would change in the workspace folder. Writes nothing."""
    root = kb.home.parent
    record = load_record(root)
    if record:
        # Another KB can take over a workspace whose KB folder is gone: only the name changes.
        record = replace(record, kb=kb.home.name)
    else:
        legacy = legacy_owner(read_text(root / "AGENTS.md")) == kb.home.name
        record = Record(kb=kb.home.name, legacy=legacy)
    body = _agents_body(kb, _code_repos(kb))
    first = md_plan(root, "AGENTS.md", body, record)
    return replace(first, changes=[*first.changes, *_file_changes(kb)])


def pending(kb: Kb) -> list[Change]:
    """Return workspace files that differ, and keel's files for agents no longer configured."""
    return plan(kb).changes


def _file_changes(kb: Kb) -> list[Change]:
    """Return the files keel owns whole that differ, and files of agents no longer configured."""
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
    record = load_record(root)
    return record.kb if record else legacy_owner(read_text(root / "AGENTS.md"))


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


@dataclass(frozen=True)
class Run:
    cloned: list[str]
    changes: list[Change]
    skipped: list[str]
    notes: list[str]


def workspace(kb: Kb, *, check: bool) -> Run:
    """Clone missing repositories from keel.yaml, then write the workspace's agent files."""
    _check_workspace(kb)
    plan(kb)  # stops on a broken block before anything is cloned
    cloned, skipped = _repos(kb, check=check)
    run = plan(kb)
    root = kb.home.parent
    refuse_foreign(root, foreign_paths([c for c in run.changes if c.path != "AGENTS.md"]))
    if not check:
        backup_files(root, run.changes)
        # A crash after this save leaves `legacy` and `added` as they were, so the next run resumes.
        save_record(root, replace(run.after, added=run.before.added, legacy=run.before.legacy))
        apply_changes(root, run.changes)
        save_record(root, replace(run.after, legacy=False))
    return Run(cloned, run.changes, skipped, run.notes)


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
    # A recorded KB folder that has no keel.yaml any more is stale: another KB can take over.
    if other not in {None, name} and (root / other / CONFIG).exists():
        msg = f"{root} is the workspace of {other}/. One folder holds one KB's workspace"
        raise KeelError(msg)
