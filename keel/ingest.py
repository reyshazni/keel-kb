"""Writes into raw/: originals with a sha256 manifest, inbox drafts, tables, and chat captures."""

import csv
import datetime as dt
import hashlib
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from keel import db
from keel.errors import KeelError
from keel.kb import Kb, today
from keel.text import slugify

PII_SAMPLE_ROWS = 5000
_CHUNK = 1 << 20
MANIFEST_HEADER = ("path", "sha256", "origin", "ingested_at", "classification")


@dataclass(frozen=True)
class Original:
    path: Path
    domain: str
    classification: str
    mask_warnings: bool = False


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return dt.datetime.now(dt.UTC).astimezone().isoformat(timespec="seconds")


def manifest_add(kb: Kb, path: Path, origin: str, classification: str) -> None:
    new = not kb.manifest.exists()
    kb.raw.mkdir(exist_ok=True)
    with kb.manifest.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if new:
            writer.writerow(MANIFEST_HEADER)
        writer.writerow([kb.rel(path), sha256(path), origin, _now(), classification])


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
    manifest_add(kb, dest, f"file:{src.name}", original.classification)
    return dest, f"stored original: {kb.rel(dest)}"


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str] | None:
    tool = shutil.which(cmd[0])
    if tool is None:
        return None
    return subprocess.run([tool, *cmd[1:]], capture_output=True, text=True, check=False)


def _to_markdown(kb: Kb, path: Path) -> tuple[str, str] | None:
    """(markdown, converter) from the first converter that works, or None."""
    if path.suffix.lower() in {".md", ".txt"}:
        return path.read_text(encoding="utf-8", errors="replace"), "copy"
    out = _run(["markitdown", str(path)])
    if out and out.returncode == 0 and out.stdout.strip():
        return out.stdout, "markitdown"
    if shutil.which("docling"):
        tmp = kb.inbox / ".docling"
        tmp.mkdir(parents=True, exist_ok=True)
        out = _run(["docling", "--to", "md", "--output", str(tmp), str(path)])
        converted = tmp / f"{path.stem}.md"
        if out and out.returncode == 0 and converted.exists():
            return converted.read_text(encoding="utf-8"), "docling"
    if path.suffix.lower() == ".pdf":
        out = _run(["pdftotext", "-layout", str(path), "-"])
        if out and out.returncode == 0:
            return out.stdout, "pdftotext"
    return None


def _pii_gate(kb: Kb, text: str, what: str) -> list[str]:
    """Refuse text with personal data or credentials; return warnings for softer matches."""
    found = kb.pii.scan(text)
    errors = [label for level, label in found if level == "error"]
    if errors:
        msg = (
            f"blocked: {what} contains possible {', '.join(errors)}. Personal data and credentials "
            "stay in their system of record; add a pointer card instead (keel new source ...)."
        )
        raise KeelError(msg)
    warnings = [label for level, label in found if level == "warn"]
    if warnings:
        return [f"WARNING: {what} may contain {', '.join(warnings)}. Review before writing docs."]
    return []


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
        output = _pii_gate(kb, db.table_text(kb, table, PII_SAMPLE_ROWS), src.name)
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
    converted = _to_markdown(kb, src)
    if converted is None:
        msg = "no converter found. Run: bin/setup"
        raise KeelError(msg)
    markdown, tool = converted
    output = _pii_gate(kb, markdown, src.name)
    if original.mask_warnings:
        markdown = kb.pii.mask_warnings(markdown)
        output.append("masked warning-level matches in the draft; raw/ keeps the original")
    raw, stored = _store_raw(kb, original)
    output.append(stored)
    draft = kb.inbox / f"{slugify(src.stem)}.md"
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
    for level, label in kb.pii.scan(text):
        if level == "error":
            msg = f"blocked: input contains a possible {label}. Remove it first."
            raise KeelError(msg)
    kind = "cmd" if via.startswith("cmd:") else "chat"
    folder = kb.raw / kind
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{today().isoformat()}-{slugify(title)}"
    path, n = folder / f"{stem}.md", 2
    while path.exists():
        path, n = folder / f"{stem}-{n}.md", n + 1
    meta = f"captured_at: {_now()}\nauthor: {author}\nvia: {via}\ntitle: {title}"
    path.write_text(f"---\n{meta}\n---\n\n{text}\n", encoding="utf-8")
    manifest_add(kb, path, f"{kind}:{author}", "internal")
    return path
