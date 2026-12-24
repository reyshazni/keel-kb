"""A KB folder's life cycle: keel init makes it, keel upgrade keeps keel's files current."""

import difflib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from keel import __version__
from keel.agents import AGENTS, agents_named
from keel.errors import KeelError
from keel.kb import (
    CONFIG,
    MODES,
    PACKAGE,
    Kb,
    check_agents,
    plain_value,
    today,
    user_name,
)
from keel.own.safeio import read_text, write_text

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
    "raw/.gitkeep",
    "inbox/.gitkeep",
    "kb/docs/.gitkeep",
)
# Written once and owned by the user from then on; keel upgrade writes one only when it is missing.
WRITE_ONCE = ("README.md", "AGENTS.local.md")
# Files keel init keeps when they exist; keel init reports each one it kept.
KEEPS = (*WRITE_ONCE, "kb/glossary.md")
# Files where keel adds its lines and keeps the user's.
MERGED_FILES = (".gitignore", ".gitattributes")
# keel's hook command ends with this. A user's hook may come before it.
GUARD_HOOK = "hook pre-tool"
# A whole line that starts with one of these marks a Markdown, TOML, or YAML file keel generated.
KEEL_MARKER = re.compile(r"^(?:<!-- |# )Managed by keel\.", re.MULTILINE)


@dataclass(frozen=True)
class Change:
    path: str
    old: str
    new: str
    backup: bool = False
    empty: bool = False  # an empty new text empties the file and keeps it, a link included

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
    for agent in agents_named(agents):
        for rel, asset in agent.files.items():
            files[rel] = (ASSETS / asset).read_text(encoding="utf-8")
        if agent.skills_dir:
            for name, text in skills.items():
                files[f"{agent.skills_dir}/{name}/SKILL.md"] = text
    if mode == "git":
        workflow = (ASSETS / "workflow.yml").read_text(encoding="utf-8")
        files[WORKFLOW] = workflow.replace("{{version_range}}", version_range())
    return files


def pending_changes(home: Path, mode: str, agents: tuple[str, ...] = AGENTS) -> list[Change]:
    """Return managed files that differ, and keel's files for agents or CI no longer configured."""
    return file_changes(home, managed_files(mode, agents), set(managed_files("git")))


def file_changes(home: Path, files: dict[str, str], known: set[str]) -> list[Change]:
    """Return the files that differ, and each other known path that still holds a file of keel's."""
    changes = []
    for rel, new in files.items():
        old = _read(home / rel)
        if old != new:
            changes.append(Change(rel, old, new))
    for rel in sorted(known - files.keys()):
        old = _read(home / rel)
        if keel_wrote(old):
            changes.append(Change(rel, old, ""))
    return changes


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""


def _write(home: Path, rel: str, text: str) -> None:
    write_text(home / rel, text)


def keel_wrote(text: str) -> bool:
    """Tell a file keel generated from one a person or another tool wrote."""
    return (
        KEEL_MARKER.search(text) is not None
        or text.startswith("---\nname: kb-")
        or _has_guard_hook(text)
    )


def _has_guard_hook(text: str) -> bool:
    """Tell whether text is JSON that holds keel's guard hook."""
    try:
        data = json.loads(text)
    except ValueError:
        return False
    return bool(guard_commands(data))


def guard_commands(tree: object) -> list[str]:
    """Return the commands in a settings tree that run keel's guard hook, in file order."""
    found = []
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            command = node.get("command")
            if isinstance(command, str) and command.endswith(GUARD_HOOK):
                found.append(command)
            stack.extend(reversed(node.values()))
        elif isinstance(node, list):
            stack.extend(reversed(node))
    return found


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
    """Return each file that keel would write or delete, and do it unless check."""
    changes = pending_changes(kb.home, kb.config.mode, kb.config.agents)
    refuse_foreign(kb.home, foreign_paths(changes))
    # A README.md or AGENTS.local.md the user deleted comes back as keel's starter.
    changes += merged_changes(kb.home) + _starter_changes(kb.home)
    if not check:
        apply_changes(kb.home, changes)
    return changes


def apply_changes(home: Path, changes: list[Change]) -> None:
    """Write each changed file under home, and delete each one whose new text is empty."""
    for change in changes:
        if change.new or change.empty:
            _write(home, change.path, change.new)
        else:
            _remove(home, change.path)


def outside_link(root: Path, rel: str) -> Path | None:
    """Return where root/rel points when it is a link that leaves root, else None."""
    path = root / rel
    target = path.resolve()
    if path.is_symlink() and not target.is_relative_to(root.resolve()):
        return target
    return None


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
    changes = _starter_changes(target) + merged_changes(target)
    apply_changes(target, changes)
    written += [change.path for change in changes]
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


def kept_files(target: Path) -> list[str]:
    """Return the files keel init will keep instead of writing its own, because they exist."""
    return [rel for rel in KEEPS if (target / rel).is_file()]


def set_publish(target: Path, publish: str) -> None:
    """Write the chosen publish value into a new KB's keel.yaml."""
    path = target / CONFIG
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("\npublish: pr\n", f"\npublish: {publish}\n", 1), encoding="utf-8")


def replace_starters(target: Path, rels: tuple[str, ...]) -> list[str]:
    """Write keel's starter over each of these README.md or AGENTS.local.md files."""
    changes = _starter_changes(target, rels)
    apply_changes(target, changes)
    return [change.path for change in changes]


def _starter_changes(target: Path, replace: tuple[str, ...] = ()) -> list[Change]:
    """Return the files the user owns once written: missing ones, and the ones to replace."""
    values = {"name": Kb.load(target).config.name}
    return [
        Change(rel, _read(target / rel), _fill((ASSETS / rel).read_text(encoding="utf-8"), values))
        for rel in WRITE_ONCE
        if rel in replace or not (target / rel).exists()
    ]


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


def merged_changes(target: Path) -> list[Change]:
    """Return .gitignore and .gitattributes with keel's lines merged in, when that changes them."""
    changes = [_merge_lines(target, name) for name in MERGED_FILES]
    return [change for change in changes if change.new != change.old]


def _merge_lines(target: Path, name: str) -> Change:
    """Add keel's lines that an existing file lacks, and replace keel's own older lines."""
    # Bytes that are not UTF-8 pass through unchanged, and a CRLF file stays CRLF.
    have = read_text(target / name)
    template = (ASSETS / name.removeprefix(".")).read_text(encoding="utf-8").splitlines()
    lines = _anchored(target, template)
    now = dict(zip(template, lines, strict=True))
    old = {line: now[new] for line, new in _OLD_LINES.items() if new in now}
    kept = "".join(_replaced(line, old) for line in have.splitlines(keepends=True))
    present = set(kept.splitlines())
    missing = [line for line in lines if line.strip() and line not in present]
    return Change(name, have, _append_lines(kept, missing) if missing else kept)


# Lines keel 1.1.0 and older wrote, unanchored so data/ hid kb/docs/data/, and their new form.
_OLD_LINES = {
    "# Rebuilt by keel index, never committed.": (
        "# Rebuilt by keel index, never committed. The leading / keeps kb/docs/data/ committed."
    ),
    "data/": "/data/",
    ".index/": "/.index/",
    "inbox/*.md": "/inbox/*.md",
    "inbox/.docling/": "/inbox/.docling/",
}


def _replaced(line: str, new: dict[str, str]) -> str:
    """Return a line of the user's file, with keel's own old line swapped for its new form."""
    body = line.rstrip("\r\n")
    return line.replace(body, new[body], 1) if body in new else line


def _anchored(target: Path, lines: list[str]) -> list[str]:
    """Return the template lines, with /data/ and the like below kb_root when it is not the KB."""
    root = Kb.load(target).config.kb_root.strip("/") if (target / CONFIG).exists() else "."
    if root in {"", "."}:
        return lines
    return [re.sub(r"^(!?)/", rf"\1/{root}/", line) for line in lines]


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
    starters = {
        "kb/glossary.md": _fill((ASSETS / "glossary.md").read_text(encoding="utf-8"), values),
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
