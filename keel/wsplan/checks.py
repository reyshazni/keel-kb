"""Problems in the user's workspace files that keel doctor and keel upgrade --check report."""

import json
from pathlib import Path

from keel.errors import KeelError
from keel.kb import Kb
from keel.wsplan.markdown import AGENTS_MD, block_status

CODEX_LIMIT = 32768  # bytes of AGENTS.md that Codex reads
FIX_BLOCK = "keel workspace"


def _settings_off(root: Path) -> bool:
    """Tell if .claude/settings.json turns every hook off. A file that is not JSON says no."""
    path = root / ".claude" / "settings.json"
    try:
        tree = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(tree, dict) and tree.get("disableAllHooks") is True


def findings(kb: Kb) -> list[tuple[str, str]]:
    """Return each problem as (text, fix). Never raises: a broken file is for `workspace.plan`."""
    root = kb.home.parent
    found = []
    try:
        status = block_status(kb)
    except KeelError:
        status = {}  # an unreadable record: doctor reports it from the plan
    for rel, state in status.items():
        if state != "ok":
            word = "is missing" if state == "missing" else "was changed"
            found.append((f"{rel}: keel's block {word}", FIX_BLOCK))
    if _settings_off(root):
        found.append(
            (".claude/settings.json: disableAllHooks is true, so the write guard is off", "")
        )
    if "codex" in kb.config.agents:
        if (root / "AGENTS.override.md").exists():
            found.append(
                ("AGENTS.override.md exists: Codex does not see keel's block in AGENTS.md", "")
            )
        agents = root / AGENTS_MD
        if agents.is_file() and agents.stat().st_size > CODEX_LIMIT:
            found.append(("AGENTS.md is over 32 KiB: Codex does not read all of it", ""))
    return found


def warnings(kb: Kb) -> list[str]:
    """Return one line for each problem with the block and the Codex limits."""
    return [text for text, _ in findings(kb)]
