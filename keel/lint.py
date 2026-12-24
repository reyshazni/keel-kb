"""KB checks: frontmatter, references, links, metrics, connectors, raw immutability, and PII."""

import contextlib
import csv
import datetime as dt
import os
import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from keel import git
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
_CODE_PREVIEW_CHARS = 60

Issue = tuple[Level, str]


@dataclass
class Findings:
    docs: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add(self, where: str, issues: Iterator[Issue]) -> None:
        for level, message in issues:
            (self.errors if level == "error" else self.warnings).append(f"{where}: {message}")


@dataclass(frozen=True)
class _Context:
    """What a doc check reads: the KB, the doc, its path, and the paths that define each id."""

    kb: Kb
    doc: Doc
    where: str
    ids: dict[str, list[str]]

    @cached_property
    def prose(self) -> str:
        """The body without code, where links and footnotes are only examples."""
        return INLINE_CODE.sub("", CODE_BLOCK.sub("", self.doc.body))


_DocCheck = Callable[[_Context], Iterator[Issue]]


def missing_fields(meta: Meta, mode: str) -> list[str]:
    required = REQUIRED if mode == "git" else REQUIRED_LOCAL
    return [
        k for k in required if k not in meta or meta[k] == "" or (k != "sources" and meta[k] == [])
    ]


def lint(kb: Kb) -> Findings:
    docs = kb.docs(include_archive=True)
    findings = Findings(docs=len(docs))
    _lint_docs(kb, docs, findings)
    for path in (p for folder in ("chat", "cmd") for p in (kb.raw / folder).rglob("*.md")):
        rel = kb.rel(path)
        text = path.read_text(encoding="utf-8", errors="replace")
        findings.add(rel, _check_pii(kb, text, rel, fixable=False))
    cited = {s for d in docs for s in d.items("sources")}
    findings.add("raw", _check_raw(kb, cited))
    findings.add("index", _check_index_size(kb))
    findings.add("keel.yaml", _check_config(kb))
    findings.add("git", _check_ignored(kb))
    return findings


def _check_ignored(kb: Kb) -> Iterator[Issue]:
    """In git mode, name notes and originals that git ignores, so they would never be committed."""
    if kb.config.mode != "git":
        return
    folders = [os.path.relpath(p, kb.home) for p in (kb.kb, kb.raw) if p.is_dir()]
    args = ("ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", *folders)
    out = git.run(kb.home, *args) if folders else None
    if out is None or out.returncode != 0:  # not a git repository yet
        return
    for rel in (p for p in out.stdout.split("\0") if p and not Path(p).name.startswith(".")):
        yield (
            "error",
            (
                f"{rel} is ignored by git, so it is never committed. "
                f"Find the rule with: git check-ignore -v {rel}"
            ),
        )


def _check_config(kb: Kb) -> Iterator[Issue]:
    if kb.config.legacy:
        old = ", ".join(kb.config.legacy)
        yield "warn", f"uses keys of keel 0.0.x ({old}). keel still reads them. Run: keel migrate"


def _lint_docs(kb: Kb, docs: list[Doc], findings: Findings) -> None:
    wheres = [kb.rel(d.path) for d in docs]
    ids: dict[str, list[str]] = {}
    for doc, where in zip(docs, wheres, strict=True):
        if doc.id:
            ids.setdefault(doc.id, []).append(where)
    for doc, where in zip(docs, wheres, strict=True):
        if not doc.meta:
            findings.errors.append(f"{where}: missing frontmatter")
            continue
        context = _Context(kb, doc, where, ids)
        for check in _DOC_CHECKS:
            findings.add(where, check(context))


def _check_required(ctx: _Context) -> Iterator[Issue]:
    for key in missing_fields(ctx.doc.meta, ctx.kb.config.mode):
        yield "error", f"missing '{key}'"


def _check_id(ctx: _Context) -> Iterator[Issue]:
    doc = ctx.doc
    if not doc.id:
        return
    if not KEBAB.match(doc.id):
        yield "error", f"id '{doc.id}' must be lowercase-kebab"
    if doc.path.stem != doc.id and doc.path.resolve() != ctx.kb.glossary_path.resolve():
        yield (
            "warn",
            f"file name differs from id: rename to {doc.id}.md so [[{doc.id}]] opens in Obsidian",
        )
    earlier = ctx.ids[doc.id][: ctx.ids[doc.id].index(ctx.where)]
    if earlier:
        yield "error", f"duplicate id '{doc.id}' (also {earlier[-1]})"


def _check_domain(ctx: _Context) -> Iterator[Issue]:
    domains, domain = ctx.kb.config.domains, ctx.doc.field("domain")
    # The glossary serves every domain, so the domain list does not apply to it.
    if domains and domain and domain not in domains and ctx.doc.path != ctx.kb.glossary_path:
        yield "error", f"domain '{domain}' not in keel.yaml domains {list(domains)}"


def _check_type(ctx: _Context) -> Iterator[Issue]:
    if ctx.doc.type and ctx.doc.type not in TYPES:
        yield "error", f"type '{ctx.doc.type}' not in {sorted(TYPES)}"


def _check_status(ctx: _Context) -> Iterator[Issue]:
    if ctx.doc.status and ctx.doc.status not in STATUSES:
        yield "error", f"status '{ctx.doc.status}' not in {sorted(STATUSES)}"


def _check_classification(ctx: _Context) -> Iterator[Issue]:
    classification, ceiling = ctx.doc.field("classification"), ctx.kb.config.max_classification
    if classification == "restricted":
        yield "error", "restricted content must not live in this repo"
    elif classification and classification not in CLASSES:
        yield "error", f"classification '{classification}' not in {sorted(CLASSES)}"
    elif classification and _above(classification, ceiling):
        yield (
            "error",
            f"classification '{classification}' is above this KB's max_classification '{ceiling}'",
        )


def _above(classification: str, ceiling: str) -> bool:
    return CLASSIFICATIONS.index(classification) > CLASSIFICATIONS.index(ceiling)


def _check_connector(ctx: _Context) -> Iterator[Issue]:
    if is_connector(ctx.doc.meta):
        errors, warnings = connector_problems(ctx.doc.meta, ctx.doc.body)
        yield from (("error", e) for e in errors)
        yield from (("warn", w) for w in warnings)


def _check_metric(ctx: _Context) -> Iterator[Issue]:
    doc = ctx.doc
    if doc.type != "metric":
        return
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


def _check_date_format(ctx: _Context) -> Iterator[Issue]:
    for key in ("last_reviewed", "review_by"):
        value = ctx.doc.field(key)
        if value and not DATE.match(value):
            yield "error", f"{key} must be YYYY-MM-DD"
        elif value and _date(value) is None:
            yield "error", f"{key} {value} must be a real date"


def _check_review_due(ctx: _Context) -> Iterator[Issue]:
    review_by = _date(ctx.doc.field("review_by"))
    if review_by and review_by < today() and ctx.doc.status == "active":
        yield "warn", f"STALE, review_by {review_by} passed (owner: {ctx.doc.field('owner')})"


def _check_successor(ctx: _Context) -> Iterator[Issue]:
    successor = ctx.doc.field("superseded_by")
    if ctx.doc.status == "superseded" and (not successor or successor not in ctx.ids):
        yield "error", f"superseded but superseded_by '{successor}' is not a known id"


def _check_sources(ctx: _Context) -> Iterator[Issue]:
    doc, sources = ctx.doc, ctx.doc.items("sources")
    git = ctx.kb.config.mode == "git"
    if git and doc.type != "source" and doc.status == "active" and not sources:
        yield "error", "active doc needs at least one entry in sources"
    for source in sources:
        yield from _check_source(ctx.kb, source)


def _check_source(kb: Kb, source: str) -> Iterator[Issue]:
    """Require a repo source to pin a commit, and a local source to exist inside the KB."""
    if source.startswith("repo:") and not PINNED_REPO.match(source):
        yield (
            "error",
            f"source '{source}' must pin a commit: repo:<remote>@<full commit sha>:<path>",
        )
    elif not EXTERNAL_SOURCE.match(source):
        path = kb.local_source(source)
        if path is None:
            yield "error", f"source '{source}' must be a relative path inside the KB"
        elif not path.exists():
            yield "error", f"source '{source}' does not exist"


def _check_md_links(ctx: _Context) -> Iterator[Issue]:
    for link in MD_LINK.findall(ctx.prose):
        if link.startswith(("http://", "https://")):
            continue
        if any(char.isspace() for char in link):
            yield "error", f"broken link {link}: a space breaks a Markdown link, rename the file"
        elif not (ctx.doc.path.parent / link).exists():
            yield "error", f"broken link {link}"


def _check_relations(ctx: _Context) -> Iterator[Issue]:
    for relation in RELATIONS:
        for ref in ctx.doc.items(relation):
            if ref and ref not in ctx.ids:
                yield "error", f"{relation} -> unknown id '{ref}'"


def _check_wikilinks(ctx: _Context) -> Iterator[Issue]:
    for ref in WIKILINK.findall(ctx.prose):
        if ref not in ctx.ids:
            yield "error", f"unknown [[{ref}]]"


def _check_footnotes(ctx: _Context) -> Iterator[Issue]:
    """Each claim can name its source with a footnote [^n] whose definition is one of `sources`."""
    defined = dict(FOOTNOTE_DEF.findall(ctx.prose))
    sources = set(ctx.doc.items("sources"))
    for label in sorted(set(FOOTNOTE_REF.findall(ctx.prose)) - set(defined)):
        yield "error", f"footnote [^{label}] has no definition"
    for label, target in sorted(defined.items()):
        # A path may hold spaces, and a note may follow the path: "raw/x.md, page 3".
        candidates = {target.rstrip(".,;"), target.split()[0].rstrip(".,;")}
        if not candidates & sources:
            yield "error", f"footnote [^{label}] cites '{target}', which is not in sources"
    if ctx.doc.status == "active" and len(sources) > 1 and not defined:
        yield "warn", "several sources but no footnotes: mark which claim comes from which [^1]"


def _check_conflict_markers(ctx: _Context) -> Iterator[Issue]:
    if lines := conflict_marker_lines(ctx.doc.text):
        yield "error", f"conflict markers left from a merge (line {lines[0]})"


def _check_contradictions(ctx: _Context) -> Iterator[Issue]:
    if ctx.doc.status == "active" and ctx.doc.items("contradicts"):
        others = ", ".join(ctx.doc.items("contradicts"))
        yield (
            "warn",
            f"open conflict with {others}: ask the owner, then set superseded_by or drop it",
        )


def _check_verbatim(ctx: _Context) -> Iterator[Issue]:
    """Commands in an active SOP must be copied from a raw source, never retyped."""
    doc = ctx.doc
    if doc.status != "active" or doc.type != "sop":
        return
    texts = _local_source_texts(ctx.kb, doc)
    if not texts:
        return
    for block in _retyped_blocks(doc.body, texts):
        first = block.splitlines()[0][:_CODE_PREVIEW_CHARS]
        yield "warn", f"code block `{first}` is not in any raw source: copy it exactly"


def _retyped_blocks(body: str, texts: list[str]) -> list[str]:
    """Return each non-empty code block of body, stripped, that no source text contains."""
    blocks = (b.strip() for b in CODE_BLOCK.findall(body))
    return [b for b in blocks if b and not any(b in text for text in texts)]


def _local_source_texts(kb: Kb, doc: Doc) -> list[str]:
    paths = (kb.local_source(s) for s in doc.items("sources"))
    return [p.read_text(encoding="utf-8", errors="replace") for p in paths if p and p.is_file()]


def _check_todo(ctx: _Context) -> Iterator[Issue]:
    if ctx.doc.status == "active" and TODO.search(ctx.doc.text):
        yield "error", "active doc still contains TODO (fill it or set status: draft)"


def _check_length(ctx: _Context) -> Iterator[Issue]:
    words = len(ctx.doc.body.split())
    if words > MAX_WORDS:
        yield "warn", f"{words} words, split into atomic docs (target < 800)"


def _check_doc_pii(ctx: _Context) -> Iterator[Issue]:
    return _check_pii(ctx.kb, ctx.doc.text, ctx.where)


def _check_pii(kb: Kb, text: str, rel: str, *, fixable: bool = True) -> Iterator[Issue]:
    """Report each rule by its action; a mask rule left unmasked in a doc is an error to fix."""
    for finding in kb.pii_scan(text, rel):
        where = f" (line {', '.join(map(str, finding.lines))})"
        if finding.action == "block" and finding.secret:
            yield "error", f"possible {finding.label}{where}. {KEYCHAIN_HINT}"
        elif finding.action == "block":
            yield "error", f"possible {finding.label}{where}. If it is not, see masking.allow"
        elif finding.action == "mask" and fixable:
            yield "error", f"unmasked {finding.label}{where}: run keel lint --mask"
        else:
            yield "warn", f"possible {finding.label}{where}"


# Every check runs on every doc with frontmatter, in this order, and skips docs it does not cover.
_DOC_CHECKS: tuple[_DocCheck, ...] = (
    _check_required,
    _check_id,
    _check_domain,
    _check_type,
    _check_status,
    _check_classification,
    _check_connector,
    _check_metric,
    _check_date_format,
    _check_review_due,
    _check_successor,
    _check_sources,
    _check_md_links,
    _check_relations,
    _check_wikilinks,
    _check_footnotes,
    _check_conflict_markers,
    _check_contradictions,
    _check_verbatim,
    _check_todo,
    _check_length,
    _check_doc_pii,
)


def fix_pii(kb: Kb) -> list[Path]:
    """Mask mask-rule matches in kb/ docs, never in raw/; return the files changed."""
    changed = []
    for path in kb.doc_paths(include_archive=True):
        text = path.read_text(encoding="utf-8")
        masked = kb.pii_mask(text, kb.rel(path))
        if masked != text:
            path.write_text(masked, encoding="utf-8")
            changed.append(path)
    return changed


def read_manifest(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _check_raw(kb: Kb, cited: set[str]) -> Iterator[Issue]:
    rows = read_manifest(kb.manifest)
    if rows and "path" not in rows[0]:
        yield "error", "raw/MANIFEST.csv has no path column"
        return
    yield from _check_duplicate_rows(rows)
    rows = [row for row in rows if row["path"] != "path"]
    intact = []
    for row in rows:
        if error := _manifest_error(kb, row):
            yield "error", error
        else:
            intact.append(row)
    yield from _check_uncited(kb, intact, cited)
    yield from _check_unlisted(kb, {row["path"] for row in rows})


def _check_duplicate_rows(rows: list[dict[str, str]]) -> Iterator[Issue]:
    """Warn per path listed twice, which a union merge of two captures of one file leaves."""
    counts = Counter(row["path"] for row in rows)
    if counts.pop("path", 0):
        yield "warn", "raw/MANIFEST.csv repeats its header row: delete the extra one"
    for path, count in sorted(counts.items()):
        if count > 1:
            yield "warn", f"{path} is listed {count} times in raw/MANIFEST.csv: keep one row"


def _manifest_error(kb: Kb, row: dict[str, str]) -> str | None:
    """Say why a MANIFEST row no longer matches its file, or None when the file is intact."""
    path = kb.root / (row["path"] or "")
    if not path.exists():
        return f"{row['path']} listed in MANIFEST but missing"
    if not path.is_file():
        return f"{row['path']} in MANIFEST is not a file"
    if sha256(path) != row.get("sha256"):
        return f"{row['path']} was MODIFIED (raw/ is immutable; add a new file instead)"
    return None


def _check_uncited(kb: Kb, rows: list[dict[str, str]], cited: set[str]) -> Iterator[Issue]:
    """Warn per captured file no doc cites; files from keel import are counted, not listed."""
    imported = 0
    for row in rows:
        if kb.rel(kb.root / row["path"]) in cited:
            continue
        if (row.get("origin") or "").startswith("import:"):
            imported += 1
        else:
            yield "warn", f"{row['path']} is captured but no doc cites it: file it with kb-add"
    if imported:
        yield "warn", f"{imported} files from keel import are not cited yet. Cite them as you edit"


def _check_unlisted(kb: Kb, listed: set[str]) -> Iterator[Issue]:
    unlisted = [p for p in _raw_files(kb) if kb.rel(p) not in listed]
    if unlisted and not kb.manifest.exists():
        yield "error", "raw/ has files but raw/MANIFEST.csv is missing. Add files with keel ingest"
    for path in unlisted:
        yield "warn", f"{kb.rel(path)} not in MANIFEST (use keel ingest / keel capture)"


def _raw_files(kb: Kb) -> list[Path]:
    if not kb.raw.exists():
        return []
    return [p for p in kb.raw.rglob("*") if p.is_file() and p.name not in RAW_SKIP]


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
