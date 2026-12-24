"""The agent settings files at the workspace root: keel merges its entries into the user's."""

import json
from pathlib import Path
from typing import Any

from keel.agents import CLAUDE, REGISTRY, Agent, agents_named
from keel.errors import KeelError
from keel.kb import Kb
from keel.own.legacy import RETIRED, legacy_names
from keel.own.merge import adopt, merge_settings, unmerge_settings
from keel.own.record import Record
from keel.own.safeio import read_text
from keel.project import GUARD_HOOK, Change, managed_files, outside_link
from keel.wsplan import Plan
from keel.wsplan.markdown import kept_note

HOOK = f"keel {GUARD_HOOK}"  # the command in the KB asset, before it is pointed at the KB
# Settings the guard keeps from the agent. AGENTS.md and CLAUDE.md are not here: both edit those.
ROOT_RULES = [
    "Edit(/.claude/settings.json)",
    "Edit(/.claude/settings.local.json)",
    "Edit(/.claude/skills/kb-*/**)",
    "Edit(/.codex/**)",
    "Edit(/.agents/**)",
    "Edit(/.mcp.json)",
    "Edit(/.keel/**)",
]


def _template(kb: Kb, agent: Agent, name: str | None = None) -> dict[str, Any]:
    """Return what keel wants in the agent's settings file, pointed at the KB folder."""
    name = name or kb.home.name
    hook = f"keel -C {name} {GUARD_HOOK}"
    asset = managed_files(kb.config.mode, (agent.name,))[agent.hook_file]

    def walk(node: Any) -> Any:  # noqa: ANN401
        if isinstance(node, dict):
            return {key: walk(value) for key, value in node.items()}
        if isinstance(node, list):
            return [walk(value) for value in node]
        if isinstance(node, str):
            return hook if node == HOOK else node.replace("Edit(/", f"Edit(/{name}/", 1)
        return node

    template: dict[str, Any] = walk(json.loads(asset))
    if agent is CLAUDE:
        template["permissions"]["deny"] += ROOT_RULES
    return template


def _dump(tree: dict[str, Any]) -> str:
    """Return the JSON text, with text as it is unless that cannot be UTF-8, else as escapes."""
    text = json.dumps(tree, indent=2, ensure_ascii=False) + "\n"
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return json.dumps(tree, indent=2) + "\n"
    return text


def _parse(rel: str, text: str) -> dict[str, Any] | None:
    if not text.strip():
        return None
    try:
        text.encode("utf-8")  # a raw byte that is not UTF-8 is not JSON, whatever json.loads says
        data = json.loads(text)
    except ValueError as err:
        msg = f"{rel} is not valid JSON, so keel cannot merge into it. Fix it, then run keel again"
        raise KeelError(msg) from err
    if not isinstance(data, dict):
        msg = f"{rel} does not hold a JSON object, so keel cannot merge into it"
        raise KeelError(msg)
    return data


def _holds_data(node: Any) -> bool:  # noqa: ANN401
    """Tell if the tree holds a value besides empty lists and dicts."""
    if isinstance(node, dict):
        return any(_holds_data(v) for v in node.values())
    if isinstance(node, list):
        return any(_holds_data(v) for v in node)
    return True


def _owned(rel: str, record: Record) -> list[dict[str, Any]]:
    """Return the entries keel recorded in the file. A record edited by hand can hold junk."""
    return [
        e for e in record.added.get(rel, []) if isinstance(e, dict) and {"at", "value"} <= e.keys()
    ]


def _legacy_templates(kb: Kb, root: Path, agent: Agent, text: str) -> list[dict[str, Any]]:
    """Return what keel 1.4.0 wrote for this file, under the current KB name and any old one."""
    # A file or link that leaves the workspace can hold another workspace's name and guard.
    mds = [read_text(root / n) for n in ("AGENTS.md", "CLAUDE.md") if not outside_link(root, n)]
    shared = outside_link(root, agent.hook_file)
    names = {kb.home.name} | legacy_names(mds, "" if shared else text)
    return [_template(kb, agent, n) for n in sorted(names)] + [RETIRED.get(agent.hook_file, {})]


def _removal_plan(kb: Kb, root: Path, record: Record, plan: Plan) -> None:
    """Take keel's entries out of the settings file of each agent no longer in keel.yaml."""
    for agent in REGISTRY.values():
        rel = agent.hook_file
        if agent.name in kb.config.agents or not (record.legacy or rel in record.added):
            continue  # a file that keel never recorded stays: keel cannot tell who wrote it
        old = read_text(root / rel)
        try:
            user = _parse(rel, old)
        except KeelError as err:
            plan.notes.append(f"{err}. keel did not remove its entries from {rel}")
            continue
        owned, keeps = _owned(rel, record), bool(user)
        if record.legacy:
            owned, keeps = adopt(user or {}, _legacy_templates(kb, root, agent, old))
        tree = unmerge_settings(user or {}, owned)
        if user and tree != user and (target := outside_link(root, rel)):
            record.added[rel] = owned  # another workspace can use the file: it and its entries stay
            plan.notes.append(kept_note(rel, target, "entries"))
            continue
        if user and tree != user:  # a file that keel takes nothing out of stays as it is
            # A linked file stays, so it holds an empty object instead of being deleted.
            linked = (root / rel).is_symlink()
            new = _dump(tree) if tree or linked else ""
            backup = keeps and record.legacy and rel not in record.touched
            plan.changes.append(Change(rel, old, new, backup=backup))
        record.added.pop(rel, None)


def settings_plan(kb: Kb, root: Path, record: Record) -> Plan:
    """Plan each agent's settings file: the user's entries stay, keel's are added once."""
    plan = Plan()
    _removal_plan(kb, root, record, plan)
    for agent in agents_named(kb.config.agents):
        rel = agent.hook_file
        path = root / rel
        old = read_text(path)
        user = _parse(rel, old)
        owned = _owned(rel, record)
        template = _template(kb, agent)
        # A file needs a backup only if it holds more than keel's entries (1.4.0 files: via adopt).
        if record.legacy:
            owned, keeps = adopt(user or {}, _legacy_templates(kb, root, agent, old))
        else:
            keeps = user is not None and _holds_data(unmerge_settings(user, owned))
        tree, added = merge_settings(user, template, owned, rel)
        record.added[rel] = added
        if tree != user:
            first = keeps and rel not in record.touched
            new = _dump(tree)
            plan.changes.append(Change(rel, old, new, backup=first))
            if first:
                record.touched.append(rel)
        if target := outside_link(root, rel):
            plan.notes.append(
                f"{rel} is a link to {target}, outside this workspace. keel merged into that "
                "file, and other projects that use it get keel's entries too."
            )
    return plan
