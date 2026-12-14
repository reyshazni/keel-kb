"""Independent retrieval benchmark: public datasets we did not write, scored with nDCG@10, recall@10, MRR@10.

Datasets live in bench/.work (gitignored, never committed). Only aggregate results go to bench/results/.
  beir:<name>  BEIR test split, downloaded to bench/.work/beir/<name> (https://github.com/beir-cellar/beir)
  k8s          Kubernetes docs + real Stack Overflow questions, built by bench/datasets/k8s.py (test split)

Run: bench/.work/venv/bin/python bench/beir.py beir:scifact beir:nfcorpus k8s --systems keel,bm25,dense
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
WORK = REPO / "bench" / ".work"
sys.path.insert(0, str(REPO / "bench"))
from stats import mean_ci, paired_p  # noqa: E402
sys.path.insert(0, str(REPO / "keel"))
from cli import CJK, STOPWORDS_BY_LANG, cjk_bigrams  # noqa: E402

K = 10


def slug(x):
    return "d-" + re.sub(r"[^a-z0-9]+", "-", str(x).lower()).strip("-")


def make_kit(root, docs, lang="en"):
    """A private copy of the keel CLI whose kb_root holds `docs` as markdown (id, title, body)."""
    kit = root / "kit"
    if not (kit / "kb" / "docs").exists():
        (kit / "kb" / "docs").mkdir(parents=True)
        for i, (did, title, body) in enumerate(docs):
            folder = kit / "kb" / "docs" / "d{:03d}".format(i // 1000)
            folder.mkdir(exist_ok=True)
            t = " ".join(str(title or did).split())
            (folder / (did + ".md")).write_text(
                "---\nid: {}\ntitle: {}\nsummary:\ntype: reference\nstatus: active\n---\n\n# {}\n\n{}\n".format(
                    did, t, t, body), encoding="utf-8")
    for d in ("bin", "keel", "pii"):  # copies, not symlinks: cli.py finds keel.yaml next to its real path
        shutil.rmtree(kit / d, ignore_errors=True)
        shutil.copytree(REPO / d, kit / d)
    lang = lang if lang in STOPWORDS_BY_LANG else "en"
    (kit / "keel.yaml").write_text("name: bench\nkb_root: .\nmode: local\nlanguages: [{}]\npii_packs: [default]\n".format(lang))
    return kit


def load_beir(name, sample_queries=0, max_docs=0, seed=7):
    """BEIR layout. With sampling: keep `sample_queries` random questions, their relevant docs,
    and random other docs up to `max_docs` (the other docs act as distractors)."""
    root = WORK / "beir" / name
    if not root.exists():
        sys.exit("missing {}: download it, see https://reyshazni.github.io/keel-kb/concepts/benchmark/".format(root))
    docs = []
    for line in open(root / "corpus.jsonl", encoding="utf-8"):
        d = json.loads(line)
        docs.append((slug(d["_id"]), d.get("title"), d["text"]))
    queries = {json.loads(l)["_id"]: json.loads(l)["text"] for l in open(root / "queries.jsonl", encoding="utf-8")}
    gold = {}
    for line in list(open(root / "qrels" / "test.tsv", encoding="utf-8"))[1:]:
        qid, did, score = line.rstrip("\n").split("\t")
        if int(score) > 0:
            gold.setdefault(qid, {})[slug(did)] = int(score)
    qs = [(qid, queries[qid], g) for qid, g in sorted(gold.items()) if qid in queries]
    if sample_queries:
        import random
        rnd = random.Random(seed)
        qs = rnd.sample(qs, min(sample_queries, len(qs)))
        needed = {d for _, _, g in qs for d in g}
        rel = [d for d in docs if d[0] in needed]
        rest = [d for d in docs if d[0] not in needed]
        rnd.shuffle(rest)
        docs = rel + rest[:max(0, max_docs - len(rel))]
    return root, docs, qs


def load_k8s():
    root = WORK / "k8s"
    if not (root / "questions.jsonl").exists():
        sys.exit("missing k8s dataset: run bench/datasets/k8s.py first")
    docs = []
    for p in sorted((root / "corpus").rglob("*.md")):
        text = p.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^(id|title):\s*(.*)$", text.split("\n---", 1)[0], re.M))
        body = text.split("\n---", 1)[1] if "\n---" in text else text
        docs.append((meta.get("id", p.stem), meta.get("title", "").strip('"'), body))
    qs = []
    for line in open(root / "questions.jsonl", encoding="utf-8"):
        c = json.loads(line)
        if c.get("split") == "test":
            qs.append((str(c["so_id"]), c["q"], {g: 1 for g in c["gold"]}))
    return root, docs, qs


# ------------------------------------------------------------------ systems
def keel_system(kit):
    def search(q):
        out = subprocess.run([str(kit / "bin" / "keel"), "search", q, "-n", str(K), "--json"],
                             capture_output=True, text=True)
        try:
            return [r["id"] for r in json.loads(out.stdout or "[]")]
        except ValueError:
            return []
    return search


def tokens(text):
    """BM25 tokens: \\w+ words, with Chinese and Japanese runs split into bigrams like keel-kb does."""
    out = []
    for t in re.findall(r"\w+", text.lower()):
        out += cjk_bigrams(t) if CJK.fullmatch(t) else [t]
    return out


def bm25_system(docs):
    from rank_bm25 import BM25Okapi
    ids = [d[0] for d in docs]
    bm = BM25Okapi([tokens("{} {}".format(t or "", b)) for _, t, b in docs])

    def search(q):
        s = bm.get_scores(tokens(q))
        top = sorted(range(len(ids)), key=lambda i: -s[i])[:K]
        return [ids[i] for i in top if s[i] > 0]
    return search


def dense_system(docs, model="BAAI/bge-small-en-v1.5"):
    """English model by default; multilingual datasets use the multilingual model."""
    import numpy as np
    from fastembed import TextEmbedding
    emb = TextEmbedding(model, cache_dir=str(WORK / "models"))
    ids = [d[0] for d in docs]
    m = np.array(list(emb.embed(["{} {}".format(t or "", b)[:2000] for _, t, b in docs], batch_size=64)))
    m /= np.linalg.norm(m, axis=1, keepdims=True)

    def search(q):
        v = np.array(list(emb.query_embed(q))[0])
        return [ids[i] for i in np.argsort(-(m @ (v / np.linalg.norm(v))))[:K]]
    return search


QMD = WORK / "qmd" / "node_modules" / ".bin" / "qmd"


def qmd_system(root, docs, mode):
    """qmd (https://github.com/tobi/qmd), one named index per dataset (qmd init would share the git root's).
    mode: search (BM25 only) or query (expansion + vectors + reranker)."""
    kit = make_kit(root, docs)
    idx = ["--index", "bench-" + root.name]
    listed = subprocess.run([str(QMD)] + idx + ["collection", "list"], capture_output=True, text=True).stdout
    if "kb" not in listed.split():
        subprocess.run([str(QMD)] + idx + ["collection", "add", str(kit / "kb" / "docs"), "--name", "kb"],
                       check=True, capture_output=True)
    if mode == "query" and not (root / ".qmd-embedded").exists():
        subprocess.run([str(QMD)] + idx + ["embed", "--timeout", "0"], check=True, capture_output=True)
        (root / ".qmd-embedded").touch()

    def search(q):
        out = subprocess.run([str(QMD)] + idx + [mode, q, "--format", "json", "--full-path", "-n", str(K)],
                             capture_output=True, text=True)
        try:
            return [Path(r["file"]).stem for r in json.loads(out.stdout or "[]")]
        except (ValueError, KeyError, TypeError):
            return []
    return search


# ------------------------------------------------------------------ metrics
def per_query(got, gold):
    dcg = sum((2 ** gold.get(d, 0) - 1) / math.log2(i + 2) for i, d in enumerate(got[:K]))
    ideal = sorted(gold.values(), reverse=True)[:K]
    idcg = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ideal))
    rank = next((i for i, d in enumerate(got[:K], 1) if d in gold), None)
    return {"ndcg10": dcg / idcg if idcg else 0.0,
            "recall10": len(set(got[:K]) & set(gold)) / len(gold),
            "mrr10": 1 / rank if rank else 0.0}


def run(dataset, systems, max_queries):
    lang = "en"
    if dataset == "k8s":
        root, docs, qs = load_k8s()
    elif dataset.startswith("miracl:"):
        lang = dataset.split(":", 1)[1]
        root, docs, qs = load_beir("miracl-" + lang, sample_queries=100, max_docs=10000)
    else:
        root, docs, qs = load_beir(dataset.split(":", 1)[1])
    if max_queries:
        qs = qs[:max_queries]
    print("{}: {} docs, {} test queries".format(dataset, len(docs), len(qs)), file=sys.stderr)
    makers = {"keel": lambda: keel_system(make_kit(root, docs, lang)), "bm25": lambda: bm25_system(docs),
              "dense": lambda: dense_system(docs, "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
                                            if lang != "en" else "BAAI/bge-small-en-v1.5"),
              "qmd-search": lambda: qmd_system(root, docs, "search"),
              "qmd-query": lambda: qmd_system(root, docs, "query")}
    out = REPO / "bench" / "results" / (dataset.replace(":", "-") + ".json")
    cache = WORK / ("scores-" + dataset.replace(":", "-") + ".json")  # per-query scores, local only
    scores, report = {}, {"dataset": dataset, "docs": len(docs), "queries": len(qs), "k": K, "systems": {}}
    if out.exists() and cache.exists() and not max_queries:  # a run of some systems keeps the others
        report["systems"] = json.loads(out.read_text())["systems"]
        scores = json.loads(cache.read_text())
    for name in systems:
        t = time.perf_counter()
        search = makers[name]()
        build_s = time.perf_counter() - t
        t = time.perf_counter()
        rows = [per_query(search(q), g) for _, q, g in qs]
        scores[name] = rows
        report["systems"][name] = {
            "build_seconds": round(build_s, 1),
            "seconds_per_query": round((time.perf_counter() - t) / max(len(qs), 1), 3),
            **{m: [round(x, 3) for x in mean_ci([r[m] for r in rows])] for m in ("ndcg10", "recall10", "mrr10")}}
        print("  {:6} nDCG@10 {:.3f}".format(name, report["systems"][name]["ndcg10"][0]), file=sys.stderr)
        if not max_queries:
            cache.write_text(json.dumps(scores))
            out.write_text(json.dumps(report, indent=1))
    if not max_queries:
        cache.write_text(json.dumps(scores))
    if "keel" in scores:
        for name in scores:
            if name != "keel":
                report["systems"][name]["p_vs_keel_ndcg10"] = round(paired_p(
                    [r["ndcg10"] for r in scores["keel"]], [r["ndcg10"] for r in scores[name]]), 4)
    out.write_text(json.dumps(report, indent=1))
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("datasets", nargs="+")
    ap.add_argument("--systems", default="keel,bm25,dense,qmd-search,qmd-query")
    ap.add_argument("--max-queries", type=int, default=0)
    a = ap.parse_args()
    for d in a.datasets:
        r = run(d, a.systems.split(","), a.max_queries)
        print("\n## {} ({} docs, {} queries)\n".format(d, r["docs"], r["queries"]))
        print("| system | nDCG@10 [95% CI] | recall@10 | MRR@10 | p vs keel | s/query |")
        print("|---|---|---|---|---|---|")
        for name, s in r["systems"].items():
            n = s["ndcg10"]
            print("| {} | {:.3f} [{:.3f}, {:.3f}] | {:.3f} | {:.3f} | {} | {} |".format(
                name, n[0], n[1], n[2], s["recall10"][0], s["mrr10"][0], s.get("p_vs_keel_ndcg10", "-"),
                s["seconds_per_query"]))


if __name__ == "__main__":
    main()
