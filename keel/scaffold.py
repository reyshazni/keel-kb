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


def _require_domain(kb: Kb, domain: str | None) -> str:
    """Return the domain, or refuse with the domains this KB already has."""
    if domain:
        return domain
    docs = kb.kb / "docs"
    have = kb.config.domains or tuple(
        sorted(p.name for p in docs.iterdir() if p.is_dir()) if docs.is_dir() else ()
    )
    msg = (
        f"pass --domain. Domains: {', '.join(have)}"
        if have
        else "pass --domain, for example --domain ops"
    )
    raise KeelError(msg)


def new_doc(kb: Kb, kind: str, domain: str | None, slug: str) -> Path:
    domain = _require_domain(kb, domain)
    template = kb.template(kind)
    if template is None:
        msg = f"no template for type '{kind}'. Have: {', '.join(kb.template_kinds())}"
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
    dest = folder / f"{doc_id}.md"
    dest.write_text(text, encoding="utf-8")
    return dest
