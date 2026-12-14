"""Metric notes: one defined query per business number, run for a period."""

import datetime as dt
import re

from keel.errors import KeelError
from keel.kb import Doc, Kb
from keel.search import expand_terms

ENGINES = frozenset({"keel-sql", "semantic-layer", "sql-view", "external"})
_QUERY = re.compile(r"^## Query\s*$.*?^```[a-z]*\n(.*?)^```", re.MULTILINE | re.DOTALL)


def metric_query(body: str) -> str:
    """Return the fenced code block under the `## Query` heading of a metric note."""
    match = _QUERY.search(body)
    return match.group(1).strip() if match else ""


def find_metrics(kb: Kb, ref: str) -> list[Doc]:
    """Return the metric with this id, else each metric whose names cover every term."""
    metrics = [d for d in kb.docs() if d.type == "metric"]
    exact = [d for d in metrics if d.id == ref]
    if exact:
        return exact
    groups = expand_terms(kb, ref)
    if not groups:
        return []

    def names_every_term(doc: Doc) -> bool:
        text = " ".join([doc.id, doc.field("title"), " ".join(doc.items("aliases"))]).lower()
        return all(any(t in text for t in group) for group in groups)

    return [d for d in metrics if names_every_term(d)]


def check_date(value: str) -> None:
    """Refuse anything but YYYY-MM-DD, so a period value cannot carry SQL."""
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        msg = f"dates must be YYYY-MM-DD, got '{value}'"
        raise KeelError(msg) from None


def bind_period(query: str, start: str, end: str) -> str:
    check_date(start)
    check_date(end)
    return query.replace("{start}", f"'{start}'").replace("{end}", f"'{end}'")
