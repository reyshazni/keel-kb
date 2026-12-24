"""Metric notes: one defined query per business number, run for a period."""

import datetime as dt
import re
from dataclasses import dataclass
from typing import NamedTuple

from keel.errors import KeelError
from keel.kb import Doc, Kb, parse_date
from keel.search import expand_terms
from keel.text import fold

ENGINES = frozenset({"keel-sql", "semantic-layer", "sql-view", "external"})
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# A one-statement aggregate: select <measures> from <the rest>, with no group by of its own.
_AGGREGATE = re.compile(r"^\s*select\s+(.+?)\s+from\s+(.+)$", re.IGNORECASE | re.DOTALL)
_QUERY = re.compile(r"^## Query\s*$.*?^```[a-z]*\n(.*?)^```", re.MULTILINE | re.DOTALL)


def metric_query(body: str) -> str:
    """Return the fenced code block under the `## Query` heading of a metric note."""
    match = _QUERY.search(body)
    return match.group(1).strip() if match else ""


@dataclass(frozen=True)
class MetricMatch:
    """The metrics a reference names, and its other words, which can name a dimension value."""

    docs: list[Doc]
    extra: list[str]


def match_metrics(kb: Kb, ref: str) -> MetricMatch:
    """Match a metric id, else the metrics whose names cover every word that some metric names."""
    metrics = [d for d in kb.docs() if d.type == "metric"]
    exact = [d for d in metrics if d.id == ref]
    if exact:
        return MetricMatch(exact, [])
    groups = expand_terms(kb, ref)
    named = [g for g in groups if any(_names_every_term(d, [g]) for d in metrics)]
    extra = [g[0] for g in groups if g not in named]
    return MetricMatch(_metrics_named_by(metrics, named), extra)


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
    day = parse_date(value)
    if day is None:
        msg = f"dates must be YYYY-MM-DD, got '{value}'"
        raise KeelError(msg)
    return day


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


def by_dimension(query: str, dimension: str) -> str | None:
    """Return the metric query grouped by one column, or None when it cannot be split that way."""
    match = _AGGREGATE.match(query.rstrip().rstrip(";"))
    if not _IDENTIFIER.match(dimension) or not match or "group by" in query.lower():
        return None
    measures, rest = match.groups()
    return f"select {dimension}, {measures} from {rest} group by 1 order by 1"  # noqa: S608 - identifier checked, run by the one-SELECT sandbox


class Reading(NamedTuple):
    """What the question is taken to mean, and the number for it."""

    label: str
    value: str
    named: str = ""  # the folded dimension value it filters on, empty for everything


def rank_readings(readings: list[Reading]) -> list[tuple[Reading, list[str]]]:
    """Return each reading with the values it leaves out, the one that leaves out fewest first."""
    named = {r.named for r in readings} - {""}
    ranked = [(r, sorted(named - {r.named})) for r in readings]
    return sorted(ranked, key=lambda pair: len(pair[1]))
