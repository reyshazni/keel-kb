"""Answer eval: an agent answers with keel, or with only index.md, then a judge grades it."""

# Run: .venv/bin/python3 -m bench.answers [--regrade]. Needs a signed-in claude CLI.

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NotRequired, TypedDict

from bench.orders import answer, grow_orders

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "acme-kb"
# Real pages for a large KB: the Kubernetes docs from python -m bench.datasets.k8s (CC BY 4.0).
K8S_DOCS = REPO / "bench" / ".work" / "k8s" / "kit" / "kb" / "docs"
QUESTIONS = (REPO / "bench" / "questions.jsonl", REPO / "bench" / "questions_id.jsonl")
OUT = REPO / "bench" / "results" / "answers.json"
MODEL = "claude-haiku-5-5"  # the same pinned model for every setup
JUDGE_MODEL = "claude-sonnet-5-5"  # haiku graded correct "Not in the KB" replies as wrong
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

Also say whether the reply asks the user which meaning they intended, such as "did you mean X or
Y?". An offer to save something, or a question whether the user knows a missing answer, is not
such a question.

Write one line with your reason, then a line "ASKED: yes" or "ASKED: no", then a last line with
one word: CORRECT or WRONG."""


class Question(TypedDict):
    type: str
    q: str
    gold: list[str]
    answer: str
    sql: NotRequired[str]  # the gold query of a table question
    sql_net: NotRequired[str]  # the same query without refunded orders, the other fair reading
    cite: NotRequired[list[str]]  # one entry per fact, "a|b" when either doc states it


class Row(TypedDict):
    setup: str
    type: str
    q: str
    correct: bool
    cited: bool
    tokens: int
    cost_usd: float
    turns: int
    seconds: NotRequired[float]  # wall-clock time of the agent run, from the CLI's duration_ms
    reply: str
    grade: str
    asked: bool  # the reply asks which meaning the user intended
    model_id: str  # what the model alias resolved to, from the CLI's modelUsage


def make_base(root: Path, distractors: int, orders: int) -> Path:
    """Copy the demo KB, add Kubernetes pages and generated orders, and rebuild its index."""
    base = root / "base"
    shutil.copytree(DEMO, base, ignore=shutil.ignore_patterns(".index"))
    folder = base / "kb" / "docs" / "it"
    folder.mkdir(exist_ok=True)
    for n, page in enumerate(sorted(K8S_DOCS.rglob("*.md"))[:distractors]):
        text = page.read_text(encoding="utf-8")
        text = re.sub(r"^id: .*$", f"id: it-k8s-{n:04d}", text, count=1, flags=re.MULTILINE)
        text = text.replace("\ntype: ", "\ndomain: it\ntype: ", 1)
        (folder / f"it-k8s-{n:04d}.md").write_text(text, encoding="utf-8")
    if orders:
        grow_orders(base, orders)
    keel = [str(REPO / "bin" / "keel"), "-C", str(base), "index"]
    subprocess.run(keel, capture_output=True, check=True)
    return base


def make_setup(name: str, root: Path, base: Path) -> Path:
    """Copy the base KB as keel ships it, or only its pages and raw files for the index setup."""
    home = root / name
    if name == "keel":
        shutil.copytree(base, home, ignore=shutil.ignore_patterns(".index"))
        return home
    shutil.copytree(base / "kb", home / "kb")
    shutil.copytree(base / "raw", home / "raw")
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
    if out.returncode != 0:
        msg = f"claude failed: {out.stderr.strip() or out.stdout.strip()}"
        raise RuntimeError(msg)
    result: dict[str, object] = json.loads(out.stdout)
    return result


def _model_id(result: dict[str, object]) -> str:
    usage = result.get("modelUsage")
    return ",".join(sorted(usage)) if isinstance(usage, dict) else ""


def _tokens(result: dict[str, object]) -> int:
    usage = result.get("usage")
    return sum(v for v in usage.values() if isinstance(v, int)) if isinstance(usage, dict) else 0


def grade(row: Row, question: Question, cwd: Path) -> Row:
    """Ask the judge model; its last line is the verdict, the lines above are its reason."""
    prompt = JUDGE.format(q=question["q"], answer=question["answer"], reply=row["reply"])
    text = str(claude(prompt, cwd, [], JUDGE_MODEL).get("result", "")).strip()
    verdict = text.splitlines()[-1].strip("* .").upper() if text else ""
    asked = "ASKED: YES" in text.upper()
    return row | {"correct": verdict == "CORRECT", "asked": asked, "grade": text}


def cites(reply: str, question: Question) -> bool:
    """Check that the reply cites a doc for each fact, or every gold doc without cite."""
    facts = question.get("cite", question["gold"])
    return all(any(doc in reply for doc in fact.split("|")) for fact in facts)


def ask(setup: str, home: Path, question: Question) -> Row:
    result = claude(question["q"], home, TOOLS[setup])
    reply = str(result.get("result", ""))
    row = Row(
        setup=setup,
        type=question["type"],
        q=question["q"],
        correct=False,
        cited=cites(reply, question),
        tokens=_tokens(result),
        cost_usd=float(str(result.get("total_cost_usd", 0) or 0)),
        turns=int(str(result.get("num_turns", 0) or 0)),
        seconds=float(str(result.get("duration_ms", 0) or 0)) / 1000,
        reply=reply,
        grade="",
        asked=False,
        model_id=_model_id(result),
    )
    return grade(row, question, home.parent)


def table(rows: list[Row]) -> str:
    head = "Setup | Type | n | Correct | Asked | Cites gold | Tokens (median) | Seconds (median)"
    out = [f"| {head} | Cost USD (sum) |"]
    out.append("|---|---|---|---|---|---|---|---|---|")
    groups = sorted({(r["setup"], r["type"]) for r in rows})
    for setup in sorted({r["setup"] for r in rows}):
        groups.append((setup, "all"))
    for setup, kind in groups:
        sel = [r for r in rows if r["setup"] == setup and kind in {r["type"], "all"}]
        out.append(
            f"| {setup} | {kind} | {len(sel)} | {sum(r['correct'] for r in sel)} "
            f"| {sum(r.get('asked', False) for r in sel)} "
            f"| {sum(r['cited'] for r in sel)} | {statistics.median(r['tokens'] for r in sel):.0f} "
            f"| {statistics.median(r.get('seconds', 0.0) for r in sel):.1f} "
            f"| {sum(r['cost_usd'] for r in sel):.3f} |"
        )
    return "\n".join(out)


def main() -> None:
    args = _arguments()
    kinds = {t for t in args.types.split(",") if t}
    questions = [q for q in _questions() if not kinds or q["type"] in kinds]
    if args.regrade:
        _save(_regrade(questions))
        return
    label = "-".join(
        f"{name}-{n}" for name, n in (("large", args.distractors), ("orders", args.orders)) if n
    )
    _save(_run(args, questions), label)


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--setups", default="keel,index")
    parser.add_argument("--types", default="", help="comma list, empty for all")
    parser.add_argument("--regrade", action="store_true", help="grade the saved replies again")
    parser.add_argument(
        "--distractors", type=int, default=0, help="add this many Kubernetes pages (large-KB run)"
    )
    parser.add_argument(
        "--orders", type=int, default=0, help="add this many generated orders (large-table run)"
    )
    return parser.parse_args()


def _questions() -> list[Question]:
    return [
        json.loads(line)
        for path in QUESTIONS
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _regrade(questions: list[Question]) -> list[Row]:
    by_q = {q["q"]: q for q in questions}
    saved: list[Row] = json.loads(OUT.read_text(encoding="utf-8"))["rows"]
    with ThreadPoolExecutor(WORKERS) as pool:
        return list(pool.map(lambda r: grade(r, by_q[r["q"]], REPO), saved))


def _run(args: argparse.Namespace, questions: list[Question]) -> list[Row]:
    """Build the setups in a temp folder, ask every question in each, and grade the replies."""
    with tempfile.TemporaryDirectory(prefix="keel-answers-") as tmp:
        base = make_base(Path(tmp), args.distractors, args.orders)
        if args.orders:  # the gold answers of table questions change with the data
            questions = [_regold(base, q) for q in questions]
        homes = {s: make_setup(s, Path(tmp), base) for s in args.setups.split(",")}
        if "keel" in homes:
            keel = [str(REPO / "bin" / "keel"), "-C", str(homes["keel"]), "index"]
            subprocess.run(keel, capture_output=True, check=True)
        jobs = [(s, h, q) for s, h in homes.items() for q in questions]
        with ThreadPoolExecutor(WORKERS) as pool:
            return list(pool.map(lambda job: ask(*job), jobs))


EITHER = (
    "Either reading is correct when the reply labels it: {gross} counting refunded orders, "
    "or {net} without refunded orders"
)


def _regold(base: Path, question: Question) -> Question:
    """Recompute a table answer on the grown data, with both readings when they differ."""
    if "sql" not in question:
        return question
    gross = answer(base, question["sql"])
    net = answer(base, question["sql_net"]) if "sql_net" in question else gross
    text = gross if net == gross else EITHER.format(gross=gross, net=net)
    return {**question, "answer": text}


def _save(rows: list[Row], label: str = "") -> None:
    model_ids = sorted({r.get("model_id", "") for r in rows} - {""})
    report = {"model": MODEL, "model_ids": model_ids, "judge": JUDGE_MODEL, "rows": rows}
    out = OUT.with_name(f"answers-{label}.json") if label else OUT
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(table(rows))


if __name__ == "__main__":
    main()
