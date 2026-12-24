"""The block keel owns in a user's Markdown file."""

from dataclasses import replace
from pathlib import Path

from keel.own.block import find_block, put_block
from keel.own.legacy import legacy_owner
from keel.own.record import Record
from keel.own.safeio import read_text
from keel.project import Change
from keel.wsplan import Plan


def md_plan(root: Path, rel: str, body: str, record: Record) -> Plan:
    """Plan the file so that it holds one block with body, and the user's text as it was."""
    old = read_text(root / rel)
    has_block = find_block(old, rel) is not None
    # A 1.4.0 file was all keel's: its text goes, and there is nothing of the user's to save.
    owned = not has_block and record.legacy and legacy_owner(old) is not None
    new = put_block("" if owned else old, body, rel)
    user_text = bool(old) and not owned
    changes, notes = [], []
    if new != old:
        backup = user_text and not has_block and rel not in record.touched
        changes.append(Change(rel, old, new, backup=backup))
    if user_text and not has_block:
        notes.append(
            f"{rel} has the user's own rules, and keel added its block to the end. Compare the "
            "rules in the file with the block, and ask the user about each conflict."
        )
    after = replace(record, touched=tuple(sorted({*record.touched, rel})))
    return Plan(changes, record, after, notes)
