"""keel import: move a Karpathy-style LLM wiki into a keel KB without silent loss."""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path

from keel.frontmatter import Meta, as_list, inline_list, parse_frontmatter, unread_lines
from keel.graph import RELATIONS
from keel.ingest import check_domain, copy_new, manifest_add, sha256, upgrade_manifest
from keel.kb import STATUSES, Kb, today
from keel.pii import KEYCHAIN_HINT, Finding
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
KEPT = frozenset({"title", "summary", "type", "status", "aliases", "sources", *RELATIONS})
# In a table, the | of a link is written \|.
WIKILINK = re.compile(r"(!?)\[\[([^\]|#]+?)(#[^\]|]*?)?(?:\\?\|([^\]]+))?\]\]")
CLAIM_TAG = re.compile(r"\(conf [0-9.]+, src: ([^,()]+), (\d{4}-\d{2}-\d{2})\)")
URL = re.compile(r"^https?://")
_RULE = re.compile(r"^---[ \t]*$", re.MULTILINE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s")
MAX_REPORT_ROWS = 40


@dataclass(frozen=True)
class Blocked:
    """Why a page or raw file stays out: the rules that matched, and the path to allow."""

    rel: str
    labels: list[str]
    secret: bool


@dataclass(frozen=True)
class Page:
    source: Path
    doc_id: str
    domain: str
    meta: Meta
    body: str
    blocked: Blocked | None


@dataclass(frozen=True)
class Sources:
    """A page's frontmatter sources: pinned for the KB, unpinned free text, and linked page ids."""

    pinned: list[str]
    unpinned: list[str]
    linked: list[str]


@dataclass
class Plan:
    pages: list[Page] = field(default_factory=list)
    raw_files: list[Path] = field(default_factory=list)
    history: list[Path] = field(default_factory=list)
    unresolved_links: dict[str, set[str]] = field(default_factory=dict)
    # Names that fit several pages, by doc id. keel links to the first page.
    ambiguous_links: dict[str, set[str]] = field(default_factory=dict)
    unresolved_sources: dict[str, set[str]] = field(default_factory=dict)
    anchors_dropped: int = 0
    outside: list[Path] = field(default_factory=list)
    # Files the wiki's own git ignores, such as private contracts: never copied.
    ignored: list[Path] = field(default_factory=list)
    blocked_raw: dict[Path, Blocked] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    page_sources: int = 0
    # (wiki page, id it wanted, id it got) when another page or KB doc holds that id.
    renamed: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def blocked_pages(self) -> list[Page]:
        return [p for p in self.pages if p.blocked]

    def report(self) -> list[str]:
        return [
            *(f"NOTE {note}" for note in self.notes),
            *self._counts(),
            *self._blocked_rows(),
            *(f"SKIPPED {path}" for path in self.outside[:MAX_REPORT_ROWS]),
            *(f"IGNORED {folder}" for folder in self.ignored_folders()[:MAX_REPORT_ROWS]),
            *(
                f"ID {page}: {wanted} is taken, the doc gets id {got}"
                for page, wanted, got in self.renamed[:MAX_REPORT_ROWS]
            ),
            *self._unresolved_rows(),
        ]

    def ignored_folders(self) -> list[str]:
        """Return the folders that hold ignored files, so the report stays short."""
        return sorted({str(path.parent) for path in self.ignored})

    def _counts(self) -> list[str]:
        unpinned = sum(len(v) for v in self.unresolved_sources.values())
        return [
            f"pages: {len(self.pages)}, raw files: {len(self.raw_files)}",
            f"history files kept in raw/import: {len(self.history)}",
            (
                f"blocked by PII or secrets: {len(self.blocked_pages)} pages,"
                f" {len(self.blocked_raw)} raw files"
            ),
            f"symlinks or files outside the wiki, skipped: {len(self.outside)}",
            (
                f"files the wiki's git ignores, skipped: {len(self.ignored)}"
                " (the wiki keeps them private. Copy one in only if the team may read it)"
            ),
            f"links with no target: {sum(len(v) for v in self.unresolved_links.values())}",
            f"links that fit several pages: {sum(len(v) for v in self.ambiguous_links.values())}",
            (
                f"sources keel cannot pin: {unpinned} (free text or missing files, kept in"
                " x_unresolved_sources. No action needed)"
            ),
            f"sources that named another page, moved to related: {self.page_sources}",
            f"[[page#section]] anchors dropped: {self.anchors_dropped}",
            f"ids taken by another page or KB doc, given a -2 suffix: {len(self.renamed)}",
            (
                f"domains, from the wiki's top folders: {', '.join(self.domains) or 'none'}"
                " (use --domain <name> to put every page in one domain)"
            ),
        ]

    def _blocked_rows(self) -> list[str]:
        rows = {p.doc_id: p.blocked for p in self.pages if p.blocked}
        rows |= {f"raw {b.rel}": b for b in self.blocked_raw.values()}
        lines = []
        for name, blocked in sorted(rows.items())[:MAX_REPORT_ROWS]:
            lines.append(f"BLOCKED {name}: {', '.join(blocked.labels)}")
            if blocked.secret:
                lines.append(f"  a real secret: remove it from the old wiki. {KEYCHAIN_HINT}")
            lines.append(f"  not a secret: add to masking.allow in keel.yaml: {blocked.rel}")
        return lines

    def _unresolved_rows(self) -> list[str]:
        return [
            f"{kind} {doc_id}: {', '.join(sorted(targets))}"
            for kind, items in (
                ("LINK", self.unresolved_links),
                ("AMBIGUOUS", self.ambiguous_links),
                ("SOURCE", self.unresolved_sources),
            )
            for doc_id, targets in sorted(items.items())[:MAX_REPORT_ROWS]
        ]


def _found(finding: Finding) -> str:
    return f"{finding.label} (line {', '.join(map(str, finding.lines))})"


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


@cache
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
        if not top:
            continue
        sha = _git_out(folder, "rev-parse", "HEAD")
        remote = _git_out(folder, "remote", "get-url", "origin")
        if sha and remote:
            return f"repo:{remote}@{sha}:{path.relative_to(Path(top).resolve()).as_posix()}"
    return None


class Importer:
    def __init__(
        self, kb: Kb, wiki: Path, owner: str, classification: str, domain: str | None = None
    ) -> None:
        self.kb = kb
        self.wiki = wiki.resolve()
        self.owner = owner
        self.classification = classification
        self.domain = check_domain(kb, domain) if domain is not None else None
        self.pages_dir, self.raw_dir = _layout(self.wiki)
        self.import_dir = kb.raw / "import" / slugify(self.wiki.name)
        self.plan = Plan()
        sibling = self.wiki.parent / "raw"
        if not self.raw_dir.is_dir() and sibling.is_dir():
            self.plan.notes.append(
                f"{sibling} sits next to this folder and is not imported. To bring the raw"
                f" sources too, pass the parent folder: keel import {self.wiki.parent}"
            )
        # The new id of each page by its path without .md, and the paths by file name alone.
        self.ids: dict[str, str] = {}
        self.paths_by_name: dict[str, list[str]] = {}
        self.page_ids: dict[Path, str] = {}

    @cached_property
    def _ignored(self) -> frozenset[Path]:
        """Files in the wiki that its git ignores, or none when the wiki is not a git repo."""
        out = _git_out(self.wiki, "ls-files", "-z", "--others", "--ignored", "--exclude-standard")
        return frozenset((self.wiki / rel).resolve() for rel in out.split("\0") if rel)

    def raw_target(self, source: Path) -> Path:
        return self.import_dir / source.relative_to(self.raw_dir)

    def _inside(self, path: Path) -> bool:
        """Refuse symlinks, paths that leave the wiki, and files the wiki's git ignores."""
        if path.resolve().is_relative_to(self.kb.home):
            return False
        if path.resolve() in self._ignored:
            self.plan.ignored.append(path.relative_to(self.wiki))
            return False
        if path.is_symlink() or not path.resolve().is_relative_to(self.wiki):
            self.plan.outside.append(path)
            return False
        return True

    def _pii_blocks(self, text: str, rel: str) -> Blocked | None:
        """Return the rules that block text at rel, or None when no rule does."""
        hits = [f for f in self.kb.pii_scan(text, rel) if f.action == "block"]
        return (
            Blocked(rel, [_found(f) for f in hits], any(f.secret for f in hits)) if hits else None
        )

    def _scan_raw(self, path: Path) -> None:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return
        if blocked := self._pii_blocks(text, self.kb.rel(self.raw_target(path))):
            self.plan.blocked_raw[path] = blocked

    def build_plan(self) -> Plan:
        paths = self._page_paths()
        self.plan.history = [p for p in paths if self._is_history(p)]
        pages = [p for p in paths if p not in self.plan.history]
        self._assign_ids(pages)
        self.plan.raw_files = self._raw_paths()
        for path in self.plan.raw_files:
            self._scan_raw(path)
        self.plan.pages = [self._page(p) for p in pages]
        self.plan.domains = sorted({p.domain for p in self.plan.pages})
        return self.plan

    def _is_history(self, path: Path) -> bool:
        """Tell the wiki's top index.md and log.md, which go to raw/import, not docs."""
        return path.parent == self.pages_dir and path.name in HISTORY

    def _page_paths(self) -> list[Path]:
        found = sorted(self.pages_dir.rglob("*.md"))
        return [p for p in found if _is_page(p, self.pages_dir) and self._inside(p)]

    def _raw_paths(self) -> list[Path]:
        if not self.raw_dir.is_dir():
            return []
        found = sorted(self.raw_dir.rglob("*"))
        return [p for p in found if p.is_file() and not p.name.startswith(".") and self._inside(p)]

    def _assign_ids(self, pages: list[Path]) -> None:
        """Give each page its wiki id if valid, else its file name, with -2 when that is taken."""
        existing = {doc_id: doc.path for doc_id, doc in self.kb.by_id().items()}
        claimed: set[str] = set()
        for page in pages:
            own = str(_read(page)[1].get("id", ""))
            wanted = own if own and slugify(own) == own else slugify(page.stem)
            doc_id, n = wanted, 2
            dest = self._dest(page, doc_id)
            while doc_id in claimed or existing.get(doc_id, dest) != dest:
                doc_id, n = f"{wanted}-{n}", n + 1
                dest = self._dest(page, doc_id)
            if doc_id != wanted:
                self.plan.renamed.append((page.relative_to(self.wiki).as_posix(), wanted, doc_id))
            claimed.add(doc_id)
            self.page_ids[page] = doc_id
            path = page.relative_to(self.pages_dir).with_suffix("").as_posix().lower()
            self.ids[path] = doc_id
            self.paths_by_name.setdefault(page.stem.lower(), []).append(path)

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
            if embed:
                return self._embed(match, page, doc_id)
            linked = self._id(target, doc_id)
            if linked is None:
                return alias or target
            return f"{alias} [[{linked}]]" if alias else f"[[{linked}]]"

        return WIKILINK.sub(replace, body)

    def _embed(self, match: re.Match[str], page: Path, doc_id: str) -> str:
        """Turn ![[file]] into a markdown image of the file's copy in raw/import."""
        _, target, _, alias = match.groups()
        found = next(self.raw_dir.rglob(Path(target).name), None) if self.raw_dir.is_dir() else None
        if found is None:
            self.plan.unresolved_links.setdefault(doc_id, set()).add(target)
            return match.group(0)
        image = os.path.relpath(self.raw_target(found), self._dest(page, doc_id).parent)
        return f"![{alias or found.name}]({image})"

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

    def _dest(self, page: Path, doc_id: str) -> Path:
        domain = self.domain or (
            slugify(page.relative_to(self.pages_dir).parts[0])
            if page.parent != self.pages_dir
            else "general"
        )
        return self.kb.kb / "docs" / domain / f"{doc_id}.md"

    def _page(self, path: Path) -> Page:
        """Turn one wiki page into a KB doc: sources, body, frontmatter, then the PII scan."""
        text, meta, body = _read(path)
        doc_id = self.page_ids[path]
        dest = self._dest(path, doc_id)
        sources = self._sources(meta, doc_id)
        body = self._claims(self._links(body, path, doc_id), sources.pinned, doc_id)
        new = self._frontmatter(meta, path, dest, body, sources.pinned)
        if sources.unpinned:
            new["x_unresolved_sources"] = sources.unpinned
        if meta and (unread := unread_lines(text.lstrip())):
            new["x_unread_frontmatter"] = unread
        new.update(self._relations(meta, sources.linked, doc_id))
        _keep_unknown_fields(meta, new)
        rel = self.kb.rel(dest)
        masked, body = self._masked(new, rel), self.kb.pii_mask(body, rel)
        return Page(path, doc_id, dest.parent.name, masked, body, self._pii_blocks(text, rel))

    def _sources(self, meta: Meta, doc_id: str) -> Sources:
        """Pin each frontmatter source; one that names a [[page]] becomes a related id instead."""
        items = as_list(meta.get("sources"))
        pages = [i for i in items if WIKILINK.search(i)]
        names = [m.group(2) for item in pages for m in WIKILINK.finditer(item)]
        linked = [i for name in names if (i := self._id(name, doc_id))]
        self.plan.page_sources += len(linked)
        mapped = {v: self._source(v, doc_id) for v in items if v not in pages}
        pinned = list(filter(None, mapped.values()))
        unpinned = [v for v, m in mapped.items() if m is None]
        return Sources(pinned, unpinned, linked)

    def _frontmatter(
        self, meta: Meta, path: Path, dest: Path, body: str, sources: list[str]
    ) -> Meta:
        """Return the keel fields, taking title, summary, type, and status from the wiki page."""
        status = str(meta.get("status", ""))
        return {
            "id": dest.stem,
            "title": str(meta.get("title") or path.stem),
            "summary": str(meta.get("summary") or _first_sentence(body) or path.stem),
            "type": TYPE_MAP.get(str(meta.get("type", "")).lower(), "note"),
            "domain": dest.parent.name,
            "owner": self.owner,
            "status": status if status in STATUSES else ("active" if sources else "draft"),
            "classification": self.classification,
            "sources": sources,
            "last_reviewed": today().isoformat(),
            "review_by": self.kb.review_by().isoformat(),
            "aliases": as_list(meta.get("aliases")),
        }

    def _relations(self, meta: Meta, linked: list[str], doc_id: str) -> Meta:
        """Map each relation's page names to new ids; superseded_by holds one id, not a list."""
        relations: Meta = {}
        for key in RELATIONS:
            mapped = {t: self._id(t, doc_id) for t in as_list(meta.get(key))}
            if missing := [t for t, i in mapped.items() if i is None]:
                relations[f"x_unresolved_{key}"] = missing
            found = list(filter(None, mapped.values()))
            ids = list(dict.fromkeys(found + (linked if key == "related" else [])))
            if ids:
                relations[key] = ids[0] if key == "superseded_by" else ids
        return relations

    def _masked(self, meta: Meta, rel: str) -> Meta:
        mask = self.kb.pii_mask
        return {
            k: [mask(i, rel) for i in v] if isinstance(v, list) else mask(v, rel)
            for k, v in meta.items()
        }

    def _id(self, value: str, doc_id: str) -> str | None:
        """Return the new id for a page path, name, or [[link]]; doc_id reports a miss or a tie."""
        link = WIKILINK.search(value)
        name = (link.group(2) if link else value).strip("[] ")
        path = name.lower().removesuffix(".md")
        found = [self.ids[p] for p in self._fitting(path)]
        if not found:
            self.plan.unresolved_links.setdefault(doc_id, set()).add(name)
            return None
        if len(found) > 1:
            tie = f"{name} ({' or '.join(found)}, linked to {found[0]})"
            self.plan.ambiguous_links.setdefault(doc_id, set()).add(tie)
        return found[0]

    def _fitting(self, path: str) -> list[str]:
        """Return the pages a link path fits, by whole path, then part of it, then name."""
        if path in self.ids:
            return [path]
        same_name = self.paths_by_name.get(path.rpartition("/")[2], [])
        if below := [p for p in same_name if p.endswith(f"/{path}")]:
            return below
        # The link starts above the wiki, or with ../. A page at the top fits every such link.
        above = [p for p in same_name if "/" in p and path.endswith(f"/{p}")]
        return [max(above, key=len)] if above else same_name

    def apply(self, *, skip_blocked: bool) -> list[str]:
        """Write raw files, history, and pages; never overwrite a doc that differs."""
        pages = len(self.plan.blocked_pages)
        if (pages or self.plan.blocked_raw) and not skip_blocked:
            raw = len(self.plan.blocked_raw)
            msg = f"refused: {pages} pages and {raw} raw files hold secrets or PII. "
            return [msg + "Fix them or use --skip-blocked"]
        # Before raw/ changes, so it never holds a file the manifest lacks.
        upgrade_manifest(self.kb)
        raw_ok = [p for p in self.plan.raw_files if p not in self.plan.blocked_raw]
        raw, kept_raw = self._copy({p: self.raw_target(p) for p in raw_ok})
        history, kept = self._copy({p: self.import_dir / p.name for p in self.plan.history})
        written, skipped = self._write_pages()
        return [
            f"wrote {written} docs, {raw} raw files, {history} history files",
            *_kept_lines(skipped, kept_raw + kept),
            "Next: keel index && keel lint",
        ]

    def _copy(self, targets: dict[Path, Path]) -> tuple[int, list[str]]:
        """Copy files into raw/import; return the count, and those already there that differ."""
        copied, kept = 0, []
        for source, target in targets.items():
            if copy_new(source, target):
                manifest_add(self.kb, target, f"import:{self.wiki.name}", self.classification)
                copied += 1
            elif sha256(target) != sha256(source):
                kept.append(self.kb.rel(target))
        return copied, kept

    def _write_pages(self) -> tuple[int, list[str]]:
        """Write each page that is not blocked; return the count and the ids of docs that differ."""
        written, skipped = 0, []
        for page in (p for p in self.plan.pages if not p.blocked):
            dest = self._dest(page.source, page.doc_id)
            text = _render(page.meta, page.body)
            if dest.exists() and dest.read_text(encoding="utf-8") != text:
                skipped.append(page.doc_id)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            written += 1
        return written, skipped


def _kept_lines(skipped: list[str], kept: list[str]) -> list[str]:
    """Say which docs and raw/ files stay as they are because they differ from the wiki's."""
    lines = []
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
    return lines


def _keep_unknown_fields(meta: Meta, new: Meta) -> None:
    """Keep each wiki field keel does not know as x_<name>, so nothing is lost."""
    for key, value in meta.items():
        if key not in KEPT and key not in new:
            new[f"x_{slugify(key).replace('-', '_')}"] = (
                ", ".join(value) if isinstance(value, list) else value
            )


def _read(path: Path) -> tuple[str, Meta, str]:
    """Return a wiki page's text, frontmatter, and body; text above the frontmatter stays."""
    text = path.read_text(encoding="utf-8", errors="replace").lstrip("﻿")
    rule = _RULE.search(text[:200])
    start = rule.start() if rule else 0
    above, below = text[:start], text[start:]
    meta, body, _ = parse_frontmatter(below)
    # Below other text, a block with a line keel cannot read or no field it knows is prose.
    known = meta.keys() & {"id", *KEPT} and not unread_lines(below)
    if not meta or (above.strip() and not known):
        return text, {}, text
    return text, meta, above + body


def _first_sentence(body: str) -> str:
    for line in body.splitlines():
        text = line.strip()
        if text and not text.startswith(("#", "|", "-", "*", ">", "!", "`", "[^")):
            return _SENTENCE_END.split(text, maxsplit=1)[0][:200]
    return ""


def _render(meta: Meta, body: str) -> str:
    def value(v: str | list[str]) -> str:
        if isinstance(v, list):
            return inline_list(v)
        text = str(v).replace("\n", " ")
        return f'"{text}"' if ":" in text or text.startswith(("[", "#")) else text

    lines = [f"{key}: {value(v)}" for key, v in meta.items()]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + body.strip() + "\n"
