"""keel's record of one workspace, in .keel/workspace.json inside the workspace folder."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from keel.errors import KeelError
from keel.own.safeio import read_text, write_text

RECORD = ".keel/workspace.json"
VERSION = 1


@dataclass
class Record:
    kb: str
    # None while undecided, else "imports", "user", or "own": how CLAUDE.md loads the rules.
    claude: str | None = None
    # True while a conversion from keel 1.4.0 is not complete, so a crashed one resumes.
    legacy: bool = False
    # Files keel backed up. keel backs a file up once, before the first change that keeps its text.
    touched: list[str] = field(default_factory=list)
    # What keel merged into the user's files, by file, so a later run removes only that.
    added: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    version: int = VERSION


def load_record(root: Path) -> Record | None:
    """Return the workspace record, or None when the workspace has none."""
    path = root / RECORD
    if not path.is_file():
        return None
    try:
        data = json.loads(read_text(path))
        record = Record(
            kb=data["kb"],
            claude=data.get("claude"),
            legacy=bool(data.get("legacy")),
            touched=list(data.get("touched", [])),
            added=dict(data.get("added", {})),
            version=data["version"],
        )
        valid = isinstance(record.kb, str) and isinstance(record.version, int)
    except (ValueError, KeyError, TypeError, AttributeError) as err:
        msg = f"{path} is not a keel record. Delete it and run keel workspace again"
        raise KeelError(msg) from err
    if not valid:
        msg = f"{path} is not a keel record. Delete it and run keel workspace again"
        raise KeelError(msg)
    if record.version > VERSION:
        msg = f"{path} is from a newer keel. Upgrade keel before you run it here"
        raise KeelError(msg)
    return record


def save_record(root: Path, record: Record) -> None:
    data = {
        "version": record.version,
        "kb": record.kb,
        "claude": record.claude,
        "legacy": record.legacy,
        "touched": sorted(record.touched),
        "added": record.added,
    }
    write_text(root / RECORD, json.dumps(data, indent=2, sort_keys=True) + "\n")
