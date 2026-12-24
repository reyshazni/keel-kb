"""What one run of `keel workspace` will do to the user's files, worked out before it writes."""

from dataclasses import dataclass
from pathlib import Path

from keel.own.record import Record
from keel.own.safeio import backup
from keel.project import Change


@dataclass(frozen=True)
class Plan:
    changes: list[Change]
    # The record as the run found it, and as it must be once the run is complete.
    before: Record
    after: Record
    # Lines for the agent or the user, for example to compare two sets of rules.
    notes: list[str]


def backup_files(root: Path, changes: list[Change]) -> None:
    """Copy each file that wants a backup, before anything changes it."""
    for change in changes:
        if change.backup:
            backup(root / change.path)
