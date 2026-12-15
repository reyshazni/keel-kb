"""Metric notes: one defined query per business number, run for a period."""

import contextlib
import datetime as dt
import re

from keel.errors import KeelError
from keel.kb import DATE, Doc, Kb
from keel.search import expand_terms
from keel.text import fold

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
    return exact or _metrics_named_by(metrics, expand_terms(kb, ref))


def _metrics_named_by(metrics: list[Doc], groups: list[list[str]]) -> list[Doc]:
    """Return the metrics whose id, title, or aliases hold a term of every group."""
    if not groups:
        return []
    return [d for d in metrics if _names_every_term(d, groups)]


def _names_every_term(doc: Doc, groups: list[list[str]]) -> bool:
    text = fold(" ".join([doc.id, doc.field("title"), " ".join(doc.items("aliases"))]))
    return all(any(t in text for t in group) for group in groups)


def check_date(value: str) -> dt.date:
    """Refuse anything but a real YYYY-MM-DD date, so a period value cannot carry SQL."""
    if DATE.match(value):
        with contextlib.suppress(ValueError):
            return dt.date.fromisoformat(value)
    msg = f"dates must be YYYY-MM-DD, got '{value}'"
    raise KeelError(msg)


def check_period(start: str | None, end: str | None) -> None:
    """Refuse a period with one end missing, a bad date, or a start that is not before the end."""
    if bool(start) != bool(end):
        msg = "--from and --to go together: give both, or neither"
        raise KeelError(msg)
    if start and end and check_date(start) >= check_date(end):
        msg = "--from must be before --to"
        raise KeelError(msg)


def bind_period(query: str, start: str, end: str) -> str:
    check_date(start)
    check_date(end)
    return query.replace("{start}", f"'{start}'").replace("{end}", f"'{end}'")
