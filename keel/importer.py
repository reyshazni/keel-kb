"""keel import: move a Karpathy-style LLM wiki into a keel KB without silent loss."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from keel.frontmatter import Meta, as_list, parse_frontmatter
from keel.ingest import manifest_add, sha256
from keel.kb import Kb, today
from keel.text import slugify

PAGE_SKIP_DIRS = frozenset({"raw", ".obsidian", ".git", ".trash", "node_modules"})
HISTORY = frozenset({"index.md", "log.md"})
TYPE_MAP = {
    "entity": "reference",
    "concept": "reference",
    "reference": "reference",
    "source": "note",
    "synthesis": "note",
    "note": "note",
    "decision": "decision",
    "adr": "decision",
    "runbook": "sop",
    "sop": "sop",
    "faq": "faq",
    "guide": "guide",
    "policy": "policy",
}
STATUSES = frozenset({"draft", "active", "deprecated", "superseded", "archived"})
KEPT = frozenset({"title", "summary", "type", "status", "aliases", "sources", "related"})
WIKILINK = re.compile(r"(!?)\[\[([^\]|#]+)(#[^\]|]*)?(?:\|([^\]]+))?\]\]")
CLAIM_TAG = re.compile(r"\(conf [0-9.]+, src: ([^,()]+), (\d{4}-\d{2}-\d{2})\)")
URL = re.compile(r"^https?://")
MAX_REPORT_ROWS = 40


@dataclass
class Page:
    source: Path
    doc_id: str
    domain: str
    meta: Meta
    body: str
    blocked: list[str] = field(default_factory=list)


@dataclass
class Plan:
    pages: list[Page] = field(default_factory=list)
    raw_files: list[Path] = field(default_factory=list)
    history: list[Path] = field(default_factory=list)
    unresolved_links: dict[str, set[str]] = field(default_factory=dict)
    unresolved_sources: dict[str, set[str]] = field(default_factory=dict)
    anchors_dropped: int = 0
    outside: list[Path] = field(default_factory=list)
    blocked_raw: dict[Path, list[str]] = field(default_factory=dict)

    def report(self) -> list[str]:
        blocked = [p for p in self.pages if p.blocked]
        lines = [
            f"pages: {len(self.pages)}, raw files: {len(self.raw_files)}",
            f"history files kept in raw/import: {len(self.history)}",
            f"blocked by PII or secrets: {len(blocked)} pages, {len(self.blocked_raw)} raw files",
            f"symlinks or files outside the wiki, skipped: {len(self.outside)}",
            f"links with no target: {sum(len(v) for v in self.unresolved_links.values())}",
            f"sources keel cannot pin: {sum(len(v) for v in self.unresolved_sources.values())}",
            f"[[page#section]] anchors dropped: {self.anchors_dropped}",
        ]
        lines += [f"BLOCKED {p.doc_id}: {', '.join(p.blocked)}" for p in blocked[:MAX_REPORT_ROWS]]
        raw = sorted(self.blocked_raw.items())[:MAX_REPORT_ROWS]
        lines += [f"BLOCKED raw {path.name}: {', '.join(labels)}" for path, labels in raw]
        lines += [f"SKIPPED {path}" for path in self.outside[:MAX_REPORT_ROWS]]
        for kind, items in (("LINK", self.unresolved_links), ("SOURCE", self.unresolved_sources)):
            for doc_id, targets in sorted(items.items())[:MAX_REPORT_ROWS]:
                lines.append(f"{kind} {doc_id}: {', '.join(sorted(targets))}")
        return lines


def _layout(wiki: Path) -> tuple[Path, Path]:
    """Return (pages folder, raw folder): a wiki/ subfolder when there is one, else the root."""
    pages = wiki / "wiki" if (wiki / "wiki").is_dir() else wiki
    raw = wiki / "raw" if (wiki / "raw").is_dir() else pages / "raw"
    return pages, raw


def _is_page(path: Path, pages: Path) -> bool:
    rel = path.relative_to(pages)
    hidden = any(part.startswith(".") for part in rel.parts)
    return (
        not hidden and not PAGE_SKIP_DIRS & set(rel.parts) and not path.name.startswith("_template")
    )


def _git_out(folder: Path, *args: str) -> str:
    git = shutil.which("git")
    if git is None:
        return ""
    # The folder may come from an untrusted wiki: never run its fsmonitor or hooks.
    safe = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]
    out = subprocess.run(
        [git, *safe, "-C", str(folder), *args], capture_output=True, text=True, check=False
    )
    return out.stdout.strip() if out.returncode == 0 else ""


def _repo_source(target: str, wiki: Path) -> str | None:
    """Pin a path inside a local git clone as repo:<remote>@<sha>:<path>, or None."""
    for base in (wiki, wiki.parent):
        path = (base / target).resolve()
        if not path.exists():
            continue
        folder = path if path.is_dir() else path.parent
        top = _git_out(folder, "rev-parse", "--show-toplevel")
        sha = _git_out(folder, "rev-parse", "HEAD")
        remote = _git_out(folder, "remote", "get-url", "origin")
        if top and sha and remote:
            return f"repo:{remote}@{sha}:{path.relative_to(Path(top).resolve()).as_posix()}"
    return None


class Importer:
    def __init__(self, kb: Kb, wiki: Path, owner: str, classification: str) -> None:
        self.kb, self.wiki, self.owner, self.classification = (
            kb,
            wiki.resolve(),
            owner,
            classification,
        )
        self.pages_dir, self.raw_dir = _layout(self.wiki)
        self.plan = Plan()
        self.ids: dict[str, str] = {}

    def raw_target(self, source: Path) -> Path:
        return self.kb.raw / "import" / slugify(self.wiki.name) / source.relative_to(self.raw_dir)

    def _inside(self, path: Path) -> bool:
        """Refuse symlinks and paths that leave the wiki, so no outside file enters the KB."""
        if path.is_symlink() or not path.resolve().is_relative_to(self.wiki):
            self.plan.outside.append(path)
            return False
        return True

    def _scan_raw(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return
        labels = [f.label for f in self.kb.pii.scan(text) if f.action == "block"]
        if labels:
            self.plan.blocked_raw[path] = labels

    def build_plan(self) -> Plan:
        paths = [
            p
            for p in sorted(self.pages_dir.rglob("*.md"))
            if _is_page(p, self.pages_dir) and self._inside(p)
        ]
        self.plan.history = [p for p in paths if p.parent == self.pages_dir and p.name in HISTORY]
        pages = [p for p in paths if p not in self.plan.history]
        self.ids = {p.stem.lower(): slugify(p.stem) for p in pages}
        if self.raw_dir.is_dir():
            self.plan.raw_files = [
                p
                for p in sorted(self.raw_dir.rglob("*"))
                if p.is_file() and not p.name.startswith(".") and self._inside(p)
            ]
            for path in self.plan.raw_files:
                self._scan_raw(path)
        self.plan.pages = [self._page(p) for p in pages]
        return self.plan

    def _source(self, value: str, doc_id: str) -> str | None:
        value = value.strip().strip("[]")
        if URL.match(value):
            return value
        candidate = (self.wiki / value).resolve()
        if candidate.is_file() and candidate.is_relative_to(self.raw_dir.resolve()):
            return self.kb.rel(self.raw_target(candidate))
        pinned = _repo_source(value, self.wiki)
        if pinned:
            return pinned
        self.plan.unresolved_sources.setdefault(doc_id, set()).add(value)
        return None

    def _links(self, body: str, page: Path, doc_id: str) -> str:
        def replace(match: re.Match[str]) -> str:
            embed, target, anchor, alias = match.groups()
            if anchor:
                self.plan.anchors_dropped += 1
            stem = Path(target.strip()).stem.lower()
            if embed:
                found = (
                    next(self.raw_dir.rglob(Path(target).name), None)
                    if self.raw_dir.is_dir()
                    else None
                )
                if found is None:
                    self.plan.unresolved_links.setdefault(doc_id, set()).add(target)
                    return match.group(0)
                image = _relative(self.raw_target(found), self._dest(page))
                return f"![{alias or found.name}]({image})"
            if stem not in self.ids:
                self.plan.unresolved_links.setdefault(doc_id, set()).add(target)
                return alias or target
            link = f"[[{self.ids[stem]}]]"
            return f"{alias} {link}" if alias else link

        return WIKILINK.sub(replace, body)

    def _claims(self, body: str, sources: list[str], doc_id: str) -> str:
        """Turn (conf 0.9, src: X, date) claim tags into footnotes, keeping the date."""
        notes: dict[str, str] = {}
        last: str | None = None

        def replace(match: re.Match[str]) -> str:
            nonlocal last
            value, date = match.group(1).strip(), match.group(2)
            mapped = last if value == "same" else self._source(value, doc_id)
            last = mapped
            if mapped is None:
                return f"(source: {value}, {date})"
            if mapped not in sources:
                sources.append(mapped)
            label = notes.setdefault(mapped, f"s{len(notes) + 1}")
            return f"[^{label}] ({date})"

        body = CLAIM_TAG.sub(replace, body)
        if notes:
            body += "\n\n" + "\n".join(f"[^{label}]: {src}" for src, label in notes.items()) + "\n"
        return body

    def _dest(self, page: Path) -> Path:
        domain = (
            slugify(page.relative_to(self.pages_dir).parts[0])
            if page.parent != self.pages_dir
            else "general"
        )
        return self.kb.kb / "docs" / domain / f"{slugify(page.stem)}.md"

    def _page(self, path: Path) -> Page:
        text = path.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
        meta, body, _ = parse_frontmatter(text[text.find("---") :] if "---" in text[:200] else text)
        doc_id = slugify(path.stem)
        dest = self._dest(path)
        raw_sources = as_list(meta.get("sources"))
        mapped = {v: self._source(v, doc_id) for v in raw_sources}
        sources = [m for m in mapped.values() if m]
        unpinned = [v for v, m in mapped.items() if m is None]
        body = self._claims(self._links(body, path, doc_id), sources, doc_id)
        kind = str(meta.get("type", "")).lower()
        status = str(meta.get("status", ""))
        new: Meta = {
            "id": doc_id,
            "title": str(meta.get("title") or path.stem),
            "summary": str(meta.get("summary") or _first_sentence(body) or path.stem),
            "type": TYPE_MAP.get(kind, "note"),
            "domain": dest.parent.name,
            "owner": self.owner,
            "status": status if status in STATUSES else ("active" if sources else "draft"),
            "classification": self.classification,
            "sources": sources,
            "last_reviewed": today().isoformat(),
            "review_by": self.kb.review_by().isoformat(),
            "aliases": as_list(meta.get("aliases")),
        }
        if unpinned:
            new["x_unresolved_sources"] = unpinned
        related = [
            self.ids[t.strip("[] ").lower()]
            for t in as_list(meta.get("related"))
            if t.strip("[] ").lower() in self.ids
        ]
        if related:
            new["related"] = related
        for key, value in meta.items():
            if key not in KEPT and key not in new:
                new[f"x_{slugify(key).replace('-', '_')}"] = (
                    ", ".join(value) if isinstance(value, list) else value
                )
        blocked = [f.label for f in self.kb.pii.scan(text) if f.action == "block"]
        return Page(path, doc_id, dest.parent.name, new, self.kb.pii.mask(body), blocked)

    def apply(self, *, skip_blocked: bool) -> list[str]:
        """Write raw files, history, and pages; never overwrite a doc that differs."""
        blocked = [p for p in self.plan.pages if p.blocked]
        if (blocked or self.plan.blocked_raw) and not skip_blocked:
            raw = len(self.plan.blocked_raw)
            msg = f"refused: {len(blocked)} pages and {raw} raw files hold secrets or PII. "
            return [msg + "Fix them or use --skip-blocked"]
        written, skipped, kept = 0, [], []
        raw_ok = [p for p in self.plan.raw_files if p not in self.plan.blocked_raw]
        for source in [*raw_ok, *self.plan.history]:
            target = (
                self.raw_target(source)
                if source in self.plan.raw_files
                else self.kb.raw / "import" / slugify(self.wiki.name) / source.name
            )
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                manifest_add(self.kb, target, f"import:{self.wiki.name}", self.classification)
            elif sha256(target) != sha256(source):
                kept.append(self.kb.rel(target))
        for page in (p for p in self.plan.pages if not p.blocked):
            dest = self.kb.kb / "docs" / page.domain / f"{page.doc_id}.md"
            text = _render(page.meta, page.body)
            if dest.exists() and dest.read_text(encoding="utf-8") != text:
                skipped.append(page.doc_id)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            written += 1
        raw, history = len(self.plan.raw_files), len(self.plan.history)
        lines = [f"wrote {written} docs, {raw} raw files, {history} history files"]
        if skipped:
            lines.append(
                f"kept {len(skipped)} existing docs that differ: "
                + ", ".join(skipped[:MAX_REPORT_ROWS])
            )
        if kept:
            lines.append(
                f"kept {len(kept)} raw/ files that differ from the wiki's, because raw/ never "
                "changes: " + ", ".join(kept[:MAX_REPORT_ROWS])
            )
        return [*lines, "Next: keel index && keel lint"]


def _relative(target: Path, doc: Path) -> str:
    return os.path.relpath(target, doc.parent)


def _first_sentence(body: str) -> str:
    for line in body.splitlines():
        text = line.strip()
        if text and not text.startswith(("#", "|", "-", "*", ">", "!", "`", "[^")):
            return re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0][:200]
    return ""


def _render(meta: Meta, body: str) -> str:
    def value(v: str | list[str]) -> str:
        if isinstance(v, list):
            return "[" + ", ".join(v) + "]"
        text = str(v).replace("\n", " ")
        return f'"{text}"' if ":" in text or text.startswith(("[", "#")) else text

    lines = [f"{key}: {value(v)}" for key, v in meta.items()]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + body.strip() + "\n"
