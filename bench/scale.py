"""Scale test on FiQA: search accuracy, speed, and memory as distractor docs grow the corpus."""

import argparse
import json
import os
import random
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path
from typing import TypedDict

from bench import beir
from bench.stats import mean_ci

N_QUERIES = 50
P95 = 0.95
KIB = 1024
MIB = KIB * KIB
# A PATH without ripgrep, so keel scans every doc when its search index is gone.
NO_RG_PATH = "/usr/bin:/bin"


class SystemRow(TypedDict):
    ndcg10: list[float]
    p50_seconds: float
    p95_seconds: float


class SizeRow(TypedDict, total=False):
    docs: int
    write_seconds: float
    keel_index_seconds: float
    keel: SystemRow
    bm25_build_seconds: float
    bm25: SystemRow
    keel_peak_rss_mb: float
    keel_rg: SystemRow
    keel_scan: SystemRow


def child_peak_mb() -> float:
    """Return the peak memory of child processes; ru_maxrss is bytes on macOS and KiB on Linux."""
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return round(peak / (MIB if sys.platform == "darwin" else KIB), 1)


def _elapsed(started: float) -> float:
    return round(time.perf_counter() - started, 1)


def measure(search: beir.Search, qs: list[beir.Query]) -> SystemRow:
    latencies, scores = [], []
    for _, q, gold in qs:
        started = time.perf_counter()
        got = search(q)
        latencies.append(time.perf_counter() - started)
        scores.append(beir.per_query(got, gold)["ndcg10"])
    return SystemRow(
        ndcg10=[round(x, 3) for x in mean_ci(scores)],
        p50_seconds=round(statistics.median(latencies), 3),
        p95_seconds=round(sorted(latencies)[int(P95 * len(latencies)) - 1], 3),
    )


def keel_without_index(kit: Path, path: str) -> beir.Search:
    """Search a kit whose search index was deleted, with the given PATH."""
    env = os.environ | {"PATH": path}

    def search(q: str) -> list[str]:
        cmd = beir.keel_command(kit, "search", q, "-n", str(beir.K), "--json")
        out = subprocess.run(cmd, capture_output=True, text=True, check=False, env=env)
        try:
            return [hit["id"] for hit in json.loads(out.stdout or "[]")]
        except ValueError:
            return []

    return search


def measure_fallback(row: SizeRow, kit: Path, qs: list[beir.Query]) -> None:
    """Measure keel when its search index is missing: ripgrep picks the docs, else a full scan."""
    (kit / ".index" / "search.sqlite").unlink(missing_ok=True)
    row["keel_rg"] = measure(keel_without_index(kit, os.environ["PATH"]), qs)
    row["keel_scan"] = measure(keel_without_index(kit, NO_RG_PATH), qs)


def measure_size(
    n: int, needed: beir.Corpus, others: beir.Corpus, qs: list[beir.Query], *, fallback: bool
) -> SizeRow:
    """Measure keel and BM25 on the gold docs plus distractors, up to n docs in all."""
    corpus = needed + others[: max(0, n - len(needed))]
    row = SizeRow(docs=len(corpus))
    started = time.perf_counter()
    kit = beir.make_kit(beir.WORK / "scale" / str(len(corpus)), corpus)
    row["write_seconds"] = _elapsed(started)
    started = time.perf_counter()
    subprocess.run(beir.keel_command(kit, "index"), capture_output=True, check=False)
    row["keel_index_seconds"] = _elapsed(started)
    row["keel"] = measure(beir.keel_system(kit), qs)
    started = time.perf_counter()
    bm25 = beir.bm25_system(corpus)
    row["bm25_build_seconds"] = _elapsed(started)
    row["bm25"] = measure(bm25, qs)
    row["keel_peak_rss_mb"] = child_peak_mb()
    if fallback:
        measure_fallback(row, kit, qs)
    return row


def _print_table(sizes: list[SizeRow]) -> None:
    columns = ["docs", "keel nDCG@10", "keel p50 s", "keel p95 s", "BM25 nDCG@10", "BM25 p50 s"]
    print("| " + " | ".join([*columns, "keel index s", "peak MB"]) + " |")
    print("|---|---|---|---|---|---|---|---|")
    for r in sizes:
        keel, bm25 = r["keel"], r["bm25"]
        print(
            f"| {r['docs']} | {keel['ndcg10'][0]:.3f} | {keel['p50_seconds']} | "
            f"{keel['p95_seconds']} | {bm25['ndcg10'][0]:.3f} | {bm25['p50_seconds']} | "
            f"{r['keel_index_seconds']} | {r['keel_peak_rss_mb']} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default="1000,10000,57638")
    parser.add_argument(
        "--fallback",
        action="store_true",
        help="also time keel without its index, with and without rg",
    )
    args = parser.parse_args()
    _, docs, qs = beir.load_beir("fiqa")
    rnd = random.Random(7)
    qs = rnd.sample(qs, N_QUERIES)
    gold_ids = {d for _, _, g in qs for d in g}
    by_id = {d[0]: d for d in docs}
    others = [d for d in docs if d[0] not in gold_ids]
    rnd.shuffle(others)
    needed = [by_id[d] for d in sorted(gold_ids)]
    sizes: list[SizeRow] = []
    for n in (int(x) for x in args.sizes.split(",")):
        sizes.append(measure_size(n, needed, others, qs, fallback=args.fallback))
        print(json.dumps(sizes[-1]), file=sys.stderr)
    report = {
        "dataset": "beir:fiqa",
        "queries": N_QUERIES,
        "relevant_docs": len(gold_ids),
        "sizes": sizes,
    }
    (beir.REPO / "bench" / "results" / "scale.json").write_text(json.dumps(report, indent=1))
    _print_table(sizes)


if __name__ == "__main__":
    main()
