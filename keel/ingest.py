"""Writes into raw/: originals with a sha256 manifest, inbox drafts, tables, and chat captures."""

import csv
import datetime as dt
import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING

from keel import db
from keel.errors import KeelError
from keel.kb import Kb, plain_value, today
from keel.pii import KEYCHAIN_HINT, Finding
from keel.text import slugify

if TYPE_CHECKING:
    from collections.abc import Callable

PII_SAMPLE_ROWS = 5000
_CHUNK = 1 << 20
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


def _upgrade_manifest(kb: Kb) -> None:
    """Rewrite an older MANIFEST.csv with today's columns; raw/ itself never changes."""
    with kb.manifest.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows, header = list(reader), tuple(reader.fieldnames or ())
    if header == MANIFEST_HEADER:
        return
    with kb.manifest.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=MANIFEST_HEADER, restval="")
        writer.writeheader()
        writer.writerows(rows)


def manifest_add(
    kb: Kb, path: Path, origin: str, classification: str, original: Original | None = None
) -> None:
    kb.raw.mkdir(exist_ok=True)
    if kb.manifest.exists():
        _upgrade_manifest(kb)
    new = not kb.manifest.exists()
    url, modified = (original.origin_url, original.source_modified) if original else ("", "")
    with kb.manifest.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(MANIFEST_HEADER)
        writer.writerow([kb.rel(path), sha256(path), origin, _now(), classification, url, modified])


def _store_raw(kb: Kb, original: Original) -> tuple[Path, str]:
    """Copy an original into raw/<domain>/ once; a changed file gets a new dated name."""
    src = original.path
    folder = kb.raw / original.domain
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / src.name
    if dest.exists():
        if sha256(dest) == sha256(src):
            return dest, f"already in raw/: {kb.rel(dest)}"
        dest = folder / f"{src.stem}-{today().isoformat()}{src.suffix}"
        if dest.exists():
            msg = f"a different version already exists at {kb.rel(dest)}"
            raise KeelError(msg)
    shutil.copy2(src, dest)
    manifest_add(kb, dest, f"file:{src.name}", original.classification, original)
    return dest, f"stored original: {kb.rel(dest)}"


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
        if not dest.exists():
            assets.mkdir(parents=True, exist_ok=True)
            shutil.copy2(image, dest)
            manifest_add(kb, dest, f"image:{raw.name}", original.classification, original)
        moves[os.path.relpath(image, base)] = os.path.relpath(dest, kb.inbox)
    return moves


@dataclass(frozen=True)
class Gate:
    """How the PII gate treats one input: a stored original cannot be masked, nor can a table."""

    keeps_original: bool
    can_mask: bool = True
    mask_warnings: bool = False


def _pii_gate(kb: Kb, text: str, what: str, gate: Gate) -> tuple[str, list[str]]:
    """Apply each rule's action to text: block refuses, mask rewrites, warn reports."""

    def action(finding: Finding) -> str:
        wanted = "mask" if gate.mask_warnings and finding.level == "warn" else finding.action
        if wanted == "mask" and gate.keeps_original and finding.level == "error":
            return "block"  # the original would still hold the secret in raw/
        return wanted if gate.can_mask or wanted != "mask" else "warn"

    found = [(f, action(f)) for f in kb.pii.scan(text)]
    blocked = [f.label for f, act in found if act == "block"]
    if blocked:
        msg = (
            f"blocked: {what} contains possible {', '.join(blocked)}. Keep it in its system "
            "of record and add a pointer card instead (keel new source ...)."
        )
        if any(f.secret for f, act in found if act == "block"):
            msg += f" {KEYCHAIN_HINT}"
        raise KeelError(msg)
    output = []
    masked = {f.label for f, act in found if act == "mask"}
    if masked:
        text = kb.pii.mask(text, masked)
        where = "; raw/ keeps the original" if gate.keeps_original else ""
        output.append(f"masked {', '.join(sorted(masked))} in {what}{where}")
    warned = [f.label for f, act in found if act == "warn"]
    if warned:
        output.append(
            f"WARNING: {what} may contain {', '.join(warned)}. Review before writing docs."
        )
    return text, output


def ingest(kb: Kb, original: Original, sheet: str | None, table: str | None) -> list[str]:
    """Store an original in raw/ and turn it into a DuckDB table or an inbox draft."""
    if not original.path.is_file():
        msg = f"file not found: {original.path}"
        raise KeelError(msg)
    kb.inbox.mkdir(exist_ok=True)
    original = replace(original, domain=slugify(original.domain))
    if original.path.suffix.lower() in db.TABLE_SUFFIXES:
        name = slugify(table or original.path.stem).replace("-", "_")
        return _ingest_table(kb, original, sheet, name)
    return _ingest_document(kb, original)


def _ingest_table(kb: Kb, original: Original, sheet: str | None, table: str) -> list[str]:
    src, domain = original.path, original.domain
    columns, rows = db.load_table(kb, src, table, sheet)
    try:
        sample = db.table_text(kb, table, PII_SAMPLE_ROWS)
        _, output = _pii_gate(kb, sample, src.name, Gate(keeps_original=True, can_mask=False))
    except KeelError:
        db.drop_table(kb, table)
        raise
    raw, stored = _store_raw(kb, original)
    output.append(stored)
    card = kb.kb / "data-dictionary" / f"data-{table.replace('_', '-')}.md"
    if card.exists():
        return [*output, f"table {table} reloaded ({rows} rows); card exists: {kb.rel(card)}"]
    card.parent.mkdir(parents=True, exist_ok=True)
    frontmatter = [
        "---",
        f"id: data-{table.replace('_', '-')}",
        f"title: {src.stem} (table)",
        "summary: TODO one line, what this table answers",
        "type: data-dictionary",
        f"domain: {domain}",
        "owner: TODO",
        "status: draft",
        f"classification: {original.classification}",
        f"sources: [{kb.rel(raw)}]",
        f"table: {table}",
        f"sheet: {sheet or ''}",
        f"last_reviewed: {today().isoformat()}",
        f"review_by: {kb.review_by().isoformat()}",
        "aliases: []",
        "---",
    ]
    body = [
        "",
        f"# {table} : data dictionary",
        "",
        f"Loaded from `{kb.rel(raw)}` ({rows} rows). Query with `{_sql_example(table)}`.",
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
    card.write_text("\n".join(frontmatter + body), encoding="utf-8")
    return [*output, f"loaded table {table} ({rows} rows). Draft card: {kb.rel(card)}"]


def _sql_example(table: str) -> str:
    return f'keel sql "select ... from {table}"'  # noqa: S608


def _ingest_document(kb: Kb, original: Original) -> list[str]:
    src, domain = original.path, original.domain
    converted = _to_markdown(kb, src, original.images)
    if converted is None:
        msg = 'no converter found. Install one: uv tool install "keel-kb[ingest]"'
        raise KeelError(msg)
    markdown, tool, images, base = converted
    markdown, output = _pii_gate(
        kb, markdown, src.name, Gate(keeps_original=True, mask_warnings=original.mask_warnings)
    )
    raw, stored = _store_raw(kb, original)
    output.append(stored)
    if images and original.images != "drop":
        markdown = relink_images(markdown, _store_images(kb, raw, images, base, original))
        output.append(
            f"stored {len(images)} images in {kb.rel(raw.parent / (raw.stem + '.assets'))}"
        )
    if original.images == "describe" and tool == "docling":
        markdown = (
            "<!-- Image descriptions below were written by a model. Check them. -->\n\n" + markdown
        )
    if original.images != "drop" and tool == "markitdown" and src.suffix.lower() != ".txt":
        output.append("images: markitdown does not extract them. Install docling for --images")
    draft, n = kb.inbox / f"{slugify(src.stem)}.md", 2
    while draft.exists():
        draft, n = kb.inbox / f"{slugify(src.stem)}-{n}.md", n + 1
    header = (
        f"<!-- DRAFT from {kb.rel(raw)} via {tool} on {today().isoformat()}. Rewrite into "
        f"kb/docs/{domain}/ with frontmatter, then delete this draft. -->\n\n"
    )
    draft.write_text(header + markdown, encoding="utf-8")
    return [*output, f"draft ({len(markdown.split())} words, via {tool}): {kb.rel(draft)}"]


def capture(kb: Kb, text: str, title: str, author: str, via: str = "agent chat") -> Path:
    """Save exact words, or a command's output when via starts with "cmd:", as a raw source."""
    text = text.strip()
    if not text:
        msg = "pipe the user's exact words on stdin"
        raise KeelError(msg)
    text, _ = _pii_gate(kb, text, "the input", Gate(keeps_original=False))
    kind = "cmd" if via.startswith("cmd:") else "chat"
    folder = kb.raw / kind
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{today().isoformat()}-{slugify(title)}"
    path, n = folder / f"{stem}.md", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}.md", n + 1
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
