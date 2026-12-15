"""KB checks: frontmatter, references, links, metrics, connectors, raw immutability, and PII."""

import contextlib
import csv
import datetime as dt
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

from keel.connectors import connector_problems, is_connector
from keel.frontmatter import Meta
from keel.graph import RELATIONS, WIKILINK
from keel.ingest import sha256
from keel.kb import CLASSIFICATIONS, DATE, EXTERNAL_SOURCE, PINNED_REPO, Doc, Kb, today
from keel.metrics import ENGINES, metric_query
from keel.pii import KEYCHAIN_HINT, Level
from keel.text import conflict_marker_lines

TYPES = frozenset(
    {
        "note",
        "metric",
        "sop",
        "policy",
        "guide",
        "faq",
        "reference",
        "decision",
        "source",
        "data-dictionary",
    }
)
STATUSES = frozenset({"draft", "active", "deprecated", "superseded", "archived"})
CLASSES = frozenset(CLASSIFICATIONS)
# mode local keeps the fields a note needs to be found and trusted, mode git adds team governance.
REQUIRED_LOCAL = ("id", "title", "summary", "type", "status")
REQUIRED = (
    "id",
    "title",
    "summary",
    "type",
    "domain",
    "owner",
    "status",
    "classification",
    "sources",
    "last_reviewed",
    "review_by",
)
MAX_WORDS = 1500
MAX_INDEX_BYTES = 25 * 1024
MD_LINK = re.compile(r"\]\(([^)#]+\.md)(?:#[^)]*)?\)")
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TODO = re.compile(r"\bTODO\b")
FOOTNOTE_DEF = re.compile(r"^\[\^([^\]]+)\]:[ \t]*(.+?)[ \t]*$", re.MULTILINE)
FOOTNOTE_REF = re.compile(r"\[\^([^\]]+)\](?!:)")
CODE_BLOCK = re.compile(r"^```[^\n]*\n(.*?)^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
RAW_SKIP = frozenset({"MANIFEST.csv", ".gitkeep"})

Issue = tuple[Level, str]


@dataclass
class Findings:
    docs: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, where: str, issues: Iterator[Issue]) -> None:
        for level, message in issues:
            (self.errors if level == "error" else self.warnings).append(f"{where}: {message}")


def missing_fields(meta: Meta, mode: str) -> list[str]:
    required = REQUIRED if mode == "git" else REQUIRED_LOCAL
    return [
        k for k in required if k not in meta or meta[k] == "" or (k != "sources" and meta[k] == [])
    ]


def lint(kb: Kb) -> Findings:
    findings = Findings()
    docs = kb.docs(include_archive=True)
    findings.docs = len(docs)
    ids = {d.id for d in docs}
    last_seen: dict[str, str] = {}
    for doc in docs:
        where = kb.rel(doc.path)
        if not doc.meta:
            findings.errors.append(f"{where}: missing frontmatter")
            continue
        findings.add(where, _check_doc(kb, doc, ids, last_seen.get(doc.id)))
        if doc.id:
            last_seen[doc.id] = where
    captured = [p for folder in ("chat", "cmd") for p in (kb.raw / folder).rglob("*.md")]
    for path in captured:
        text = path.read_text(encoding="utf-8", errors="replace")
        findings.add(kb.rel(path), _check_pii(kb, text, kb.rel(path), fixable=False))
    findings.add("raw", _check_raw(kb))
    findings.add("index", _check_index_size(kb))
    return findings


def _check_doc(kb: Kb, doc: Doc, ids: set[str], duplicate_of: str | None) -> Iterator[Issue]:
    yield from (("error", f"missing '{k}'") for k in missing_fields(doc.meta, kb.config.mode))
    yield from _check_fields(kb, doc, duplicate_of)
    if is_connector(doc.meta):
        errors, warnings = connector_problems(doc.meta, doc.body)
        yield from (("error", e) for e in errors)
        yield from (("warn", w) for w in warnings)
    if doc.type == "metric":
        yield from _check_metric(doc)
    yield from _check_dates(doc)
    yield from _check_references(kb, doc, ids)
    yield from _check_footnotes(doc)
    yield from _check_conflict_markers(doc)
    if doc.status == "active" and doc.items("contradicts"):
        others = ", ".join(doc.items("contradicts"))
        yield (
            "warn",
            f"open conflict with {others}: ask the owner, then set superseded_by or drop it",
        )
    if doc.status == "active" and doc.type == "sop":
        yield from _check_verbatim(kb, doc)
    if doc.status == "active" and TODO.search(doc.text):
        yield "error", "active doc still contains TODO (fill it or set status: draft)"
    words = len(doc.body.split())
    if words > MAX_WORDS:
        yield "warn", f"{words} words, split into atomic docs (target < 800)"
    yield from _check_pii(kb, doc.text, kb.rel(doc.path))


def _check_fields(kb: Kb, doc: Doc, duplicate_of: str | None) -> Iterator[Issue]:
    if doc.id and not KEBAB.match(doc.id):
        yield "error", f"id '{doc.id}' must be lowercase-kebab"
    named = doc.path.resolve() == kb.glossary_path.resolve() or doc.path.stem == doc.id
    if doc.id and not named:
        yield (
            "warn",
            f"file name differs from id: rename to {doc.id}.md so [[{doc.id}]] opens in Obsidian",
        )
    if doc.id and duplicate_of:
        yield "error", f"duplicate id '{doc.id}' (also {duplicate_of})"
    domains, domain = kb.config.domains, doc.field("domain")
    # The glossary serves every domain, so the domain list does not apply to it.
    if domains and domain and domain not in domains and doc.path != kb.glossary_path:
        yield "error", f"domain '{domain}' not in keel.yaml domains {list(domains)}"
    if doc.type and doc.type not in TYPES:
        yield "error", f"type '{doc.type}' not in {sorted(TYPES)}"
    if doc.status and doc.status not in STATUSES:
        yield "error", f"status '{doc.status}' not in {sorted(STATUSES)}"
    classification = doc.field("classification")
    if classification == "restricted":
        yield "error", "restricted content must not live in this repo"
    elif classification and classification not in CLASSES:
        yield "error", f"classification '{classification}' not in {sorted(CLASSES)}"
    elif classification and _above(classification, kb.config.max_classification):
        ceiling = kb.config.max_classification
        yield (
            "error",
            f"classification '{classification}' is above this KB's max_classification '{ceiling}'",
        )


def _above(classification: str, ceiling: str) -> bool:
    return CLASSIFICATIONS.index(classification) > CLASSIFICATIONS.index(ceiling)


def _check_metric(doc: Doc) -> Iterator[Issue]:
    engine, query = doc.field("engine"), metric_query(doc.body)
    if engine not in ENGINES:
        yield "error", f"metric engine '{engine}' not in {sorted(ENGINES)}"
    if not doc.field("unit"):
        yield "error", "metric needs a unit, for example USD or orders"
    if not query:
        yield "error", "metric needs a ## Query section with a code block"
    elif engine == "keel-sql" and not ("{start}" in query and "{end}" in query):
        yield "error", "keel-sql metric query must filter on {start} and {end}"


def _date(value: str) -> dt.date | None:
    """Return the day a YYYY-MM-DD value names, or None when it is not a real day."""
    if DATE.match(value):
        with contextlib.suppress(ValueError):
            return dt.date.fromisoformat(value)
    return None


def _check_dates(doc: Doc) -> Iterator[Issue]:
    for key in ("last_reviewed", "review_by"):
        value = doc.field(key)
        if value and not DATE.match(value):
            yield "error", f"{key} must be YYYY-MM-DD"
        elif value and _date(value) is None:
            yield "error", f"{key} {value} must be a real date"
    review_by = _date(doc.field("review_by"))
    if review_by and review_by < today() and doc.status == "active":
        yield "warn", f"STALE, review_by {review_by} passed (owner: {doc.field('owner')})"


def _check_references(kb: Kb, doc: Doc, ids: set[str]) -> Iterator[Issue]:
    successor = doc.field("superseded_by")
    if doc.status == "superseded" and (not successor or successor not in ids):
        yield "error", f"superseded but superseded_by '{successor}' is not a known id"
    sources = doc.items("sources")
    if kb.config.mode == "git" and doc.type != "source" and doc.status == "active" and not sources:
        yield "error", "active doc needs at least one entry in sources"
    for source in sources:
        if source.startswith("repo:") and not PINNED_REPO.match(source):
            yield (
                "error",
                f"source '{source}' must pin a commit: repo:<remote>@<full commit sha>:<path>",
            )
            continue
        if EXTERNAL_SOURCE.match(source):
            continue
        path = kb.local_source(source)
        if path is None:
            yield "error", f"source '{source}' must be a relative path inside the KB"
        elif not path.exists():
            yield "error", f"source '{source}' does not exist"
    yield from _check_links(doc, ids)


def _prose(body: str) -> str:
    """Return the body without code, where links and footnotes are only examples."""
    return INLINE_CODE.sub("", CODE_BLOCK.sub("", body))


def _check_links(doc: Doc, ids: set[str]) -> Iterator[Issue]:
    body = _prose(doc.body)
    for link in MD_LINK.findall(body):
        if link.startswith(("http://", "https://")):
            continue
        if any(c.isspace() for c in link):
            yield "error", f"broken link {link}: a space breaks a Markdown link, rename the file"
        elif not (doc.path.parent / link).exists():
            yield "error", f"broken link {link}"
    for relation in RELATIONS:
        for ref in doc.items(relation):
            if ref and ref not in ids:
                yield "error", f"{relation} -> unknown id '{ref}'"
    for ref in WIKILINK.findall(body):
        if ref not in ids:
            yield "error", f"unknown [[{ref}]]"


def _check_footnotes(doc: Doc) -> Iterator[Issue]:
    """Each claim can name its source with a footnote [^n] whose definition is one of `sources`."""
    body = _prose(doc.body)
    defined = dict(FOOTNOTE_DEF.findall(body))
    sources = set(doc.items("sources"))
    for label in sorted(set(FOOTNOTE_REF.findall(body)) - set(defined)):
        yield "error", f"footnote [^{label}] has no definition"
    for label, target in sorted(defined.items()):
        # A path may hold spaces, and a note may follow the path: "raw/x.md, page 3".
        candidates = {target.rstrip(".,;"), target.split()[0].rstrip(".,;")}
        if not candidates & sources:
            yield "error", f"footnote [^{label}] cites '{target}', which is not in sources"
    if doc.status == "active" and len(sources) > 1 and not defined:
        yield "warn", "several sources but no footnotes: mark which claim comes from which [^1]"


def _check_conflict_markers(doc: Doc) -> Iterator[Issue]:
    if lines := conflict_marker_lines(doc.text):
        yield "error", f"conflict markers left from a merge (line {lines[0]})"


def _check_verbatim(kb: Kb, doc: Doc) -> Iterator[Issue]:
    """Commands in an SOP must be copied from a raw source, never retyped."""
    paths = (kb.local_source(s) for s in doc.items("sources"))
    texts = [p.read_text(encoding="utf-8", errors="replace") for p in paths if p and p.is_file()]
    if not texts:
        return
    for block in CODE_BLOCK.findall(doc.body):
        if block.strip() and not any(block.strip() in text for text in texts):
            first = block.strip().splitlines()[0][:60]
            yield "warn", f"code block `{first}` is not in any raw source: copy it exactly"


def _check_pii(kb: Kb, text: str, rel: str, *, fixable: bool = True) -> Iterator[Issue]:
    """Report each rule by its action; a mask rule left unmasked in a doc is an error to fix."""
    for finding in kb.pii_scan(text, rel):
        where = f" (line {', '.join(map(str, finding.lines))})"
        if finding.action == "block" and finding.secret:
            yield "error", f"possible {finding.label}{where}. {KEYCHAIN_HINT}"
        elif finding.action == "block":
            yield "error", f"possible {finding.label}{where}. If it is not, see pii_allow"
        elif finding.action == "mask" and fixable:
            yield "error", f"unmasked {finding.label}{where}: run keel lint --fix-pii"
        else:
            yield "warn", f"possible {finding.label}{where}"


def fix_pii(kb: Kb) -> list[Path]:
    """Mask mask-rule matches in kb/ docs, never in raw/; return the files changed."""
    changed = []
    for path in kb.doc_paths(include_archive=True):
        text = path.read_text(encoding="utf-8")
        masked = kb.pii.mask(text)
        if masked != text:
            path.write_text(masked, encoding="utf-8")
            changed.append(path)
    return changed


def read_manifest(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _check_raw(kb: Kb) -> Iterator[Issue]:
    cited = {s for d in kb.docs(include_archive=True) for s in d.items("sources")}
    listed = set()
    imported = 0
    rows = read_manifest(kb.manifest)
    if rows and "path" not in rows[0]:
        yield "error", "raw/MANIFEST.csv has no path column"
        return
    for row in rows:
        path = kb.root / (row["path"] or "")
        listed.add(row["path"])
        if not path.exists():
            yield "error", f"{row['path']} listed in MANIFEST but missing"
        elif not path.is_file():
            yield "error", f"{row['path']} in MANIFEST is not a file"
        elif sha256(path) != row.get("sha256"):
            yield "error", f"{row['path']} was MODIFIED (raw/ is immutable; add a new file instead)"
        elif kb.rel(path) not in cited and (row.get("origin") or "").startswith("import:"):
            imported += 1
        elif kb.rel(path) not in cited:
            yield "warn", f"{row['path']} is captured but no doc cites it: file it with kb-add"
    if imported:
        yield "warn", f"{imported} files from keel import are not cited yet. Cite them as you edit"
    yield from _check_unlisted(kb, listed)


def _check_unlisted(kb: Kb, listed: set[str]) -> Iterator[Issue]:
    files = kb.raw.rglob("*") if kb.raw.exists() else []
    unlisted = [
        p for p in files if p.is_file() and p.name not in RAW_SKIP and kb.rel(p) not in listed
    ]
    if unlisted and not kb.manifest.exists():
        yield "error", "raw/ has files but raw/MANIFEST.csv is missing. Add files with keel ingest"
    for path in unlisted:
        yield "warn", f"{kb.rel(path)} not in MANIFEST (use keel ingest / keel capture)"


def _check_index_size(kb: Kb) -> Iterator[Issue]:
    """Warn when a generated index is too big to read whole: agents should search instead."""
    indexes = [kb.kb / "index.md", *kb.kb.glob("docs/*/INDEX*.md")]
    for path in (p for p in indexes if p.is_file()):
        size = path.stat().st_size
        if size > MAX_INDEX_BYTES:
            yield "warn", f"{kb.rel(path)} is {size // 1024} KB. Agents use keel search first"


def stale(kb: Kb, within_days: int) -> list[tuple[int, str, str, str]]:
    """(days left, owner, id, path) for active docs due for review within the window."""
    rows = []
    for doc in kb.docs():
        review_by = _date(doc.field("review_by"))
        if doc.status == "active" and review_by:
            days = (review_by - today()).days
            if days <= within_days:
                rows.append((days, doc.field("owner", "None"), doc.id, kb.rel(doc.path)))
    return sorted(rows)
