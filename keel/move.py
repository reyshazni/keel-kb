"""keel move: put a doc in another domain. Its id stays, so [[id]] links to it still work."""

import re
from pathlib import Path

from keel.errors import KeelError
from keel.ingest import check_domain
from keel.kb import Kb

_FOLDERS = ("docs", "sources")  # the kb/ folders split by domain
_DOMAIN = re.compile(r"^domain:.*$", re.MULTILINE)


def move(kb: Kb, ref: str, domain: str) -> tuple[Path, Path]:
    """Move a doc or card to its domain folder and set its domain; return the old and new path."""
    domain = check_domain(kb, domain)
    source = kb.resolve(ref)
    folder = next((f for f in _FOLDERS if source and source.is_relative_to(kb.kb / f)), None)
    if source is None or folder is None:
        msg = f"no doc or card in kb/docs or kb/sources with id or path '{ref}'"
        raise KeelError(msg)
    target = kb.kb / folder / domain / source.name
    if target.exists() and target != source:
        msg = f"{kb.show(target)} exists already. Rename one of the two docs first"
        raise KeelError(msg)
    text = _with_domain(source.read_text(encoding="utf-8"), domain)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    if target != source:
        source.unlink()
    return source, target


def _with_domain(text: str, domain: str) -> str:
    """Set domain in the frontmatter: replace the line, or add one before the closing ---."""
    if not text.startswith("---\n") or (end := text.find("\n---", 4)) < 0:
        msg = "the doc has no frontmatter. Add one with id, title, and type first"
        raise KeelError(msg)
    head, rest = text[:end], text[end:]
    if _DOMAIN.search(head):
        return _DOMAIN.sub(f"domain: {domain}", head, count=1) + rest
    return f"{head}\ndomain: {domain}{rest}"
