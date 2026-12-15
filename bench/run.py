"""Demo retrieval smoke test: the same corpus and questions for every system, zero LLM tokens."""

import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from bench.stats import mean_ci
from keel.frontmatter import parse_frontmatter

REPO = Path(__file__).resolve().parent.parent
WORK = REPO / "bench" / ".work"
CORPUS = WORK / "corpus"
KB = REPO / "examples" / "acme-kb" / "kb"
KEEL = [str(REPO / "bin" / "keel"), "-C", str(REPO / "examples" / "acme-kb")]
OUT = REPO / "bench" / "results" / "retrieval.json"
K = 5
BM_VERSION = "1.1.0"  # Basic Memory, run through uvx
TYPES = ("exact", "paraphrase", "table", "multihop")

Search = Callable[[str], list[str]]
System = tuple[Search, float]


class Question(TypedDict):
    q: str
    type: str
    gold: list[str]


class SystemResult(TypedDict):
    index_seconds: float
    p50_ms_per_query: float
    llm_tokens: int
    summary: dict[str, dict[str, float]]
    ci95: dict[str, list[float]]
    per_question: list["Answer"]


class Answer(TypedDict):
    type: str
    q: str
    got: list[str]
    hit1: bool
    hit5: bool
    rr: float
    recall5: float | None
    abstained: bool


METRICS: dict[str, Callable[[Answer], float]] = {
    "hit1": lambda a: float(a["hit1"]),
    "hit5": lambda a: float(a["hit5"]),
    "rr": lambda a: a["rr"],
    "recall5": lambda a: a["recall5"] or 0.0,
}


def load_questions() -> list[Question]:
    lines = (REPO / "bench" / "questions.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def build_corpus() -> dict[str, str]:
    """Copy the KB docs without generated INDEX.md files; return doc id by relative path."""
    shutil.rmtree(CORPUS, ignore_errors=True)
    ids = {}
    for path in KB.rglob("*.md"):
        if path.name in {"INDEX.md", "index.md"}:
            continue
        dest = CORPUS / path.relative_to(KB)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        doc_id = parse_frontmatter(path.read_text())[0]["id"]
        ids[str(path.relative_to(KB))] = str(doc_id)
    return ids


def tokens(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def timed(fn: Callable[[], object]) -> float:
    started = time.perf_counter()
    fn()
    return round(time.perf_counter() - started, 2)


def keel_system() -> System:
    index_s = timed(lambda: subprocess.run([*KEEL, "index"], check=True, capture_output=True))

    def search(q: str) -> list[str]:
        cmd = [*KEEL, "search", q, "-n", str(K), "--json"]
        out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
        return [hit["id"] for hit in json.loads(out)]

    return search, index_s


def bm25_system(ids: dict[str, str]) -> System:
    from rank_bm25 import BM25Okapi

    files = sorted(ids)
    started = time.perf_counter()
    bm = BM25Okapi([tokens((CORPUS / f).read_text()) for f in files])
    index_s = round(time.perf_counter() - started, 2)

    def search(q: str) -> list[str]:
        scores = bm.get_scores(tokens(q))
        ranked = sorted(range(len(files)), key=lambda i: -scores[i])
        return [ids[files[i]] for i in ranked[:K] if scores[i] > 0]

    return search, index_s


def dense_system(ids: dict[str, str], model: str) -> System:
    import numpy as np
    from fastembed import TextEmbedding

    files = sorted(ids)
    started = time.perf_counter()
    emb = TextEmbedding(model, cache_dir=str(WORK / "models"))
    docs = np.array(list(emb.embed([(CORPUS / f).read_text() for f in files])))
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    index_s = round(time.perf_counter() - started, 2)

    def search(q: str) -> list[str]:
        vector = np.array(next(iter(emb.query_embed(q))))
        sims = docs @ (vector / np.linalg.norm(vector))
        return [ids[files[i]] for i in np.argsort(-sims)[:K]]  # cosine always ranks, never abstains

    return search, index_s


def basic_memory_system(ids: dict[str, str], mode: str) -> System:
    """Run the Basic Memory CLI in a throwaway HOME, so a real config is never touched."""
    env = dict(os.environ, HOME=str(WORK / "home"))
    bm = ["uvx", f"basic-memory@{BM_VERSION}"]
    subprocess.run([*bm, "project", "remove", "acme"], env=env, capture_output=True, check=False)
    add = [*bm, "project", "add", "acme", str(CORPUS)]
    index_s = timed(lambda: subprocess.run(add, env=env, check=True, capture_output=True))
    reindex = [*bm, "reindex", "--project", "acme"]
    subprocess.run(reindex, env=env, check=True, capture_output=True)

    def search(q: str) -> list[str]:
        cmd = [*bm, "tool", "search", q, "--project", "acme", "--mode", mode, "--compact"]
        cmd += ["--page-size", str(K), "--json", "--local"]
        out = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True).stdout
        results = json.loads(out)["results"]
        return [ids[r["file_path"]] for r in results if r.get("file_path") in ids][:K]

    return search, index_s


def score(search: Search, questions: list[Question]) -> tuple[list[Answer], float]:
    answers, latencies = [], []
    for case in questions:
        started = time.perf_counter()
        got = search(case["q"])
        latencies.append((time.perf_counter() - started) * 1000)
        gold = set(case["gold"])
        rank = next((i for i, x in enumerate(got, 1) if x in gold), None)
        answers.append(
            Answer(
                type=case["type"],
                q=case["q"],
                got=got,
                hit1=rank == 1,
                hit5=rank is not None,
                rr=1 / rank if rank else 0.0,
                recall5=len(gold & set(got)) / len(gold) if gold else None,
                abstained=not got,
            )
        )
    return answers, round(statistics.median(latencies), 1)


def summarize(answers: list[Answer]) -> dict[str, dict[str, float]]:
    """Return hit@1, hit@5, MRR, recall@5 per question type, and abstain rate on unanswerable."""
    rows: dict[str, dict[str, float]] = {}
    for kind in [*sorted({a["type"] for a in answers}), "answerable"]:
        if kind == "answerable":
            group = [a for a in answers if a["type"] != "unanswerable"]
        else:
            group = [a for a in answers if a["type"] == kind]
        if kind == "unanswerable":
            rows[kind] = {"abstain": round(sum(a["abstained"] for a in group) / len(group), 3)}
        else:
            rows[kind] = {m: round(sum(map(f, group)) / len(group), 3) for m, f in METRICS.items()}
        rows[kind]["n"] = len(group)
    return rows


def _systems(ids: dict[str, str]) -> dict[str, Callable[[], System]]:
    return {
        "keel-kb": keel_system,
        "BM25 (rank_bm25)": lambda: bm25_system(ids),
        "Dense bge-small-en": lambda: dense_system(ids, "BAAI/bge-small-en-v1.5"),
        "Dense multilingual-MiniLM": lambda: dense_system(
            ids, "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
        ),
        "Basic Memory text": lambda: basic_memory_system(ids, "text"),
        "Basic Memory hybrid": lambda: basic_memory_system(ids, "hybrid"),
    }


def _system_result(make: Callable[[], System], questions: list[Question]) -> SystemResult:
    """Run one system on every question and summarize its scores."""
    search, index_s = make()
    answers, p50 = score(search, questions)
    answerable = [a for a in answers if a["type"] != "unanswerable"]
    return SystemResult(
        index_seconds=index_s,
        p50_ms_per_query=p50,
        llm_tokens=0,
        summary=summarize(answers),
        ci95={
            m: [round(x, 3) for x in mean_ci([METRICS[m](a) for a in answerable])]
            for m in ("hit1", "hit5", "rr")
        },
        per_question=answers,
    )


def _print_table(systems: dict[str, SystemResult]) -> None:
    columns = [f"{t} hit@5" for t in TYPES] + ["answerable MRR", "unanswerable abstain", "p50 ms"]
    print("| system | " + " | ".join(columns) + " |")
    print("|---" * (len(TYPES) + 4) + "|")
    for name, result in systems.items():
        summary = result["summary"]
        hits = " | ".join(f"{summary[t]['hit5']:.0%}" for t in TYPES)
        print(
            f"| {name} | {hits} | {summary['answerable']['rr']:.2f} | "
            f"{summary['unanswerable']['abstain']:.0%} | {result['p50_ms_per_query']} |"
        )


def main() -> None:
    ids = build_corpus()
    questions = load_questions()
    only = sys.argv[1:]
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "k": K,
        "questions": len(questions),
        "platform": platform.platform(terse=True),
        "python": platform.python_version(),
        "systems": json.loads(OUT.read_text())["systems"] if only and OUT.exists() else {},
    }
    for name, make in _systems(ids).items():
        if only and name not in only:
            continue
        report["systems"][name] = _system_result(make, questions)
        print("done:", name, file=sys.stderr)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    _print_table(report["systems"])


if __name__ == "__main__":
    main()
