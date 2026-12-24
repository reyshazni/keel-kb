"""keel's record of one workspace, in .keel/workspace.json inside the workspace folder."""

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from keel.errors import KeelError
from keel.own.safeio import read_text, write_text

RECORD = ".keel/workspace.json"
VERSION = 1


@dataclass(frozen=True)
class Record:
    kb: str
    # True while a conversion from keel 1.4.0 is not complete, so a crashed one resumes.
    legacy: bool = False
    # Files keel already changed once. keel backs a file up only before the first change.
    touched: tuple[str, ...] = ()
    # What keel merged into the user's files, by file, so a later run removes only that.
    added: dict[str, object] = field(default_factory=dict)


def load_record(root: Path) -> Record | None:
    """Return the workspace record, or None when the workspace has none."""
    path = root / RECORD
    if not path.is_file():
        return None
    try:
        data = json.loads(read_text(path))
        version, kb = data["version"], data["kb"]
        record = Record(
            kb=kb,
            legacy=bool(data.get("legacy")),
            touched=tuple(data.get("touched", ())),
            added=dict(data.get("added", {})),
        )
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        msg = f"{path} is not a keel record. Delete it and run keel workspace again"
        raise KeelError(msg) from err
    if not isinstance(version, int) or version > VERSION:
        msg = f"{path} is from a newer keel. Upgrade keel before you run it here"
        raise KeelError(msg)
    return record


def save_record(root: Path, record: Record) -> None:
    data = {"version": VERSION, **asdict(record), "touched": sorted(record.touched)}
    write_text(root / RECORD, json.dumps(data, indent=2, sort_keys=True) + "\n")
