"""Answer eval: an agent answers with keel, or with only index.md, then a judge grades it.

Run: bench/.work/venv/bin/python -m bench.answers [--setups keel,index] [--types indonesian]
Needs a signed-in `claude` CLI. Calls a cheap model (haiku) once per answer and once per grade.
"""

import argparse
import json
import os
import shutil
import statistics
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TypedDict

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "acme-kb"
QUESTIONS = (REPO / "bench" / "questions.jsonl", REPO / "bench" / "questions_id.jsonl")
OUT = REPO / "bench" / "results" / "answers.json"
MODEL = "haiku"
JUDGE_MODEL = "sonnet"  # haiku graded correct "Not in the KB" replies as wrong
TIMEOUT = 300
WORKERS = 4
# The LLM Wiki pattern: the agent reads index.md, then the pages. No search tool.
INDEX_SCHEMA = """# Wiki

This folder is a wiki. `kb/index.md` lists the pages, and each domain has its own index.
`raw/` holds the original sources, such as CSV files.

To answer a question: read `kb/index.md` first, then open the relevant pages and raw files.
Cite the page path for every claim. If the wiki does not hold the answer, reply exactly:
Not in the KB. Answer in the language the user wrote in.
"""
TOOLS = {
    "keel": ["Read", "Grep", "Glob", "Bash(keel:*)", "Bash(awk:*)", "Bash(wc:*)"],
    "index": ["Read", "Grep", "Glob", "Bash(awk:*)", "Bash(wc:*)"],
}
JUDGE = """Grade one answer from a knowledge base agent.

Question: {q}
Expected answer: {answer}
Reply to grade:
{reply}

CORRECT if the reply gives the expected facts as its answer, in any language or wording. Extra
detail is fine, and so are clearly labeled alternatives next to the expected value, such as
gross and net. WRONG if the expected facts are missing or contradicted. If the expected answer
is "Not in the KB", CORRECT only if the reply says the knowledge base does not hold the answer
and invents none.

Write one line with your reason, then a last line with one word: CORRECT or WRONG."""


class Question(TypedDict):
    type: str
    q: str
    gold: list[str]
    answer: str


class Row(TypedDict):
    setup: str
    type: str
    q: str
    correct: bool
    cited: bool
    tokens: int
    cost_usd: float
    turns: int
    reply: str
    grade: str


def make_setup(name: str, root: Path) -> Path:
    """Copy the demo KB as keel ships it, or only its pages and raw files for the index setup."""
    home = root / name
    if name == "keel":
        shutil.copytree(DEMO, home, ignore=shutil.ignore_patterns(".index"))
        return home
    shutil.copytree(DEMO / "kb", home / "kb")
    shutil.copytree(DEMO / "raw", home / "raw")
    index = home / "kb" / "index.md"
    lines = index.read_text(encoding="utf-8").splitlines()
    index.write_text("\n".join(x for x in lines if "keel" not in x) + "\n", encoding="utf-8")
    (home / "CLAUDE.md").write_text(INDEX_SCHEMA, encoding="utf-8")
    return home


def claude(prompt: str, cwd: Path, tools: list[str], model: str = MODEL) -> dict[str, object]:
    cmd = ["claude", "-p", prompt, "--model", model, "--output-format", "json"]
    # Only the setup's own settings and no MCP servers, so both setups get the same tools.
    cmd += ["--setting-sources", "project,local", "--strict-mcp-config"]
    if tools:
        cmd += ["--allowedTools", *tools]
    env = os.environ | {"PATH": f"{REPO / 'bin'}{os.pathsep}{os.environ['PATH']}"}
    out = subprocess.run(
        cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=TIMEOUT, check=False
    )
    try:
        result: dict[str, object] = json.loads(out.stdout)
    except ValueError:
        return {"result": out.stderr.strip() or out.stdout.strip()}
    return result


def _tokens(result: dict[str, object]) -> int:
    usage = result.get("usage")
    return sum(v for v in usage.values() if isinstance(v, int)) if isinstance(usage, dict) else 0


def grade(row: Row, question: Question, cwd: Path) -> Row:
    """Ask the judge model; its last line is the verdict, the lines above are its reason."""
    prompt = JUDGE.format(q=question["q"], answer=question["answer"], reply=row["reply"])
    text = str(claude(prompt, cwd, [], JUDGE_MODEL).get("result", "")).strip()
    verdict = text.splitlines()[-1].strip("* .").upper() if text else ""
    return row | {"correct": verdict == "CORRECT", "grade": text}


def ask(setup: str, home: Path, question: Question) -> Row:
    result = claude(question["q"], home, TOOLS[setup])
    reply = str(result.get("result", ""))
    gold = question["gold"]
    row = Row(
        setup=setup,
        type=question["type"],
        q=question["q"],
        correct=False,
        cited=all(g in reply for g in gold) if gold else True,
        tokens=_tokens(result),
        cost_usd=float(str(result.get("total_cost_usd", 0) or 0)),
        turns=int(str(result.get("num_turns", 0) or 0)),
        reply=reply,
        grade="",
    )
    return grade(row, question, home.parent)


def table(rows: list[Row]) -> str:
    out = ["| Setup | Type | n | Correct | Cites gold | Tokens (median) | Cost USD (sum) |"]
    out.append("|---|---|---|---|---|---|---|")
    groups = sorted({(r["setup"], r["type"]) for r in rows})
    for setup in sorted({r["setup"] for r in rows}):
        groups.append((setup, "all"))
    for setup, kind in groups:
        sel = [r for r in rows if r["setup"] == setup and kind in {r["type"], "all"}]
        out.append(
            f"| {setup} | {kind} | {len(sel)} | {sum(r['correct'] for r in sel)} "
            f"| {sum(r['cited'] for r in sel)} | {statistics.median(r['tokens'] for r in sel):.0f} "
            f"| {sum(r['cost_usd'] for r in sel):.3f} |"
        )
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setups", default="keel,index")
    parser.add_argument("--types", default="", help="comma list, empty for all")
    parser.add_argument("--regrade", action="store_true", help="grade the saved replies again")
    args = parser.parse_args()
    kinds = {t for t in args.types.split(",") if t}
    questions: list[Question] = [
        json.loads(line)
        for path in QUESTIONS
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    questions = [q for q in questions if not kinds or q["type"] in kinds]
    if args.regrade:
        by_q = {q["q"]: q for q in questions}
        saved: list[Row] = json.loads(OUT.read_text(encoding="utf-8"))["rows"]
        with ThreadPoolExecutor(WORKERS) as pool:
            rows = list(pool.map(lambda r: grade(r, by_q[r["q"]], REPO), saved))
        _save(rows)
        return
    with tempfile.TemporaryDirectory(prefix="keel-answers-") as tmp:
        homes = {s: make_setup(s, Path(tmp)) for s in args.setups.split(",")}
        if "keel" in homes:
            keel = [str(REPO / "bin" / "keel"), "-C", str(homes["keel"]), "index"]
            subprocess.run(keel, capture_output=True, check=False)
        jobs = [(s, h, q) for s, h in homes.items() for q in questions]
        with ThreadPoolExecutor(WORKERS) as pool:
            rows = list(pool.map(lambda job: ask(*job), jobs))
    _save(rows)


def _save(rows: list[Row]) -> None:
    report = {"model": MODEL, "judge": JUDGE_MODEL, "rows": rows}
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(table(rows))


if __name__ == "__main__":
    main()
