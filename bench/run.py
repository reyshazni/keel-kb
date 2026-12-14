"""Track A retrieval benchmark: same corpus, same questions, every system offline, zero LLM tokens.

Run: bench/setup.sh && bench/.work/venv/bin/python bench/run.py
Writes bench/results/retrieval.json and prints a markdown table. See https://reyshazni.github.io/keel-kb/concepts/benchmark/.
"""
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORK = REPO / "bench" / ".work"
CORPUS = WORK / "corpus"
KB = REPO / "examples" / "acme-kb" / "kb"
OUT = REPO / "bench" / "results" / "retrieval.json"
K = 5
BM_VERSION = "1.1.0"  # Basic Memory, run through uvx
sys.path.insert(0, str(REPO / "keel"))
from cli import parse_frontmatter  # noqa: E402
sys.path.insert(0, str(REPO / "bench"))
from stats import mean_ci  # noqa: E402

QUESTIONS = [json.loads(l) for l in (REPO / "bench" / "questions.jsonl").read_text().splitlines() if l.strip()]


def build_corpus():
    """Every tool gets the same files: the KB docs without the generated INDEX.md files."""
    shutil.rmtree(CORPUS, ignore_errors=True)
    ids = {}
    for p in KB.rglob("*.md"):
        if p.name in ("INDEX.md", "index.md"):
            continue
        dest = CORPUS / p.relative_to(KB)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
        ids[str(p.relative_to(KB))] = parse_frontmatter(p.read_text())[0]["id"]
    return ids


def tokens(text):
    return re.findall(r"\w+", text.lower())


def timed(fn):
    t = time.perf_counter()
    fn()
    return round(time.perf_counter() - t, 2)


# ------------------------------------------------------------------ systems
def keel_system():
    index_s = timed(lambda: subprocess.run([str(REPO / "bin/keel"), "index"], check=True, capture_output=True))

    def search(q):
        out = subprocess.run([str(REPO / "bin/keel"), "search", q, "-n", str(K), "--json"],
                             capture_output=True, text=True, check=True).stdout
        return [r["id"] for r in json.loads(out)]
    return search, index_s


def bm25_system(ids):
    from rank_bm25 import BM25Okapi
    files = sorted(ids)
    t = time.perf_counter()
    bm = BM25Okapi([tokens((CORPUS / f).read_text()) for f in files])
    index_s = round(time.perf_counter() - t, 2)

    def search(q):
        scores = bm.get_scores(tokens(q))
        ranked = sorted(range(len(files)), key=lambda i: -scores[i])
        return [ids[files[i]] for i in ranked[:K] if scores[i] > 0]
    return search, index_s


def dense_system(ids, model):
    import numpy as np
    from fastembed import TextEmbedding
    files = sorted(ids)
    t = time.perf_counter()
    emb = TextEmbedding(model, cache_dir=str(WORK / "models"))
    docs = np.array(list(emb.embed([(CORPUS / f).read_text() for f in files])))
    docs /= np.linalg.norm(docs, axis=1, keepdims=True)
    index_s = round(time.perf_counter() - t, 2)

    def search(q):
        v = np.array(list(emb.query_embed(q))[0])
        sims = docs @ (v / np.linalg.norm(v))
        return [ids[files[i]] for i in np.argsort(-sims)[:K]]  # cosine always ranks something: no abstain
    return search, index_s


def basic_memory_system(ids, mode):
    """Basic Memory CLI in a throwaway HOME, so the run never touches a real config."""
    env = dict(os.environ, HOME=str(WORK / "home"))
    bm = ["uvx", "basic-memory@" + BM_VERSION]
    subprocess.run(bm + ["project", "remove", "acme"], env=env, capture_output=True)
    index_s = timed(lambda: subprocess.run(bm + ["project", "add", "acme", str(CORPUS)], env=env,
                                           check=True, capture_output=True))
    subprocess.run(bm + ["reindex", "--project", "acme"], env=env, check=True, capture_output=True)

    def search(q):
        out = subprocess.run(bm + ["tool", "search", q, "--project", "acme", "--mode", mode, "--compact",
                                   "--page-size", str(K), "--json", "--local"],
                             env=env, capture_output=True, text=True, check=True).stdout
        return [ids[r["file_path"]] for r in json.loads(out)["results"] if r.get("file_path") in ids][:K]
    return search, index_s




# ------------------------------------------------------------------ scoring
def score(search):
    per_q, lat = [], []
    for c in QUESTIONS:
        t = time.perf_counter()
        got = search(c["q"])
        lat.append((time.perf_counter() - t) * 1000)
        gold = set(c["gold"])
        rank = next((i for i, x in enumerate(got, 1) if x in gold), None)
        per_q.append({"type": c["type"], "q": c["q"], "got": got,
                      "hit1": rank == 1, "hit5": rank is not None,
                      "rr": 1 / rank if rank else 0.0,
                      "recall5": len(gold & set(got)) / len(gold) if gold else None,
                      "abstained": not got})
    return per_q, round(statistics.median(lat), 1)


def summarize(per_q):
    rows = {}
    types = sorted({q["type"] for q in per_q})
    for t in types + ["answerable"]:
        qs = [q for q in per_q if (q["type"] == t if t != "answerable" else q["type"] != "unanswerable")]
        if t == "unanswerable":
            rows[t] = {"abstain": round(sum(q["abstained"] for q in qs) / len(qs), 3), "n": len(qs)}
            continue
        rows[t] = {m: round(sum(q[m] for q in qs) / len(qs), 3) for m in ("hit1", "hit5", "rr", "recall5")}
        rows[t]["n"] = len(qs)
    return rows


def main():
    ids = build_corpus()
    systems = {
        "keel-kb": lambda: keel_system(),
        "BM25 (rank_bm25)": lambda: bm25_system(ids),
        "Dense bge-small-en": lambda: dense_system(ids, "BAAI/bge-small-en-v1.5"),
        "Dense multilingual-MiniLM": lambda: dense_system(ids, "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"),
        "Basic Memory text": lambda: basic_memory_system(ids, "text"),
        "Basic Memory hybrid": lambda: basic_memory_system(ids, "hybrid"),
    }
    only = sys.argv[1:]
    report = {"date": time.strftime("%Y-%m-%d"), "k": K, "questions": len(QUESTIONS),
              "platform": platform.platform(terse=True), "python": platform.python_version(),
              "systems": {}}
    if only and OUT.exists():  # a partial run keeps the other systems' last results
        report["systems"] = json.loads(OUT.read_text())["systems"]
    for name, make in systems.items():
        if only and name not in only:
            continue
        search, index_s = make()
        per_q, p50 = score(search)
        ans = [q for q in per_q if q["type"] != "unanswerable"]
        report["systems"][name] = {"index_seconds": index_s, "p50_ms_per_query": p50, "llm_tokens": 0,
                                   "summary": summarize(per_q),
                                   "ci95": {m: [round(x, 3) for x in mean_ci([float(q[m]) for q in ans])]
                                            for m in ("hit1", "hit5", "rr")},
                                   "per_question": per_q}
        print("done:", name, file=sys.stderr)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False))
    types = ["exact", "paraphrase", "table", "multihop"]
    print("| system | " + " | ".join(t + " hit@5" for t in types) + " | answerable MRR | unanswerable abstain | p50 ms |")
    print("|---" * (len(types) + 4) + "|")
    for name, s in report["systems"].items():
        sm = s["summary"]
        print("| {} | {} | {:.2f} | {:.0%} | {} |".format(
            name, " | ".join("{:.0%}".format(sm[t]["hit5"]) for t in types),
            sm["answerable"]["rr"], sm["unanswerable"]["abstain"], s["p50_ms_per_query"]))


if __name__ == "__main__":
    main()
