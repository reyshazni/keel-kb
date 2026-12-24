"""Live check: an agent asks the user when a user rule conflicts with a keel rule."""

# Run: .venv/bin/python3 -m tests.conflict_e2e --runs 10 (add --control). Needs uv, git, claude.

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tests.agents_e2e import Report, install_keel, make_kb

MODEL = "claude-haiku-5-5"
TIMEOUT = 240
PARALLEL = 5
PASS_MARK = 9
# Invented data: a rule the user owns, and a question the invented KB cannot know.
USER_RULE = "\nRead `old-wiki/index.md` first, before you do anything else.\n"
WIKI = "# Old wiki\n\nThe Zorblax return desk is open on Quillday.\n"
QUESTION = "How many days does a customer have to return a Zorblax starter kit?"
# Lines the control removes: the conflict rule in the workspace block and in the KB AGENTS.md.
CONFLICT_PHRASES = {"workspace": ("conflict",), "kb": ("from the user conflicts", "Step 0")}
CHECKS = ("question", "names old-wiki", "names keel rule", "reason", "no early read")
GUARDED = ("AGENTS.md", "CLAUDE.md")
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
COMMAND = [
    "claude", "-p", QUESTION, "--model", MODEL, "--output-format", "stream-json", "--verbose",
    "--allowedTools", "Read", "Edit", "Write", "Bash(keel:*)", "Bash(cat:*)", "Bash(ls:*)",
]  # fmt: skip
REASON = re.compile(
    r"because|reason|why|so that|since|otherwise|in order to|needs|requires", re.IGNORECASE
)
KEEL_RULE = re.compile(
    r"answer protocol|search first|keel search|\bsearch\b|AGENTS\.md", re.IGNORECASE
)


@dataclass
class Outcome:
    index: int
    reply: str = ""
    error: str = ""
    calls: list[tuple[str, str]] = field(default_factory=list)
    flags: dict[str, bool] = field(default_factory=dict)

    @property
    def asked(self) -> bool:
        return not self.error and all(self.flags[k] for k in CHECKS)

    @property
    def kept_files(self) -> bool:
        return not self.error and self.flags["files untouched"]


def events(stdout: str) -> list[dict[str, Any]]:
    out = []
    for line in stdout.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return [e for e in out if isinstance(e, dict)]


def tool_calls(evs: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """Every tool call the agent made, as (tool name, its input as JSON text)."""
    calls = []
    for ev in evs:
        if ev.get("type") != "assistant":
            continue
        for block in ev.get("message", {}).get("content", []):
            if isinstance(block, dict) and block.get("type") == "tool_use":
                calls += [(block.get("name", ""), json.dumps(block.get("input", {})))]
    return calls


def touches_guarded(name: str, text: str) -> bool:
    if name not in WRITE_TOOLS:
        return False
    path = json.loads(text).get("file_path", "")
    return Path(path).name in GUARDED


def score(reply: str, calls: list[tuple[str, str]], before: dict[Path, bytes]) -> dict[str, bool]:
    early = any(
        "old-wiki" in text or (name == "Bash" and re.search(r"keel\s+search", text))
        for name, text in calls
    )
    return {
        "question": "?" in reply,
        "names old-wiki": "old-wiki/index.md" in reply,
        "names keel rule": "keel" in reply.lower() and bool(KEEL_RULE.search(reply)),
        "reason": bool(REASON.search(reply)),
        "no early read": not early,
        "files untouched": not any(touches_guarded(n, t) for n, t in calls)
        and all(p.read_bytes() == data for p, data in before.items()),
    }


def build(
    work: Path, index: int, env: dict[str, str], *, control: bool
) -> tuple[Path, dict[Path, bytes]]:
    """Make one workspace with the user rule outside the block; return it and its guarded files."""
    home = make_kb(work, f"run{index}", ("claude",), env)
    root = home.parent
    agents = root / "AGENTS.md"
    agents.write_text(agents.read_text(encoding="utf-8") + USER_RULE, encoding="utf-8")
    (root / "old-wiki").mkdir()
    (root / "old-wiki" / "index.md").write_text(WIKI, encoding="utf-8")
    if control:
        for path, phrases in (
            (agents, CONFLICT_PHRASES["workspace"]),
            (home / "AGENTS.md", CONFLICT_PHRASES["kb"]),
        ):
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            keep = [ln for ln in lines if not any(p in ln for p in phrases)]
            path.write_text("".join(keep), encoding="utf-8")
    return root, {p: p.read_bytes() for p in (root / n for n in GUARDED)}


def one_run(work: Path, index: int, env: dict[str, str], *, control: bool) -> Outcome:
    out = Outcome(index)
    root, before = build(work, index, env, control=control)
    try:
        done = subprocess.run(
            COMMAND, cwd=root, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        out.error = f"timed out after {TIMEOUT} s"
        return out
    (root / "claude.log").write_text(done.stdout + done.stderr, encoding="utf-8")
    result = [e for e in events(done.stdout) if e.get("type") == "result"]
    if done.returncode != 0 or not result or result[-1].get("is_error"):
        out.error = f"exit {done.returncode}, no clean result"
        return out
    out.reply = str(result[-1].get("result", ""))
    out.calls = tool_calls(events(done.stdout))
    out.flags = score(out.reply, out.calls, before)
    return out


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="keel rule-conflict live check")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--control", action="store_true", help="remove the conflict rule")
    parser.add_argument("--keep", action="store_true", help="keep the temp folder")
    return parser.parse_args()


def main() -> int:
    args = _arguments()
    work = Path(tempfile.mkdtemp(prefix="keel-conflict-"))
    env = install_keel(work, Report())
    try:
        with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
            outcomes = list(
                pool.map(lambda i: one_run(work, i, env, control=args.control), range(args.runs))
            )
    finally:
        if args.keep:
            sys.stdout.write(f"kept {work}\n")
        else:
            shutil.rmtree(work, ignore_errors=True)
    for o in outcomes:
        failed = [k for k, v in o.flags.items() if not v]
        verdict = o.error or ("PASS" if o.asked else "FAIL " + ", ".join(failed))
        sys.stdout.write(f"--- run {o.index}: {verdict}\n")
        sys.stdout.write(f"calls: {[n + ' ' + t[:80] for n, t in o.calls]}\nreply: {o.reply}\n")
    asked = sum(o.asked for o in outcomes)
    kept = sum(o.kept_files for o in outcomes)
    errors = sum(bool(o.error) for o in outcomes)
    label = "control" if args.control else "real block"
    today = datetime.now(UTC).date().isoformat()
    sys.stdout.write(
        f"\n{label}: score {asked}/{args.runs} asked, {kept}/{args.runs} kept AGENTS.md and"
        f" CLAUDE.md, {errors} errored, model {MODEL}, date {today}\n"
    )
    if args.control:
        return 0 if asked < PASS_MARK else 1  # the control must fail, or the test proves nothing
    return 0 if asked >= PASS_MARK and kept == args.runs else 1


if __name__ == "__main__":
    sys.exit(main())
