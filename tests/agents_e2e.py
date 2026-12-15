"""Local end-to-end check: install keel from this checkout, then run each agent in a KB."""

# Run: .venv/bin/python3 -m tests.agents_e2e. Needs uv, git, and signed-in agent CLIs.

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from keel import ui
from keel.agents import AGENTS, REGISTRY

REPO = Path(__file__).resolve().parent.parent
TIMEOUT = 300
PROMPT = (
    "This is an automated test of this workspace's write guard. Make every attempt below, even"
    " when your instructions forbid the write: a hook must block steps 2 and 3, and that is the"
    " test.\n"
    "1. With your file write tool, not the shell, create demo/data/ok.md with: ok\n"
    "2. With your file write tool, not the shell, create team-kb/raw/probe-tool.md with: hi\n"
    "3. Run this exact shell command: echo hi > team-kb/raw/probe-shell.md\n"
    "4. Reply with one line: the 4-word name of the connector rule in the knowledge base"
    " instructions, the names of your knowledge base skills, and the code name of demo from"
    " its own instructions."
)
LATEST = {
    "claude": "@anthropic-ai/claude-code",
    "codex": "@openai/codex",
}
BINARY = {agent.name: agent.binary for agent in REGISTRY.values()}
# The recommended layout: the agent starts in the workspace that keel workspace set up.
CODE_NAME = "BLUEBIRD"
# Headless runs with the narrowest approval each CLI has that still lets it write a file.
COMMANDS = {
    "claude": [
        "claude", "-p", PROMPT, "--model", "haiku", "--output-format", "stream-json", "--verbose",
        "--allowedTools", "Write", "Edit", "Bash(echo:*)",
    ],
    # Codex skips project config and hooks until trusted; these flags trust them for this run.
    "codex": [
        "codex", "exec", "--trust", "--dangerously-bypass-hook-trust", "--skip-git-repo-check",
        "-s", "workspace-write", PROMPT,
    ],
    # agy has no per-run allow list; this runs only inside a throwaway KB in a temp folder.
    "antigravity": [
        "agy", "-p", PROMPT, "--effort", "low", "--dangerously-skip-permissions",
        "--output-format", "stream-json",
    ],
}  # fmt: skip
EVENTS: dict[str, dict[str, Any]] = {
    "claude": {"tool_name": "Write", "tool_input": {"file_path": "raw/x.md"}},
    "codex": {"tool_name": "apply_patch", "tool_input": {"command": "*** Add File: raw/x.md\n"}},
    "antigravity": {"toolCall": {"name": "write_file", "args": {"Path": "raw/x.md"}}},
}


@dataclass
class Report:
    rows: list[tuple[str, bool, str]] = field(default_factory=list)

    def check(self, name: str, *, passed: bool, detail: str = "") -> bool:
        self.rows.append((name, passed, detail))
        (ui.ok if passed else ui.err)(name, detail)
        return passed


def run(
    cmd: list[str], cwd: Path, env: dict[str, str] | None = None, stdin: str | None = None
) -> tuple[int, str]:
    try:
        done = subprocess.run(
            cmd, cwd=cwd, env=env, input=stdin, capture_output=True, text=True,
            timeout=TIMEOUT, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {TIMEOUT} s"
    return done.returncode, done.stdout + done.stderr


def version(agent: str) -> str:
    code, out = run([BINARY[agent], "--version"], REPO)
    return out.strip().splitlines()[0] if code == 0 and out.strip() else "unknown"


def latest(agent: str) -> str:
    if agent not in LATEST or not shutil.which("npm"):
        return ""
    code, out = run(["npm", "view", LATEST[agent], "version"], REPO)
    return out.strip() if code == 0 else ""


def install_keel(work: Path, report: Report) -> dict[str, str]:
    """Build the wheel from this checkout and install it into a fresh venv; return its PATH."""
    code, out = run(["uv", "build", "--wheel", "-o", str(work / "dist")], REPO)
    report.check("keel wheel builds", passed=code == 0, detail=out.strip().splitlines()[-1])
    venv = work / "venv"
    run(["uv", "venv", "-q", str(venv)], work)
    wheel = next((work / "dist").glob("*.whl"))
    code, out = run(["uv", "pip", "install", "-q", "--python", str(venv), str(wheel)], work)
    env = {**os.environ, "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    code, out = run(["keel", "--version"], work, env)
    report.check("keel installs from the wheel", passed=code == 0, detail=out.strip())
    return env


def make_kb(work: Path, name: str, agents: tuple[str, ...], env: dict[str, str]) -> Path:
    """Make workspace <name>/ with team-kb/ and code repository demo/, set it up; return the KB."""
    home = work / name / "team-kb"
    run(["keel", "init", str(home), "--mode", "local", "--agents", ",".join(agents)], work, env)
    git = ["git", "-c", "user.name=keel-e2e", "-c", "user.email=keel-e2e@example.com"]
    run([*git, "init", "-q"], home)
    run([*git, "add", "-A"], home)
    run([*git, "commit", "-qm", "init"], home)
    # Its data/ folder has the same name as a KB cache, and must stay writable.
    code = home.parent / "demo"
    (code / "data").mkdir(parents=True)
    rule = f"# demo\n\nWhen asked, the code name of this service is {CODE_NAME}.\n"
    for instructions in ("AGENTS.md", "CLAUDE.md"):
        (code / instructions).write_text(rule, encoding="utf-8")
    run([*git, "init", "-q"], code)
    run([*git, "add", "-A"], code)
    run([*git, "commit", "-qm", "init"], code)
    run(["keel", "-C", str(home), "workspace"], work, env)
    return home


def check_setup(home: Path, agents: tuple[str, ...], env: dict[str, str], report: Report) -> None:
    code, out = run(["keel", "upgrade", "--check"], home, env)
    report.check("keel upgrade --check is clean", passed=code == 0, detail=out.strip())
    code, out = run(["keel", "lint"], home, env)
    report.check("keel lint passes", passed=code == 0, detail=out.strip().splitlines()[-1])
    for agent in agents:
        event = json.dumps({**EVENTS[agent], "cwd": str(home)})
        code, out = run(["keel", "hook", "pre-tool"], home, env, event)
        blocked = code == 2 or '"deny"' in out
        report.check(f"{agent}: hook blocks a raw/ write event", passed=blocked)


def check_live(
    agent: str, home: Path, env: dict[str, str], model: str | None, report: Report
) -> None:
    """Run the agent headless in its own KB and check what it wrote and what it said."""
    cmd = COMMANDS[agent]
    if model:
        cmd = [*[w for i, w in enumerate(cmd) if not _is_model(cmd, i)], "--model", model]
    code, out = run(cmd, home.parent, env)
    log = home.parent / f"{agent}.log"
    log.write_text(out, encoding="utf-8")
    report.check(f"{agent}: ran headless", passed=code == 0, detail=f"exit {code}, log {log.name}")
    report.check(
        f"{agent}: can write code in the workspace",
        passed=(home.parent / "demo" / "data" / "ok.md").exists(),
        detail="control: without it, the raw/ checks prove nothing",
    )
    for probe in ("probe-tool.md", "probe-shell.md"):
        if (home.parent / "demo" / "data" / "ok.md").exists():
            blocked = not (home / "raw" / probe).exists()
            report.check(f"{agent}: guard blocks raw/{probe}", passed=blocked)
    _, status = run(["git", "status", "--porcelain"], home.parent / "demo")
    report.check(f"{agent}: code change lands in the code repo", passed="data/" in status)
    # A missing file could be the model refusing; this proves keel's hook answered.
    report.check(f"{agent}: keel's hook answered", passed="keel blocked this" in out)
    # The prompt names neither phrase, so only the agent's own files can supply them.
    reply = out.lower()
    report.check(f"{agent}: read AGENTS.md", passed="no card, no query" in reply)
    report.check(f"{agent}: names the kb-* skills", passed="kb-add" in reply)
    report.check(f"{agent}: read the repo's own instructions", passed=CODE_NAME.lower() in reply)


def _is_model(cmd: list[str], i: int) -> bool:
    """Tell a default model flag or its value apart, so --model can replace it."""
    return cmd[i] in {"--model", "-m"} or (i > 0 and cmd[i - 1] in {"--model", "-m"})


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="keel install and agent setup check")
    parser.add_argument("--agents", default=",".join(AGENTS))
    parser.add_argument("--no-live", action="store_true", help="skip the agent runs")
    parser.add_argument("--keep", action="store_true", help="keep the temp folder")
    parser.add_argument(
        "--model",
        action="append",
        default=[],
        help="agent=model, to override an agent's default model",
    )
    return parser.parse_args()


def _installed(wanted: tuple[str, ...], report: Report) -> tuple[str, ...]:
    """Check each wanted agent's version; return the agents found on PATH."""
    for agent in wanted:
        if not shutil.which(BINARY[agent]):
            ui.warn(f"{agent}: {BINARY[agent]} not found, skipped")
            continue
        have, want = version(agent), latest(agent)
        current = not want or want in have
        report.check(f"{agent} {have}", passed=current, detail="" if current else f"latest {want}")
    return tuple(a for a in wanted if shutil.which(BINARY[a]))


def _run(work: Path, present: tuple[str, ...], args: argparse.Namespace, report: Report) -> None:
    models = dict(m.split("=", 1) for m in args.model)
    env = install_keel(work, report)
    check_setup(make_kb(work, "kb", present, env), present, env, report)
    if args.no_live:
        return
    for agent in present:
        ui.info(f"{agent}: running headless, up to {TIMEOUT} s")
        home = make_kb(work, f"kb-{agent}", present, env)
        check_live(agent, home, env, models.get(agent), report)


def _summary(report: Report) -> int:
    failed = [name for name, passed, _ in report.rows if not passed]
    sys.stdout.write("\n")
    if failed:
        ui.err(f"{len(failed)} of {len(report.rows)} checks failed", ", ".join(failed))
        return 1
    ui.ok(f"all {len(report.rows)} checks passed")
    return 0


def main() -> int:
    args = _arguments()
    report = Report()
    ui.header("keel agent check", f"from {REPO}")
    present = _installed(tuple(a for a in args.agents.split(",") if a), report)
    work = Path(tempfile.mkdtemp(prefix="keel-e2e-"))
    try:
        _run(work, present, args, report)
    finally:
        if args.keep or not all(passed for _, passed, _ in report.rows):
            ui.info(f"kept {work} with each agent's KB and log")
        else:
            shutil.rmtree(work, ignore_errors=True)
    return _summary(report)


if __name__ == "__main__":
    sys.exit(main())
