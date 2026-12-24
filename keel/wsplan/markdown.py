"""The block keel owns in a user's Markdown file."""

from pathlib import Path

from keel.kb import Kb
from keel.own.block import find_block, put_block
from keel.own.record import Record
from keel.own.safeio import read_text
from keel.project import ASSETS, Change
from keel.wsplan import Plan

AGENTS_MD = "AGENTS.md"


def _code_repos(kb: Kb) -> list[str]:
    """Return the git repositories next to the KB folder, by folder name."""
    return sorted(
        p.parent.name
        for p in kb.home.parent.glob("*/.git")
        if p.parent != kb.home and p.parent.is_dir()
    )


def _agents_body(kb: Kb) -> str:
    rows = "\n".join(f"| `{repo}/` | Code repository, its own git |" for repo in _code_repos(kb))
    text = (ASSETS / "workspace-AGENTS.md").read_text(encoding="utf-8")
    return text.replace("{{kb}}", kb.home.name).replace("{{repos}}\n", rows + "\n" if rows else "")


def md_plan(kb: Kb, root: Path, record: Record) -> Plan:
    """Plan AGENTS.md so that it holds one block, and the user's text as it was."""
    old = read_text(root / AGENTS_MD)
    has_block = find_block(old, AGENTS_MD) is not None
    new = put_block(old, _agents_body(kb), AGENTS_MD)
    plan = Plan()
    # A file with text and no block is the user's, 1.4.0 files too: keep it, back it up once.
    adds_to_text = bool(old) and not has_block
    if new != old:
        backup = adds_to_text and AGENTS_MD not in record.touched
        plan.changes.append(Change(AGENTS_MD, old, new, backup=backup))
    if adds_to_text:
        plan.notes.append(
            f"{AGENTS_MD} has the user's own rules, and keel added its block to the end. Compare "
            "the rules in the file with the block, and ask the user about each conflict."
        )
    if AGENTS_MD not in record.touched:
        record.touched.append(AGENTS_MD)
    return plan
