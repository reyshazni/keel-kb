"""The block keel owns in the user's AGENTS.md and CLAUDE.md."""

from pathlib import Path

from keel.agents import CLAUDE
from keel.errors import KeelError
from keel.kb import Kb
from keel.own.block import block_body, find_block, put_block
from keel.own.loading import decide, probe
from keel.own.record import Record, load_record
from keel.own.safeio import read_text
from keel.project import ASSETS, Change
from keel.wsplan import Plan

AGENTS_MD = "AGENTS.md"
CLAUDE_MD = "CLAUDE.md"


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


def _claude_body(kb: Kb, mode: str) -> str:
    """Return the CLAUDE.md block for how Claude Code loads the rules: imports, user, or own."""
    name = kb.home.name
    kb_lines = f"@{name}/AGENTS.md\n@{name}/AGENTS.local.md"
    if mode == "imports":
        return f"@AGENTS.md\n{kb_lines}"
    if mode == "user":
        return kb_lines
    return f"{_agents_body(kb)}\n{kb_lines}"


def _linked(root: Path) -> bool:
    agents, claude = root / AGENTS_MD, root / CLAUDE_MD
    return agents.exists() and claude.exists() and agents.samefile(claude)


def _imports_agents(text: str) -> bool:
    """Tell if keel's block in CLAUDE.md holds the line that imports AGENTS.md."""
    body = block_body(text, CLAUDE_MD)
    return body is not None and "@AGENTS.md" in body.splitlines()


def _decide(root: Path, record: Record) -> str | None:
    """Decide once how CLAUDE.md loads AGENTS.md, keep it in the record, and return a notice."""
    if record.claude is not None:
        return None
    # A deleted record is not a new choice: keel's block still says what keel decided.
    if _imports_agents(read_text(root / CLAUDE_MD)):
        record.claude = "imports"
        return None
    record.claude, notice = decide(probe(root))
    return notice


def _wanted(kb: Kb, root: Path, record: Record) -> tuple[dict[str, str], str | None]:
    """Return the block body of each file keel owns a block in, and a notice for the user."""
    wanted = {AGENTS_MD: _agents_body(kb)}
    if CLAUDE.name not in kb.config.agents:
        return wanted, None
    notice = _decide(root, record)
    # One file under two names holds one block, and it must not import itself.
    mode = "own" if _linked(root) else record.claude
    wanted[CLAUDE_MD] = _claude_body(kb, mode or "own")
    return wanted, notice


def md_plan(kb: Kb, root: Path, record: Record) -> Plan:
    """Plan AGENTS.md and CLAUDE.md so that each holds one block, and the user's text as it was."""
    wanted, notice = _wanted(kb, root, record)
    plan = Plan(notes=[notice] if notice else [])
    for rel, body in wanted.items():
        if rel == CLAUDE_MD and _linked(root):
            continue  # the AGENTS.md change writes this file too
        old = read_text(root / rel)
        new = put_block(old, body, rel)
        # A file with text and no block is the user's, 1.4.0 files too: keep it, back it up once.
        adds_to_text = bool(old) and find_block(old, rel) is None
        if new != old:
            backup = adds_to_text and rel not in record.touched
            plan.changes.append(Change(rel, old, new, backup=backup))
        if adds_to_text:
            plan.notes.append(
                f"{rel} has the user's own rules, and keel added its block to the end. Compare "
                "the rules in the file with the block, and ask the user about each conflict."
            )
        if rel not in record.touched:
            record.touched.append(rel)
    return plan


def block_status(kb: Kb) -> dict[str, str]:
    """Say for AGENTS.md and CLAUDE.md if keel's block is "ok", "missing", or "changed"."""
    root = kb.home.parent
    wanted, _ = _wanted(kb, root, load_record(root) or Record(kb=kb.home.name))
    status = {}
    for rel in (AGENTS_MD, CLAUDE_MD):
        try:
            found = block_body(read_text(root / rel), rel)
        except KeelError:
            found = "broken"
        if rel not in wanted:
            status[rel] = "ok"
        elif found is None:
            status[rel] = "missing"
        else:
            status[rel] = "ok" if found == wanted[rel].strip("\n") else "changed"
    return status
