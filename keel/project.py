"""A KB folder's life cycle: keel init makes it, keel upgrade keeps keel's files current."""

import difflib
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from keel import __version__
from keel.errors import KeelError
from keel.kb import (
    AGENTS,
    CONFIG,
    MODES,
    PACKAGE,
    Kb,
    check_agents,
    plain_value,
    today,
    user_name,
)

ASSETS = PACKAGE / "assets"
HINTS = PACKAGE / "hints"
WORKFLOW = ".github/workflows/keel.yml"
DEMO_SKIP = frozenset({"data", ".index", "__pycache__"})
# Files keel init writes besides the managed ones.
INIT_FILES = (
    CONFIG,
    "README.md",
    "AGENTS.local.md",
    ".gitignore",
    ".gitattributes",
    "kb/glossary.md",
    "evals/golden.jsonl",
    "raw/.gitkeep",
    "inbox/.gitkeep",
    "kb/docs/.gitkeep",
)
# Written once and owned by the user from then on; keel upgrade never touches them.
WRITE_ONCE = ("README.md", "AGENTS.local.md")
# Files where keel adds its lines and keeps the user's.
MERGED_FILES = (".gitignore", ".gitattributes")
# Text only keel writes. Settings files from before the hook existed carry only keel's allow rules.
KEEL_MARKERS = ("Managed by keel", "hook pre-tool", "Bash(keel search")
# Each agent's own files, by path in the KB and asset name. Skills go to .agents/skills for all.
AGENT_FILES = {
    "claude": {"CLAUDE.md": "CLAUDE.md", ".claude/settings.json": "settings.json"},
    "codex": {".codex/hooks.json": "codex-hooks.json"},
    "antigravity": {".agents/hooks.json": "antigravity-hooks.json"},
}


@dataclass(frozen=True)
class Change:
    path: str
    old: str
    new: str

    def diff(self) -> str:
        lines = difflib.unified_diff(
            self.old.splitlines(keepends=True),
            self.new.splitlines(keepends=True),
            f"a/{self.path}",
            f"b/{self.path}",
        )
        return "".join(lines)


def version_range(version: str = __version__) -> str:
    """Return the pip range that allows fixes but no breaking change, for example >=0.2,<0.3."""
    major, minor = (int(part) for part in version.split(".")[:2])
    if major == 0:
        return f">=0.{minor},<0.{minor + 1}"
    return f">={major},<{major + 1}"


def managed_files(mode: str, agents: tuple[str, ...] = AGENTS) -> dict[str, str]:
    """Return the files keel owns in a KB, by path relative to keel.yaml."""
    files = {"AGENTS.md": (ASSETS / "AGENTS.md").read_text(encoding="utf-8")}
    skills = {
        skill.parent.name: skill.read_text(encoding="utf-8")
        for skill in sorted((ASSETS / "skills").glob("*/SKILL.md"))
    }
    for name, text in skills.items():
        files[f".agents/skills/{name}/SKILL.md"] = text
    for agent in agents:
        for rel, asset in AGENT_FILES[agent].items():
            files[rel] = (ASSETS / asset).read_text(encoding="utf-8")
    if "claude" in agents:
        for name, text in skills.items():
            files[f".claude/skills/{name}/SKILL.md"] = text
    if mode == "git":
        workflow = (ASSETS / "workflow.yml").read_text(encoding="utf-8")
        files[WORKFLOW] = workflow.replace("{{version_range}}", version_range())
    return files


def pending_changes(home: Path, mode: str, agents: tuple[str, ...] = AGENTS) -> list[Change]:
    """Return managed files that differ, and keel's files for agents or CI no longer configured."""
    files = managed_files(mode, agents)
    changes = []
    for rel, new in files.items():
        old = _read(home / rel)
        if old != new:
            changes.append(Change(rel, old, new))
    for rel in managed_files("git").keys() - files.keys():
        old = _read(home / rel)
        if keel_wrote(old):
            changes.append(Change(rel, old, ""))
    return changes


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _write(home: Path, rel: str, text: str) -> None:
    path = home / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def keel_wrote(text: str) -> bool:
    """Tell a file keel wrote from one a person or another tool wrote, by keel's marker."""
    return any(m in text for m in KEEL_MARKERS) or text.startswith("---\nname: kb-")


def foreign_paths(changes: list[Change]) -> list[str]:
    """Return the paths whose change would replace a file keel did not write."""
    return [c.path for c in changes if c.old and not keel_wrote(c.old)]


def refuse_foreign(home: Path, paths: list[str]) -> None:
    """Stop before keel replaces files that someone else wrote."""
    if paths:
        msg = (
            f"{home} already has {', '.join(sorted(paths))}, not written by keel. keel would "
            "replace them. Move your rules into AGENTS.local.md and your Claude Code settings "
            "into .claude/settings.local.json, delete the old files, then run keel again"
        )
        raise KeelError(msg)


def upgrade(kb: Kb, *, check: bool) -> list[Change]:
    """Return the managed files that differ from this keel version, and write them unless check."""
    changes = pending_changes(kb.home, kb.config.mode, kb.config.agents)
    refuse_foreign(kb.home, foreign_paths(changes))
    if not check:
        for change in changes:
            if change.new:
                _write(kb.home, change.path, change.new)
            else:
                _remove(kb.home, change.path)
        _merge_git_files(kb.home)
    return changes


def _remove(home: Path, rel: str) -> None:
    """Delete a file keel wrote, then the folders it leaves empty."""
    path = home / rel
    path.unlink()
    for folder in path.parents:
        if folder == home or any(folder.iterdir()):
            break
        folder.rmdir()


def _demo_source() -> Path:
    """Return the demo KB: packaged in the wheel, or examples/acme-kb in a source checkout."""
    packaged = PACKAGE / "demo"
    return packaged if packaged.is_dir() else PACKAGE.parent / "examples" / "acme-kb"


def _fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace(f"{{{{{key}}}}}", value)
    return text


def init(
    target: Path,
    mode: str,
    name: str | None,
    *,
    demo: bool,
    agents: tuple[str, ...] = AGENTS,
) -> list[str]:
    """Make a new KB folder and return the paths written, relative to it."""
    check_agents(agents, "--agents")
    _check_new_kb(target, mode)
    files = managed_files("git" if demo else mode, agents)
    _check_target(target, [*files, *INIT_FILES], demo=demo)
    refuse_foreign(target, [rel for rel in files if _foreign(target / rel)])
    target.mkdir(parents=True, exist_ok=True)
    written = _copy_demo(target) if demo else _write_starter(target, mode, name, agents)
    written += _write_once(target)
    written += _merge_git_files(target)
    for rel, text in files.items():
        _write(target, rel, text)
    return sorted({*written, *files})


def _check_new_kb(target: Path, mode: str) -> None:
    """Refuse a bad mode, a home or root folder, or a folder that is a KB already."""
    if mode not in MODES:
        msg = f"--mode must be git or local, got '{mode}'"
        raise KeelError(msg)
    if target.resolve() in {Path.home().resolve(), Path(target.resolve().anchor)}:
        msg = (
            f"{target} is your home folder or the disk root, where agents keep their own "
            "settings. Use a new folder, for example: keel init my-kb"
        )
        raise KeelError(msg)
    if (target / CONFIG).exists():
        msg = f"{target / CONFIG} exists already. To refresh keel's files there, run: keel upgrade"
        raise KeelError(msg)


def _foreign(path: Path) -> bool:
    return path.is_file() and not keel_wrote(_read(path))


def _write_once(target: Path) -> list[str]:
    """Write the files the user owns from then on, unless they exist; keel upgrade skips them."""
    values = {"name": Kb.load(target).config.name}
    written = []
    for rel in WRITE_ONCE:
        if not (target / rel).exists():
            _write(target, rel, _fill((ASSETS / rel).read_text(encoding="utf-8"), values))
            written.append(rel)
    return written


def _check_target(target: Path, rels: list[str], *, demo: bool) -> None:
    """Stop before writing anything if init would fail halfway and leave a half-made KB."""
    _check_folder(target)
    blocked = [rel for rel in rels if _blocked(target, rel)]
    if blocked:
        msg = f"{target} has {', '.join(sorted(blocked))} in the way of keel's files. Move it"
        raise KeelError(msg)
    if demo and target.exists() and any(target.iterdir()):
        msg = f"{target} is not empty. The demo needs an empty or new folder"
        raise KeelError(msg)


def _check_folder(target: Path) -> None:
    """Refuse a target that is a file, sits in a folder keel cannot write, or is inside a KB."""
    folder = target.resolve()
    existing = next(p for p in (folder, *folder.parents) if p.exists())
    if not existing.is_dir():
        msg = f"{existing} is a file. keel init needs a folder"
        raise KeelError(msg)
    if not os.access(existing, os.W_OK | os.X_OK):
        msg = f"cannot write in {existing}. Check its permissions"
        raise KeelError(msg)
    if home := next((p for p in folder.parents if (p / CONFIG).is_file()), None):
        msg = f"{target} is inside the KB at {home}. Make the new KB outside it"
        raise KeelError(msg)


def _blocked(target: Path, rel: str) -> bool:
    """Tell if a folder sits where keel writes rel, or a file sits where it needs a folder."""
    parents = [target / p for p in Path(rel).parents if p != Path()]
    return (target / rel).is_dir() or any(p.exists() and not p.is_dir() for p in parents)


def _merge_git_files(target: Path) -> list[str]:
    """Merge keel's lines into .gitignore and .gitattributes; return the ones that changed."""
    return [name for name in MERGED_FILES if _merge_lines(target, name)]


def _merge_lines(target: Path, name: str) -> bool:
    """Add keel's lines that an existing .gitignore or .gitattributes lacks; never remove one."""
    path = target / name
    # Bytes that are not UTF-8 pass through unchanged, and a CRLF file stays CRLF.
    have = path.read_bytes().decode("utf-8", "surrogateescape") if path.exists() else ""
    lines = (ASSETS / name.removeprefix(".")).read_text(encoding="utf-8").splitlines()
    present = set(have.splitlines())
    missing = [line for line in lines if line.strip() and line not in present]
    if not missing:
        return False
    path.write_bytes(_append_lines(have, missing).encode("utf-8", "surrogateescape"))
    return True


def _append_lines(have: str, lines: list[str]) -> str:
    """Return have with lines added after a blank line, in have's line ending."""
    nl = "\r\n" if "\r\n" in have else "\n"
    if not have:
        return nl.join(lines) + nl
    keep = have if have.endswith("\n") else have + nl
    return keep + nl + nl.join(lines) + nl


def _write_starter(target: Path, mode: str, name: str | None, agents: tuple[str, ...]) -> list[str]:
    values = {
        "name": plain_value(name or target.resolve().name) or "Knowledge base",
        "mode": mode,
        "agents": ", ".join(agents),
        "owner": user_name(target),
        "today": today().isoformat(),
    }
    config = _fill((ASSETS / "keel.yaml").read_text(encoding="utf-8"), values)
    _write(target, CONFIG, config)
    kb = Kb.load(target)
    values["review_by"] = kb.review_by().isoformat()
    golden = (
        '// One JSON per line: {"q": "a question as people ask it", "expect_ids": ["doc-id"]}\n'
    )
    starters = {
        "kb/glossary.md": _fill((ASSETS / "glossary.md").read_text(encoding="utf-8"), values),
        "evals/golden.jsonl": golden,
        "raw/.gitkeep": "",
        "inbox/.gitkeep": "",
        "kb/docs/.gitkeep": "",
    }
    written = [CONFIG]
    for rel, text in starters.items():
        if not (target / rel).exists():
            _write(target, rel, text)
            written.append(rel)
    return written


def _copy_demo(target: Path) -> list[str]:
    source = _demo_source()
    managed = set(managed_files("git"))
    written = []
    for path in sorted(source.rglob("*")):
        rel = path.relative_to(source)
        if path.is_dir() or DEMO_SKIP & set(rel.parts) or rel.as_posix() in managed:
            continue
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        written.append(rel.as_posix())
    return written


def hints(kind: str | None) -> str:
    """Return the probe hints for one connector kind, or the list of kinds."""
    kinds = sorted(p.stem for p in HINTS.glob("*.md"))
    if kind is None:
        return "Probe hints: " + ", ".join(kinds) + ". Show one with: keel hints <kind>"
    path = HINTS / f"{kind}.md"
    if not path.is_file():
        msg = f"no hints for '{kind}'. Have: {', '.join(kinds)}. Use the kb-connect checklist"
        raise KeelError(msg)
    return path.read_text(encoding="utf-8")
