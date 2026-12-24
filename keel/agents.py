"""Every AI agent keel supports, in one table: add or remove an agent here and in keel/assets."""

from collections.abc import Mapping
from dataclasses import dataclass

# A write to raw/ that every hook must block; keel doctor sends it in each agent's shape.
PROBE = "raw/keel-doctor-probe.md"


@dataclass(frozen=True)
class Agent:
    name: str  # as listed under agents: in keel.yaml
    label: str
    binary: str
    md_file: str  # the rules file the agent reads at the workspace root
    files: Mapping[str, str]  # path in the KB to the asset file it is written from
    hook_file: str
    settings: tuple[str, ...]  # globs of agent settings that only a person edits
    file_tools: Mapping[str, str]  # tool name to the input field that holds the path
    shell_tools: Mapping[str, str]  # tool name to the input field that holds the command
    patch_tools: Mapping[str, str]  # tool name to the input field that holds a patch
    probe: Mapping[str, object]
    skills_dir: str = ""  # a second copy of the skills, for an agent that skips .agents/skills
    hook_in_hook_folder: bool = False  # the hook runs in the folder of its hook file
    note: str = ""  # a step the user does once, that keel cannot check


CLAUDE = Agent(
    name="claude",
    label="Claude Code",
    binary="claude",
    md_file="CLAUDE.md",
    files={"CLAUDE.md": "CLAUDE.md", ".claude/settings.json": "settings.json"},
    hook_file=".claude/settings.json",
    settings=(".claude/*.json",),
    file_tools={
        "Edit": "file_path",
        "Write": "file_path",
        "MultiEdit": "file_path",
        "NotebookEdit": "notebook_path",
    },
    shell_tools={"Bash": "command"},
    patch_tools={},
    probe={"tool_name": "Write", "tool_input": {"file_path": PROBE}},
    skills_dir=".claude/skills",
)
CODEX = Agent(
    name="codex",
    label="Codex",
    binary="codex",
    md_file="AGENTS.md",
    files={".codex/hooks.json": "codex-hooks.json", ".codex/config.toml": "codex-config.toml"},
    hook_file=".codex/hooks.json",
    settings=(".codex/*",),
    file_tools={},
    shell_tools={"Bash": "command"},
    patch_tools={"apply_patch": "command"},
    probe={"tool_name": "apply_patch", "tool_input": {"command": f"*** Add File: {PROBE}\n"}},
    note="hooks run only after you trust them once with /hooks",
)
ANTIGRAVITY = Agent(
    name="antigravity",
    label="Antigravity",
    binary="agy",
    md_file="AGENTS.md",
    files={".agents/hooks.json": "antigravity-hooks.json"},
    hook_file=".agents/hooks.json",
    settings=(".agents/*.json",),
    file_tools={"write_file": "Path", "edit_file": "Path"},
    shell_tools={"run_command": "CommandLine"},
    patch_tools={},
    probe={"toolCall": {"name": "write_file", "args": {"Path": PROBE}}},
    hook_in_hook_folder=True,
)

REGISTRY: Mapping[str, Agent] = {agent.name: agent for agent in (CLAUDE, CODEX, ANTIGRAVITY)}
AGENTS = tuple(REGISTRY)
FILE_TOOLS = {tool: key for agent in REGISTRY.values() for tool, key in agent.file_tools.items()}
SHELL_TOOLS = {tool: key for agent in REGISTRY.values() for tool, key in agent.shell_tools.items()}
PATCH_TOOLS = {tool: key for agent in REGISTRY.values() for tool, key in agent.patch_tools.items()}
SETTINGS = tuple(glob for agent in REGISTRY.values() for glob in agent.settings)


def agents_named(names: tuple[str, ...]) -> tuple[Agent, ...]:
    """Return the agents for names from keel.yaml, in the order given; unknown names are skipped."""
    return tuple(REGISTRY[name] for name in names if name in REGISTRY)


def md_files(agents: tuple[str, ...], claude: str | None) -> frozenset[str]:
    """Return the workspace .md files that some agent in agents reads.

    claude is how Claude Code loads AGENTS.md: it reads that file too when the mode is "imports"
    or "user", and not when it is "own".
    """
    found = {agent.md_file for agent in agents_named(agents)}
    if CLAUDE.name in agents and claude in {"imports", "user"}:
        found.add("AGENTS.md")
    return frozenset(found)
