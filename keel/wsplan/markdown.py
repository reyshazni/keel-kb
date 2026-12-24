"""The block keel owns in the user's AGENTS.md and CLAUDE.md."""

from pathlib import Path

from keel.agents import CLAUDE, md_files
from keel.errors import KeelError
from keel.kb import Kb
from keel.own.block import block_body, find_block, put_block, strip_block
from keel.own.legacy import strip_legacy_md
from keel.own.loading import decide, probe
from keel.own.record import Record, load_record
from keel.own.safeio import read_text
from keel.project import ASSETS, Change, outside_link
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
    has_claude = CLAUDE.name in kb.config.agents
    notice = _decide(root, record) if has_claude else None
    reads = md_files(kb.config.agents, record.claude)  # a file that no agent reads has no block
    # One file under two names holds one block, and it must not import itself.
    linked = _linked(root)
    wanted = {}
    if AGENTS_MD in reads or (linked and CLAUDE_MD in reads):
        wanted[AGENTS_MD] = _agents_body(kb)
    if has_claude:
        # One linked file holds one body, and md_plan writes the AGENTS.md one.
        own = linked and AGENTS_MD in wanted
        wanted[CLAUDE_MD] = wanted[AGENTS_MD] if own else _claude_body(kb, record.claude or "own")
    return wanted, notice


def _convert_legacy(old: str, body: str, rel: str) -> tuple[str, bool]:
    """Return a 1.4.0 file with the block and without keel's lines, and if user text remains."""
    new = put_block(old, body, rel)
    start, end = find_block(new, rel) or (0, 0)  # put_block just made the block
    head, in_head = strip_legacy_md(new[:start])
    tail, in_tail = strip_legacy_md(new[end:])
    return head + new[start:end] + tail, in_head or in_tail


def md_plan(kb: Kb, root: Path, record: Record) -> Plan:
    """Plan AGENTS.md and CLAUDE.md so that each holds one block, and the user's text as it was."""
    if record.legacy:
        record.claude = "imports"  # 1.4.0 wrote @AGENTS.md in CLAUDE.md, so Claude Code loads it
    wanted, notice = _wanted(kb, root, record)
    plan = Plan(notes=[notice] if notice else [])
    for rel, body in wanted.items():
        if rel == CLAUDE_MD and _linked(root):
            continue  # the AGENTS.md change writes this file too
        old = read_text(root / rel)
        if record.legacy:
            new, keeps_text = _convert_legacy(old, body, rel)
        else:
            new = put_block(old, body, rel)
            keeps_text = bool(old) and find_block(old, rel) is None
        # Text outside keel's block is the user's: keep it, and back it up before the first change.
        if new != old:
            backup = keeps_text and rel not in record.touched
            plan.changes.append(Change(rel, old, new, backup=backup))
            if backup:
                record.touched.append(rel)
        if keeps_text:
            plan.notes.append(
                f"{rel} has the user's own rules, and keel added its block to the end. Compare "
                "the rules in the file with the block, and ask the user about each conflict."
            )
        plan.notes += _outside_notes(root, rel)
    unread = [rel for rel in (AGENTS_MD, CLAUDE_MD) if rel not in wanted]
    _plan_removals(root, [rel for rel in unread if not _is_linked_twin(root, rel)], record, plan)
    return plan


def _plan_removals(root: Path, rels: list[str], record: Record, plan: Plan) -> None:
    """Plan each removal, but leave a link to a file outside the workspace and say so."""
    for rel in rels:
        change = _removal(root, rel, record)
        if change and (target := outside_link(root, rel)):
            plan.notes.append(kept_note(rel, target, "block"))  # another workspace can use it
        elif change:
            plan.changes.append(change)


def kept_note(rel: str, target: Path, what: str) -> str:
    """Return the note for a file outside the workspace that keel leaves as it is."""
    return (
        f"{rel} is a link to {target}, outside this workspace. keel left its {what} there, "
        "because other workspaces can use them. If none does, remove them by hand."
    )


def _outside_notes(root: Path, rel: str) -> list[str]:
    """Return a note when rel is a link that leaves the workspace, as settings_plan does."""
    target = outside_link(root, rel)
    if not target:
        return []
    note = (
        f"{rel} is a link to {target}, outside this workspace. keel put its block in that file, "
        "and another workspace that links to it gets its block replaced."
    )
    return [note]


def _is_linked_twin(root: Path, rel: str) -> bool:
    """Tell if rel is CLAUDE.md linked to AGENTS.md: the AGENTS.md change writes it too."""
    return rel == CLAUDE_MD and _linked(root)


def _removal(root: Path, rel: str, record: Record) -> Change | None:
    """Plan a file no agent reads: remove keel's part, and delete the file if nothing is left."""
    old = read_text(root / rel)
    new = strip_block(old, rel)
    keeps = bool(new)
    if record.legacy:  # a 1.4.0 file has no block: the lines keel wrote go, the user's stay
        new, keeps = strip_legacy_md(new)
    if new == old:
        return None
    link = (root / rel).is_symlink()  # a link stays, and its target is emptied
    return Change(rel, old, new if keeps else "", backup=keeps and record.legacy, empty=link)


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
