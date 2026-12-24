"""keel 1.4.0 and older owned the whole workspace AGENTS.md and named its KB on line 1."""

import re

_OWNER = re.compile(
    r"^<!-- Managed by keel\. `keel workspace` writes this file from (.+?)/keel\.yaml"
)


def legacy_owner(text: str) -> str | None:
    """Return the KB folder named by the old first line, else None."""
    found = _OWNER.match(text)
    return found.group(1) if found else None
