"""The workspace around a KB: one agent session for the KB and the team's code repositories."""

import re
import shutil
import subprocess
from dataclasses import dataclass, field, replace
from pathlib import Path

from keel.agents import AGENTS, REGISTRY
from keel.errors import KeelError
from keel.kb import CONFIG, Kb, today
from keel.own.legacy import legacy_owner
from keel.own.record import Record, load_record, save_record
from keel.own.safeio import read_text
from keel.project import (
    Change,
    apply_changes,
    foreign_paths,
    keel_wrote,
    managed_files,
    refuse_foreign,
)
from keel.wsplan import Plan, backup_files
from keel.wsplan.markdown import md_plan
from keel.wsplan.settings import settings_plan

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def repo_folder(url: str) -> str:
    """Return the folder a clone of this URL goes in, for example payments-service."""
    name = url.rstrip("/").rsplit("/", 1)[-1].rsplit(":", 1)[-1].removesuffix(".git")
    if not SAFE_NAME.match(name):
        msg = f"keel.yaml repos: cannot make a folder name from '{url}'"
        raise KeelError(msg)
    return name


def workspace_files(kb: Kb, agents: tuple[str, ...] | None = None) -> dict[str, str]:
    """Return the skill files keel owns whole in the KB's parent folder, by path relative to it."""
    agents = kb.config.agents if agents is None else agents
    return {
        rel: text
        for rel, text in managed_files(kb.config.mode, agents).items()
        if rel.startswith((".claude/skills/", ".agents/skills/"))
    }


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


def plan(kb: Kb) -> tuple[Plan, Record]:
    """Return what `keel workspace` would change in the workspace folder. Writes nothing.

    Every refusal is raised here, so a caller that plans first refuses before its first write.
    """
    _check_workspace(kb)
    root = kb.home.parent
    record = load_record(root)
    if record:
        # Another KB can take over a workspace whose KB folder is gone: only the name changes.
        record.kb = kb.home.name
    else:
        # The KB folder may have been renamed since 1.4.0: any owner means a 1.4.0 workspace.
        legacy = legacy_owner(read_text(root / "AGENTS.md")) is not None
        record = Record(kb=kb.home.name, legacy=legacy)
    result = md_plan(kb, root, record)
    settings = settings_plan(kb, root, record)
    result.changes += settings.changes
    result.notes += settings.notes
    result.changes += _file_changes(kb)
    merged = {"AGENTS.md", "CLAUDE.md", *(a.hook_file for a in REGISTRY.values())}
    refuse_foreign(root, foreign_paths([c for c in result.changes if c.path not in merged]))
    return result, record


def pending(kb: Kb) -> list[Change]:
    """Return workspace files that differ, and keel's files for agents no longer configured."""
    return plan(kb)[0].changes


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


@dataclass
class Run:
    cloned: list[str]
    changes: list[Change]
    skipped: list[str]
    notes: list[str]
    backups: list[str] = field(default_factory=list)


def workspace(kb: Kb, *, check: bool) -> Run:
    """Clone missing repositories from keel.yaml, then write the workspace's agent files."""
    plan(kb)  # stops on a broken block or a user file keel would replace, before any clone
    cloned, skipped = _repos(kb, check=check)
    result, record = plan(kb)
    root = kb.home.parent
    backups: list[Path] = []
    if not check:
        prior = load_record(root)
        backups = backup_files(root, result.changes, f"{today():%Y%m%d}")
        # A crash after this save leaves `legacy` and `added` as they were, so the next run resumes.
        save_record(root, replace(record, added=prior.added if prior else {}))
        apply_changes(root, result.changes)
        record.legacy = False
        save_record(root, record)
    return Run(
        cloned, result.changes, skipped, result.notes, [str(p.relative_to(root)) for p in backups]
    )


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
