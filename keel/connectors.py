"""Connector cards: the contract an agent reads before it queries an external tool."""

import datetime as dt
import re

from keel.frontmatter import Meta
from keel.kb import DATE, today

# Every card has these parts (https://reyshazni.github.io/keel-kb/reference/doc-format/#connector-cards).
FIELDS = ("tool", "scope", "credentials", "last_verified")
SECTIONS = ("What lives here", "How to query", "Rules")
# ponytail: one re-verify window for every connector, make it per card if some change faster.
VERIFY_DAYS = 90
_HEADING = re.compile(r"^##\s+(.+)$", re.MULTILINE)
_HOW_TO_QUERY = re.compile(
    r"^## How to query\s*$(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL | re.IGNORECASE
)


def is_connector(meta: Meta) -> bool:
    tool = meta.get("tool", "none")
    return meta.get("type") == "source" and str(tool).strip() not in {"", "none"}


def connector_problems(meta: Meta, body: str) -> tuple[list[str], list[str]]:
    """(errors, warnings) for one card; checks its structure, never the tool itself."""
    errors, warnings = _structure_errors(meta, body), []
    verified = str(meta.get("last_verified", ""))
    if verified and not DATE.match(verified):
        errors.append("last_verified must be YYYY-MM-DD")
    elif _stale(verified):
        warnings.append(
            f"connector not verified for {VERIFY_DAYS}+ days: run the kb-connect skill again"
        )
    if str(meta.get("writes", "false")).lower() == "true":
        warnings.append("connector card allows writes")
    return errors, warnings


def _structure_errors(meta: Meta, body: str) -> list[str]:
    errors = [f"connector card needs '{k}'" for k in FIELDS if not meta.get(k)]
    headings = {h.strip().lower() for h in _HEADING.findall(body)}
    errors += [
        f"connector card needs a '## {s}' section" for s in SECTIONS if s.lower() not in headings
    ]
    how = _HOW_TO_QUERY.search(body)
    if how and "```" not in how.group(1):
        errors.append("'## How to query' needs at least one verified example in a code block")
    return errors


def _stale(verified: str) -> bool:
    """Tell a valid last_verified date older than VERIFY_DAYS."""
    if not DATE.match(verified):
        return False
    return (today() - dt.date.fromisoformat(verified)).days > VERIFY_DAYS
