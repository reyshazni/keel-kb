"""What one run of `keel workspace` will do to the user's files, worked out before it writes."""

from dataclasses import dataclass, field
from pathlib import Path

from keel.own.safeio import backup
from keel.project import Change


@dataclass
class Plan:
    changes: list[Change] = field(default_factory=list)
    # Lines for the agent or the user, for example to compare two sets of rules.
    notes: list[str] = field(default_factory=list)


def backup_files(home: Path, changes: list[Change], day: str) -> list[Path]:
    """Copy each file that wants a backup, before anything changes it. Return the copies."""
    return [backup(home / c.path, day) for c in changes if c.backup]
