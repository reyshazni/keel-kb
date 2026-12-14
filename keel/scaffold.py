"""New docs from templates/, each with a stable id."""

from pathlib import Path

from keel.errors import KeelError
from keel.kb import Kb, today
from keel.text import slugify


def _folder(kb: Kb, kind: str, domain: str) -> Path:
    folders = {
        "source": kb.kb / "sources" / domain,
        "connector": kb.kb / "sources" / domain,
        "data-dictionary": kb.kb / "data-dictionary",
        "metric": kb.kb / "metrics",
        "decision": kb.kb / "decisions" / str(today().year),
    }
    return folders.get(kind, kb.kb / "docs" / domain)


def new_doc(kb: Kb, kind: str, domain: str, slug: str) -> Path:
    template = kb.templates / f"{kind}.md"
    if not template.exists():
        have = ", ".join(p.stem for p in kb.templates.glob("*.md"))
        msg = f"no template for type '{kind}'. Have: {have}"
        raise KeelError(msg)
    domain, slug = slugify(domain), slugify(slug)
    doc_id = f"{domain}-{slug}"
    if doc_id in kb.by_id():
        msg = f"id {doc_id} already exists"
        raise KeelError(msg)
    folder = _folder(kb, kind, domain)
    folder.mkdir(parents=True, exist_ok=True)
    text = (
        template.read_text(encoding="utf-8")
        .replace("{{id}}", doc_id)
        .replace("{{domain}}", domain)
        .replace("{{today}}", today().isoformat())
        .replace("{{review_by}}", kb.review_by().isoformat())
    )
    dest = folder / f"{slug}.md"
    dest.write_text(text, encoding="utf-8")
    return dest
