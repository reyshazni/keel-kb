"""Scale test: how search accuracy, speed, and memory change as a KB grows.

Fixed 50 FiQA test questions. Every corpus holds their relevant docs, filled with other FiQA docs up to N,
so the extra docs act as distractors. Data stays in bench/.work. Results: bench/results/scale.json.
Run: bench/.work/venv/bin/python bench/scale.py --sizes 1000,10000,57638
"""
import argparse
import json
import random
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench"))
import beir  # noqa: E402

N_QUERIES = 50


def child_peak_mb():
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)  # bytes on macOS, KiB on Linux


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="1000,10000,57638")
    a = ap.parse_args()
    root, docs, qs = beir.load_beir("fiqa")
    rnd = random.Random(7)
    qs = rnd.sample(qs, N_QUERIES)
    needed = {d for _, _, g in qs for d in g}
    by_id = {d[0]: d for d in docs}
    others = [d for d in docs if d[0] not in needed]
    rnd.shuffle(others)
    report = {"dataset": "beir:fiqa", "queries": N_QUERIES, "relevant_docs": len(needed), "sizes": []}
    for n in (int(x) for x in a.sizes.split(",")):
        sub = [by_id[d] for d in sorted(needed)] + others[:max(0, n - len(needed))]
        work = beir.WORK / "scale" / str(len(sub))
        row = {"docs": len(sub)}
        t = time.perf_counter()
        kit = beir.make_kit(work, sub)
        row["write_seconds"] = round(time.perf_counter() - t, 1)
        t = time.perf_counter()
        subprocess.run([str(kit / "bin" / "keel"), "index"], capture_output=True)
        row["keel_index_seconds"] = round(time.perf_counter() - t, 1)
        for name, search in (("keel", beir.keel_system(kit)), ("bm25", None)):
            if name == "bm25":
                t = time.perf_counter()
                search = beir.bm25_system(sub)
                row["bm25_build_seconds"] = round(time.perf_counter() - t, 1)
            lat, scores = [], []
            for _, q, g in qs:
                t = time.perf_counter()
                got = search(q)
                lat.append(time.perf_counter() - t)
                scores.append(beir.per_query(got, g)["ndcg10"])
            row[name] = {"ndcg10": [round(x, 3) for x in beir.mean_ci(scores)],
                         "p50_seconds": round(statistics.median(lat), 3),
                         "p95_seconds": round(sorted(lat)[int(0.95 * len(lat)) - 1], 3)}
        row["keel_peak_rss_mb"] = child_peak_mb()
        report["sizes"].append(row)
        print(json.dumps(row), file=sys.stderr)
    (REPO / "bench" / "results" / "scale.json").write_text(json.dumps(report, indent=1))
    print("| docs | keel nDCG@10 | keel p50 s | keel p95 s | BM25 nDCG@10 | BM25 p50 s | keel index s | peak MB |")
    print("|---|---|---|---|---|---|---|---|")
    for r in report["sizes"]:
        print("| {} | {:.3f} | {} | {} | {:.3f} | {} | {} | {} |".format(
            r["docs"], r["keel"]["ndcg10"][0], r["keel"]["p50_seconds"], r["keel"]["p95_seconds"],
            r["bm25"]["ndcg10"][0], r["bm25"]["p50_seconds"], r["keel_index_seconds"], r["keel_peak_rss_mb"]))


if __name__ == "__main__":
    main()
