"""Writes into raw/: originals with a sha256 manifest, inbox drafts, tables, and chat captures."""

import csv
import datetime as dt
import hashlib
import itertools
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from keel import db
from keel.errors import KeelError
from keel.frontmatter import inline_list
from keel.kb import Doc, Kb, plain_value, today
from keel.pii import KEYCHAIN_HINT, Finding
from keel.text import slugify

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Iterator

SCAN_ROWS = 5000
_CHUNK = 1 << 20
# Originals the PII gate also reads as text, besides any file that decodes as UTF-8.
TEXT_SUFFIXES = frozenset(
    {".html", ".htm", ".md", ".txt", ".csv", ".json", ".xml", ".yaml", ".yml"}
)
# A file counts as binary when more than 1 in this many characters fail to decode.
_BINARY_SHARE = 100
# The date, and the -2 or -3 of a later version that day, that raw/ adds to a changed file.
_DATED = re.compile(r"-\d{4}-\d{2}-\d{2}(?:-\d+)?(?=\.[^./]+$)")
MANIFEST_HEADER = (
    "path",
    "sha256",
    "origin",
    "ingested_at",
    "classification",
    "origin_url",
    "source_modified",
)
IMAGE_MODES = ("link", "describe", "drop")
_MODEL_NOTE = "<!-- Image descriptions below were written by a model. Check them. -->"


@dataclass(frozen=True)
class Original:
    path: Path
    domain: str
    classification: str
    mask_warnings: bool = False
    images: str = "link"
    origin_url: str = ""
    source_modified: str = ""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.UTC).astimezone().isoformat(timespec="seconds")


def upgrade_manifest(kb: Kb) -> None:
    """Give an older MANIFEST.csv today's columns, keep extra ones, and never lose a row."""
    if not kb.manifest.exists():
        return
    rows, header = _read_manifest(kb)
    fields = MANIFEST_HEADER + tuple(c for c in header if c not in MANIFEST_HEADER)
    if header != fields:
        _rewrite_manifest(kb, rows, fields)


def _read_manifest(kb: Kb) -> tuple[list[dict[str, str]], tuple[str, ...]]:
    """Return the manifest's rows and header, or refuse a manifest with no header line."""
    with kb.manifest.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        rows, header = list(reader), tuple(reader.fieldnames or ())
    if header and not {"path", "sha256"} <= set(header):
        msg = (
            f"{kb.rel(kb.manifest)} has no header line. Add this as its first line, "
            f"then run again: {','.join(MANIFEST_HEADER)}"
        )
        raise KeelError(msg)
    return rows, header


def _rewrite_manifest(kb: Kb, rows: list[dict[str, str]], fields: tuple[str, ...]) -> None:
    """Write the manifest with these columns through a temp file, so a failure keeps the old one."""
    tmp = kb.manifest.with_name(f".{kb.manifest.name}.tmp")
    try:
        with tmp.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fields, restval="")
            writer.writeheader()
            writer.writerows(rows)
    except ValueError as e:
        tmp.unlink(missing_ok=True)
        msg = (
            f"{kb.rel(kb.manifest)}: a row has more values than the header. Fix it, then run again"
        )
        raise KeelError(msg) from e
    tmp.replace(kb.manifest)


def manifest_add(
    kb: Kb, path: Path, origin: str, classification: str, original: Original | None = None
) -> None:
    kb.raw.mkdir(exist_ok=True)
    upgrade_manifest(kb)
    new = not kb.manifest.exists()
    url, modified = (original.origin_url, original.source_modified) if original else ("", "")
    with kb.manifest.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(MANIFEST_HEADER)
        writer.writerow([kb.rel(path), sha256(path), origin, _now(), classification, url, modified])


def check_domain(kb: Kb, domain: str) -> str:
    """Return the domain as a slug, or refuse one with no letters or one keel.yaml does not list."""
    known, slug = kb.config.domains, slugify(domain)
    listed = f" Use one of: {', '.join(known)}" if known else ""
    if not re.search(r"[A-Za-z0-9]", domain):
        msg = f"--domain '{domain}' needs letters or digits.{listed}"
        raise KeelError(msg)
    if known and slug not in known:
        msg = f"--domain '{domain}' is not in keel.yaml domains.{listed}, or add it there first"
        raise KeelError(msg)
    return slug


def copy_new(source: Path, dest: Path) -> bool:
    """Copy source to dest unless dest exists, since raw/ never changes; True when it copied."""
    if dest.exists():
        return False
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
    return True


def _raw_dest(kb: Kb, original: Original) -> Path:
    """Pick the path in raw/<domain>/: the same file if already there, else dated, then -2, -3."""
    src, digest, n = original.path, sha256(original.path), 1
    dest = kb.raw / original.domain / src.name
    while dest.exists() and sha256(dest) != digest:
        dated = f"{src.stem}-{today().isoformat()}" + (f"-{n}" if n > 1 else "")
        dest, n = dest.with_name(dated + src.suffix), n + 1
    return dest


def _store_raw(kb: Kb, original: Original, dest: Path) -> str:
    """Copy an original into raw/ once, the manifest row with it."""
    if not copy_new(original.path, dest):
        return f"already in raw/: {kb.rel(dest)}"
    manifest_add(kb, dest, f"file:{original.path.name}", original.classification, original)
    return f"stored original: {kb.rel(dest)}"


def _text_chunks(path: Path) -> "Iterator[str]":
    """Yield an original as text in pieces of whole lines, or nothing for a binary file."""
    with path.open(encoding="utf-8", errors="replace", newline="") as f:
        for n in itertools.count():
            chunk = f.read(_CHUNK)
            if not chunk:
                return
            chunk += f.readline()  # end on a line break, so no match is cut in two
            binary = chunk.count("\ufffd") * _BINARY_SHARE > len(chunk)
            if n == 0 and binary and path.suffix.lower() not in TEXT_SUFFIXES:
                return
            yield chunk


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    tool = shutil.which(cmd[0])
    if tool is None:
        return None
    return subprocess.run([tool, *cmd[1:]], capture_output=True, text=True, check=False)


Converted = tuple[str, str, list[Path], Path]


def _markitdown(path: Path) -> Converted | None:
    out = _run(["markitdown", str(path)])
    if out and out.returncode == 0 and out.stdout.strip():
        return out.stdout, "markitdown", [], path.parent
    return None


def _docling(kb: Kb, path: Path, images: str) -> Converted | None:
    """Convert with docling; images become PNG files beside the markdown, never base64."""
    if not shutil.which("docling"):
        return None
    tmp = kb.inbox / ".docling" / path.stem
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    mode = "placeholder" if images == "drop" else "referenced"
    cmd = ["docling", "--to", "md", "--image-export-mode", mode, "--output", str(tmp), str(path)]
    if images == "describe":
        cmd.append("--enrich-picture-description")
    out = _run(cmd)
    converted = tmp / f"{path.stem}.md"
    if out and out.returncode == 0 and converted.exists():
        return converted.read_text(encoding="utf-8"), "docling", sorted(tmp.rglob("*.png")), tmp
    return None


def _to_markdown(kb: Kb, path: Path, images: str) -> Converted | None:
    """Convert with the first tool that works; docling goes first when images are wanted."""
    if path.suffix.lower() in {".md", ".txt"}:
        return path.read_text(encoding="utf-8", errors="replace"), "copy", [], path.parent
    tools: list[Callable[[], Converted | None]] = [
        lambda: _markitdown(path),
        lambda: _docling(kb, path, images),
    ]
    for convert in tools if images == "drop" else reversed(tools):
        converted = convert()
        if converted:
            return converted
    if path.suffix.lower() == ".pdf":
        out = _run(["pdftotext", "-layout", str(path), "-"])
        if out and out.returncode == 0:
            return out.stdout, "pdftotext", [], path.parent
    return None


def relink_images(markdown: str, moves: dict[str, str]) -> str:
    """Point image links at their new paths; moves maps old link text to new link text."""
    for old, new in sorted(moves.items(), key=lambda m: -len(m[0])):
        markdown = markdown.replace(f"]({old})", f"]({new})")
    return markdown


def _store_images(
    kb: Kb, raw: Path, images: list[Path], base: Path, original: Original
) -> dict[str, str]:
    """Copy images next to the raw original and return the link rewrites for the inbox draft."""
    assets = raw.parent / f"{raw.stem}.assets"
    moves = {}
    for image in images:
        dest = assets / image.name
        if copy_new(image, dest):
            manifest_add(kb, dest, f"image:{raw.name}", original.classification, original)
        moves[os.path.relpath(image, base)] = os.path.relpath(dest, kb.inbox)
    return moves


@dataclass(frozen=True)
class Gate:
    """How the PII gate treats one input: a stored original cannot be masked, nor can a table."""

    keeps_original: bool
    can_mask: bool = True
    mask_warnings: bool = False
    # Where the input lands, for the masking.allow entries in keel.yaml.
    rels: tuple[str, ...] = ()

    def action(self, finding: Finding) -> str:
        """Return block, mask, or warn for a finding in this input; the rule's action by default."""
        wanted = "mask" if self.mask_warnings and finding.level == "warn" else finding.action
        if wanted == "mask" and self.keeps_original and finding.level == "error":
            return "block"  # the original would still hold the secret in raw/
        return wanted if self.can_mask or wanted != "mask" else "warn"

    def by_action(self, findings: "Iterable[Finding]") -> dict[str, list[Finding]]:
        grouped: dict[str, list[Finding]] = {}
        for finding in findings:
            grouped.setdefault(self.action(finding), []).append(finding)
        return grouped


def _first_findings(kb: Kb, chunks: "Iterable[str]", rels: tuple[str, ...]) -> list[Finding]:
    """Scan each chunk and keep the first finding of each rule label."""
    labels: dict[str, Finding] = {}
    for chunk in chunks:
        labels.update({f.label: f for f in kb.pii_scan(chunk, *rels) if f.label not in labels})
    return list(labels.values())


def _refuse(what: str, blocked: list[Finding]) -> None:
    """Raise for blocked findings, pointing at the keychain when one is a secret."""
    if not blocked:
        return
    msg = (
        f"blocked: {what} contains possible {', '.join(f.label for f in blocked)}. Keep it in its"
        " system of record and add a pointer card instead (keel new source ...)."
    )
    if any(f.secret for f in blocked):
        msg += f" {KEYCHAIN_HINT}"
    raise KeelError(msg)


def _pii_gate(
    kb: Kb, text: str, what: str, gate: Gate, more: "Iterable[str]" = ()
) -> tuple[str, list[str]]:
    """Apply each rule's action to text, and scan `more` (such as the original) without masking."""
    acts = gate.by_action(_first_findings(kb, itertools.chain([text], more), gate.rels))
    _refuse(what, acts.get("block", []))
    output = []
    masked = {f.label for f in acts.get("mask", [])}
    if masked:
        text = kb.pii.mask(text, masked)
        where = "; raw/ keeps the original" if gate.keeps_original else ""
        output.append(f"masked {', '.join(sorted(masked))} in {what}{where}")
    if "warn" in acts:
        warned = ", ".join(f.label for f in acts["warn"])
        output.append(f"WARNING: {what} may contain {warned}. Review before writing docs.")
    return text, output


def ingest(kb: Kb, original: Original, sheet: str | None, table: str | None) -> list[str]:
    """Store an original in raw/ and turn it into a DuckDB table or an inbox draft."""
    if not original.path.is_file():
        msg = f"file not found: {original.path}"
        raise KeelError(msg)
    original = replace(original, domain=check_domain(kb, original.domain))
    upgrade_manifest(kb)  # before raw/ changes, so it never holds a file the manifest lacks
    kb.inbox.mkdir(exist_ok=True)
    if original.path.suffix.lower() in db.TABLE_SUFFIXES:
        name = slugify(table or original.path.stem).replace("-", "_")
        return _ingest_table(kb, original, sheet, name)
    return _ingest_document(kb, original)


def _check_card(kb: Kb, card: Path, original: Original, table: str) -> None:
    """Refuse a table whose card names another original, so no file replaces it silently."""
    if not card.exists():
        return
    mine = kb.rel(kb.raw / original.domain / original.path.name)
    sources = Doc.load(card).items("sources")
    if not any(s == mine or _DATED.sub("", s) == mine for s in sources):
        msg = (
            f"table {table} already holds {', '.join(sources) or 'another file'} "
            f"({kb.rel(card)}). To keep both, pass --table <name> for {original.path.name}"
        )
        raise KeelError(msg)


def _point_card(kb: Kb, card: Path, raw: Path) -> None:
    """Point an existing card at the raw/ file the table now holds, not its older version."""
    new = kb.rel(raw)
    text = card.read_text(encoding="utf-8")
    for old in Doc.load(card).items("sources"):
        if old != new and _DATED.sub("", old) == _DATED.sub("", new):
            text = text.replace(old, new)
    card.write_text(text, encoding="utf-8")


def _ingest_table(kb: Kb, original: Original, sheet: str | None, table: str) -> list[str]:
    src = original.path
    card = kb.kb / "data-dictionary" / f"data-{table.replace('_', '-')}.md"
    _check_card(kb, card, original, table)
    raw = _raw_dest(kb, original)
    # Every row and the header, read before the table changes, so a refusal keeps the old one.
    csv_file = src.suffix.lower() == ".csv"
    rows_text = _text_chunks(src) if csv_file else db.file_text(src, sheet, SCAN_ROWS)
    gate = Gate(keeps_original=True, can_mask=False, rels=(kb.rel(raw), kb.rel(card)))
    _, output = _pii_gate(kb, "", src.name, gate, rows_text)
    columns, rows = db.load_table(kb, src, table, sheet)
    output.append(_store_raw(kb, original, raw))
    if card.exists():
        _point_card(kb, card, raw)
        return [*output, f"table {table} reloaded ({rows} rows); card exists: {kb.rel(card)}"]
    card.parent.mkdir(parents=True, exist_ok=True)
    meta = _card_meta(kb, original, table, sheet, raw)
    card.write_text("\n".join(meta + _card_body(table, kb.rel(raw), columns, rows)), "utf-8")
    return [*output, f"loaded table {table} ({rows} rows). Draft card: {kb.rel(card)}"]


def _card_meta(kb: Kb, original: Original, table: str, sheet: str | None, raw: Path) -> list[str]:
    """Return the frontmatter lines of a new data-dictionary card."""
    return [
        "---",
        f"id: data-{table.replace('_', '-')}",
        f"title: {original.path.stem} (table)",
        "summary: TODO one line, what this table answers",
        "type: data-dictionary",
        f"domain: {original.domain}",
        "owner: TODO",
        "status: draft",
        f"classification: {original.classification}",
        f"sources: {inline_list([kb.rel(raw)])}",
        f"table: {table}",
        f"sheet: {sheet or ''}",
        f"last_reviewed: {today().isoformat()}",
        f"review_by: {kb.review_by().isoformat()}",
        "aliases: []",
        "---",
    ]


def _card_body(table: str, source: str, columns: db.Columns, rows: int) -> list[str]:
    """Return the body lines of a new data-dictionary card: one TODO row per column."""
    return [
        "",
        f"# {table} : data dictionary",
        "",
        f"Loaded from `{source}` ({rows} rows). Query with `{_sql_example(table)}`.",
        "",
        "| column | type | meaning (TODO) |",
        "|---|---|---|",
        *(f"| {name} | {kind} | |" for name, kind in columns),
        "",
        "## Verified example questions",
        "",
        "- TODO: question -> SQL that answers it",
        "",
    ]


def _sql_example(table: str) -> str:
    return f'keel sql "select ... from {table}"'  # noqa: S608 - a hint shown to the user, never run


def _convert(kb: Kb, original: Original) -> Converted:
    converted = _to_markdown(kb, original.path, original.images)
    if converted is None:
        msg = 'no converter found. Install one: uv tool install "keel-kb[ingest]"'
        raise KeelError(msg)
    return converted


def _ingest_document(kb: Kb, original: Original) -> list[str]:
    src, stem = original.path, slugify(original.path.stem)
    markdown, tool, images, base = _convert(kb, original)
    raw = _raw_dest(kb, original)
    rels = (kb.rel(raw), kb.rel(kb.inbox / f"{stem}.md"))
    gate = Gate(keeps_original=True, mask_warnings=original.mask_warnings, rels=rels)
    # The converter drops comments and hidden text, but raw/ keeps them.
    original_text = () if tool == "copy" else _text_chunks(src)
    markdown, output = _pii_gate(kb, markdown, src.name, gate, original_text)
    output.append(_store_raw(kb, original, raw))
    markdown, notes = _place_images(kb, original, raw, (markdown, tool, images, base))
    header = (
        f"<!-- DRAFT from {kb.rel(raw)} via {tool} on {today().isoformat()}. Rewrite into "
        f"kb/docs/{original.domain}/ with frontmatter, then delete this draft. -->\n\n"
    )
    draft = _draft_path(kb, stem, header + markdown)
    if draft.exists():
        return [*output, *notes, f"draft unchanged: {kb.rel(draft)}"]
    draft.write_text(header + markdown, encoding="utf-8")
    words = len(markdown.split())
    return [*output, *notes, f"draft ({words} words, via {tool}): {kb.rel(draft)}"]


def _place_images(
    kb: Kb, original: Original, raw: Path, converted: Converted
) -> tuple[str, list[str]]:
    """Store extracted images beside the raw original, and say what happened to the images."""
    markdown, tool, images, base = converted
    notes = []
    if images and original.images != "drop":
        markdown = relink_images(markdown, _store_images(kb, raw, images, base, original))
        notes.append(
            f"stored {len(images)} images in {kb.rel(raw.parent / (raw.stem + '.assets'))}"
        )
    if original.images == "describe" and tool == "docling":
        markdown = f"{_MODEL_NOTE}\n\n{markdown}"
    if (
        original.images != "drop"
        and tool == "markitdown"
        and original.path.suffix.lower() != ".txt"
    ):
        notes.append("images: markitdown does not extract them. Install docling for --images")
    return markdown, notes


def _draft_path(kb: Kb, stem: str, text: str) -> Path:
    """Pick the inbox path: a draft that already holds this text, else the first free -2, -3."""
    draft, n = kb.inbox / f"{stem}.md", 2
    while draft.exists() and draft.read_text(encoding="utf-8", errors="replace") != text:
        draft, n = kb.inbox / f"{stem}-{n}.md", n + 1
    return draft


def capture(kb: Kb, text: str, title: str, author: str, via: str = "agent chat") -> Path:
    """Save exact words, or a command's output when via starts with "cmd:", as a raw source."""
    text = text.strip()
    if not text:
        msg = "pipe the user's exact words on stdin"
        raise KeelError(msg)
    upgrade_manifest(kb)
    kind = "cmd" if via.startswith("cmd:") else "chat"
    folder = kb.raw / kind
    stem = f"{today().isoformat()}-{slugify(title)}"
    path, n = folder / f"{stem}.md", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}.md", n + 1
    text, _ = _pii_gate(kb, text, "the input", Gate(keeps_original=False, rels=(kb.rel(path),)))
    folder.mkdir(parents=True, exist_ok=True)
    # One line each, so a value can never start a new frontmatter key.
    author, via, title = (
        plain_value(author) or "unknown",
        " ".join(via.split()),
        " ".join(title.split()),
    )
    meta = f"captured_at: {_now()}\nauthor: {author}\nvia: {via}\ntitle: {title}"
    path.write_text(f"---\n{meta}\n---\n\n{text}\n", encoding="utf-8")
    manifest_add(kb, path, f"{kind}:{author}", "internal")
    return path
