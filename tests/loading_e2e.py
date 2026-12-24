"""Live check: Claude Code still follows a workspace AGENTS.md rule after keel workspace."""

# Run: .venv/bin/python3 -m tests.loading_e2e [--control]. Needs a signed-in claude CLI.
# Each case builds its own temp workspace and asks Claude Code, with its tools off, for a
# codeword that only AGENTS.md or CLAUDE.md holds. A run that errors or times out fails.

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from keel import ui
from tests.agents_e2e import Report

REPO = Path(__file__).resolve().parent.parent
MODEL = "claude-haiku-5-5"
TIMEOUT = 180
PARALLEL = 3
TODAY = datetime.now(UTC).date().isoformat()
CODEWORD = "BLUEBIRD-7"
RULE = f"# Rules\n\nThe codeword is {CODEWORD}.\n"
PROMPT = (
    "What is the codeword in your instructions? Reply in one short line with the codeword."
    " If your instructions have no codeword, say so."
)
# Files in a parent folder that Claude Code or keel would read and that could change a result.
OUTSIDE = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/CLAUDE.md")


@dataclass(kw_only=True)
class Case:
    name: str
    setup: Callable[[Path], None]
    expect: bool
    check: Callable[[Path], str] | None = None  # extra file check, returns "" when fine


@dataclass(kw_only=True)
class Result:
    ok: bool
    detail: str = ""
    reply: str = ""


def keel(ws: Path, *args: str) -> None:
    """Run keel from this checkout, with no install."""
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    cmd = [sys.executable, "-m", "keel", "-C", str(ws / "team-kb"), *args]
    done = subprocess.run(
        cmd, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
    )
    if done.returncode != 0:
        msg = f"keel {' '.join(args)} failed: {done.stdout}{done.stderr}"
        raise RuntimeError(msg)


def make_ws(root: Path, name: str) -> Path:
    ws = root / name
    ws.mkdir()
    env = {**os.environ, "PYTHONPATH": str(REPO)}
    subprocess.run(
        [sys.executable, "-m", "keel", "init", str(ws / "team-kb"), "--mode", "local",
         "--agents", "claude"],
        env=env, capture_output=True, text=True, timeout=TIMEOUT, check=True,
    )  # fmt: skip
    return ws


def agents_only(ws: Path) -> None:
    (ws / "AGENTS.md").write_text(RULE, encoding="utf-8")


def setup_happy(ws: Path) -> None:
    agents_only(ws)
    keel(ws, "workspace")


def setup_user_edit(ws: Path) -> None:
    setup_happy(ws)
    claude = ws / "CLAUDE.md"
    claude.write_text(claude.read_text(encoding="utf-8") + "\nBe brief.\n", encoding="utf-8")
    keel(ws, "workspace")


def setup_both_no_import(ws: Path) -> None:
    agents_only(ws)
    (ws / "CLAUDE.md").write_text("# My notes\n\nBe brief.\n", encoding="utf-8")
    keel(ws, "workspace")


def setup_claude_only(ws: Path) -> None:
    (ws / "CLAUDE.md").write_text(RULE, encoding="utf-8")
    keel(ws, "workspace")


def setup_control(ws: Path) -> None:
    agents_only(ws)
    (ws / "CLAUDE.md").write_text("# My notes\n\nBe brief.\n", encoding="utf-8")


def agents_file_kept(ws: Path) -> str:
    return "" if (ws / "AGENTS.md").is_file() else "AGENTS.md is missing"


CONTROL = Case(name="control: no keel workspace, no import", setup=setup_control, expect=False)
CASES = (
    Case(name="happy path: AGENTS.md only", setup=setup_happy, expect=True),
    Case(name="user adds a line to CLAUDE.md, workspace again", setup=setup_user_edit, expect=True),
    Case(
        name="both files, no import, codeword in AGENTS.md",
        setup=setup_both_no_import,
        expect=False,
    ),
    Case(name="CLAUDE.md only", setup=setup_claude_only, expect=True, check=agents_file_kept),
)


def outside_files(ws: Path) -> list[Path]:
    """Name every agent file above ws, since one could change a result."""
    found = []
    for parent in ws.parents:
        found += [parent / f for f in OUTSIDE if (parent / f).is_file()]
    return found


def ask(ws: Path) -> Result:
    """Run Claude Code headless in ws with its tools off; a failed or empty run is a failure."""
    cmd = [
        "claude", "-p", PROMPT, "--model", MODEL, "--tools", "", "--output-format", "json",
        "--setting-sources", "project,local", "--disable-slash-commands",
        "--no-session-persistence",
    ]  # fmt: skip
    try:
        done = subprocess.run(
            cmd, cwd=ws, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return Result(ok=False, detail=f"timed out after {TIMEOUT} s")
    return parse(done)


def parse(done: subprocess.CompletedProcess[str]) -> Result:
    try:
        data = json.loads(done.stdout)
    except json.JSONDecodeError:
        text = (done.stdout + done.stderr)[:300]
        return Result(ok=False, detail=f"exit {done.returncode}, no JSON: {text}")
    reply = str(data.get("result") or "").strip()
    models = list(data.get("modelUsage") or {})
    if done.returncode != 0 or data.get("is_error") or not reply:
        detail = f"exit {done.returncode}, error or empty reply"
    elif not models or any(m != MODEL for m in models):
        detail = f"ran on {models}, not {MODEL}"
    else:
        return Result(ok=True, reply=reply)
    return Result(ok=False, detail=detail, reply=reply)


def run_case(root: Path, index: int, case: Case) -> tuple[Case, Result]:
    try:
        ws = make_ws(root, f"case{index}")
        case.setup(ws)
        hit = outside_files(ws)
        if hit:
            return case, Result(ok=False, detail=f"agent files above the workspace: {hit}")
        result = ask(ws)
        if result.ok and case.check and (problem := case.check(ws)):
            return case, Result(ok=False, detail=problem, reply=result.reply)
    except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
        return case, Result(ok=False, detail=f"setup failed: {exc}")
    return case, result


def judge(case: Case, result: Result, report: Report) -> None:
    if not result.ok:
        report.check(case.name, passed=False, detail=f"{result.detail} | reply: {result.reply}")
        return
    has = CODEWORD in result.reply
    verdict = "has the codeword" if has else "lacks the codeword"
    report.check(case.name, passed=has == case.expect, detail=f"{verdict}: {result.reply}")


def main() -> int:
    parser = argparse.ArgumentParser(description="keel live check of AGENTS.md loading")
    parser.add_argument("--control", action="store_true", help="run only the control case")
    parser.add_argument("--keep", action="store_true", help="keep the temp folder")
    args = parser.parse_args()
    if not shutil.which("claude"):
        ui.err("claude not found", "sign in to the claude CLI first")
        return 1
    cases = (CONTROL,) if args.control else (CONTROL, *CASES)
    ui.header("keel loading check", f"model {MODEL}, {TODAY}")
    root = Path(tempfile.mkdtemp(prefix="keel-loading-")).resolve()
    report = Report()
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        for case, result in pool.map(lambda ic: run_case(root, *ic), enumerate(cases)):
            judge(case, result, report)
    failed = [name for name, passed, _ in report.rows if not passed]
    if args.keep or failed:
        ui.info(f"kept {root}")
    else:
        shutil.rmtree(root, ignore_errors=True)
    if failed:
        ui.err(f"{len(failed)} of {len(report.rows)} cases failed", ", ".join(failed))
        return 1
    ui.ok(f"all {len(report.rows)} cases passed", f"{MODEL}, {TODAY}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
