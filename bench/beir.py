"""Independent retrieval benchmark on public datasets: nDCG@10, recall@10, MRR@10 with 95% CIs."""

import argparse
import json
import math
import random
import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypedDict

from bench.stats import mean_ci, paired_p
from keel.text import CJK, STOPWORDS_BY_LANG, cjk_bigrams

REPO = Path(__file__).resolve().parent.parent
WORK = REPO / "bench" / ".work"
QMD = WORK / "qmd" / "node_modules" / ".bin" / "qmd"
K = 10
DOCS_PER_FOLDER = 1000
DENSE_CHARS = 2000
MIRACL_QUERIES = 100
MIRACL_DOCS = 10000
DENSE_EN = "BAAI/bge-small-en-v1.5"
DENSE_MULTI = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

Corpus = list[tuple[str, str, str]]
Gold = dict[str, int]
Query = tuple[str, str, Gold]
Search = Callable[[str], list[str]]
Scores = dict[str, float]


class SystemScore(TypedDict, total=False):
    build_seconds: float
    seconds_per_query: float
    ndcg10: list[float]
    recall10: list[float]
    mrr10: list[float]
    p_vs_keel_ndcg10: float


class Report(TypedDict):
    dataset: str
    docs: int
    queries: int
    k: int
    systems: dict[str, SystemScore]


def slug(raw_id: object) -> str:
    return "d-" + re.sub(r"[^a-z0-9]+", "-", str(raw_id).lower()).strip("-")


def make_kit(root: Path, docs: Corpus, lang: str = "en") -> Path:
    """Write the corpus as a keel KB folder: markdown docs and a keel.yaml."""
    kit = root / "kit"
    if not (kit / "kb" / "docs").exists():
        (kit / "kb" / "docs").mkdir(parents=True)
        for i, (doc_id, title, body) in enumerate(docs):
            folder = kit / "kb" / "docs" / f"d{i // DOCS_PER_FOLDER:03d}"
            folder.mkdir(exist_ok=True)
            name = " ".join(str(title or doc_id).split())
            frontmatter = f"id: {doc_id}\ntitle: {name}\nsummary:\ntype: reference\nstatus: active"
            (folder / f"{doc_id}.md").write_text(
                f"---\n{frontmatter}\n---\n\n# {name}\n\n{body}\n", encoding="utf-8"
            )
    lang = lang if lang in STOPWORDS_BY_LANG else "en"
    config = f"name: bench\nmode: local\nlanguages: [{lang}]\npii_packs: [default]\n"
    (kit / "keel.yaml").write_text(config)
    return kit


def _jsonl(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def load_beir(
    name: str, sample_queries: int = 0, max_docs: int = 0, seed: int = 7
) -> tuple[Path, Corpus, list[Query]]:
    """Load a BEIR folder; sampling keeps the questions, their gold docs, and random distractors."""
    root = WORK / "beir" / name
    if not root.exists():
        sys.exit(
            f"missing {root}: download it, see https://reyshazni.github.io/keel-kb/concepts/benchmark/"
        )
    docs = [(slug(d["_id"]), d.get("title", ""), d["text"]) for d in _jsonl(root / "corpus.jsonl")]
    queries = {q["_id"]: q["text"] for q in _jsonl(root / "queries.jsonl")}
    gold: dict[str, Gold] = {}
    lines = (root / "qrels" / "test.tsv").read_text(encoding="utf-8").splitlines()[1:]
    for qid, doc_id, score in (line.split("\t") for line in lines):
        if int(score) > 0:
            gold.setdefault(qid, {})[slug(doc_id)] = int(score)
    qs = [(qid, queries[qid], g) for qid, g in sorted(gold.items()) if qid in queries]
    if sample_queries:
        rnd = random.Random(seed)
        qs = rnd.sample(qs, min(sample_queries, len(qs)))
        needed = {d for _, _, g in qs for d in g}
        relevant = [d for d in docs if d[0] in needed]
        rest = [d for d in docs if d[0] not in needed]
        rnd.shuffle(rest)
        docs = relevant + rest[: max(0, max_docs - len(relevant))]
    return root, docs, qs


def load_k8s() -> tuple[Path, Corpus, list[Query]]:
    root = WORK / "k8s"
    if not (root / "questions.jsonl").exists():
        sys.exit("missing k8s dataset: run python -m bench.datasets.k8s first")
    docs = []
    for path in sorted((root / "corpus").rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        meta = dict(re.findall(r"^(id|title):\s*(.*)$", text.split("\n---", 1)[0], re.MULTILINE))
        body = text.split("\n---", 1)[1] if "\n---" in text else text
        docs.append((meta.get("id", path.stem), meta.get("title", "").strip('"'), body))
    qs = [
        (str(c["so_id"]), c["q"], dict.fromkeys(c["gold"], 1))
        for c in _jsonl(root / "questions.jsonl")
        if c.get("split") == "test"
    ]
    return root, docs, qs


def keel_command(kit: Path, *args: str) -> list[str]:
    """Run this checkout's keel on a KB folder, the same code the package ships."""
    return [str(REPO / "bin" / "keel"), "-C", str(kit), *args]


def keel_system(kit: Path) -> Search:
    subprocess.run(keel_command(kit, "index"), capture_output=True, check=False)

    def search(q: str) -> list[str]:
        cmd = keel_command(kit, "search", q, "-n", str(K), "--json")
        out = subprocess.run(cmd, capture_output=True, text=True, check=False)
        try:
            return [hit["id"] for hit in json.loads(out.stdout or "[]")]
        except ValueError:
            return []

    return search


def tokens(text: str) -> list[str]:
    """Split into word tokens, with CJK runs cut into bigrams the way keel does."""
    out: list[str] = []
    for word in re.findall(r"\w+", text.lower()):
        out += cjk_bigrams(word) if CJK.fullmatch(word) else [word]
    return out


def bm25_system(docs: Corpus) -> Search:
    from rank_bm25 import BM25Okapi

    ids = [d[0] for d in docs]
    bm = BM25Okapi([tokens(f"{title or ''} {body}") for _, title, body in docs])

    def search(q: str) -> list[str]:
        scores = bm.get_scores(tokens(q))
        top = sorted(range(len(ids)), key=lambda i: -scores[i])[:K]
        return [ids[i] for i in top if scores[i] > 0]

    return search


def dense_system(docs: Corpus, model: str = DENSE_EN) -> Search:
    import numpy as np
    from fastembed import TextEmbedding

    emb = TextEmbedding(model, cache_dir=str(WORK / "models"))
    ids = [d[0] for d in docs]
    texts = [f"{title or ''} {body}"[:DENSE_CHARS] for _, title, body in docs]
    matrix = np.array(list(emb.embed(texts, batch_size=64)))
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)

    def search(q: str) -> list[str]:
        vector = np.array(next(iter(emb.query_embed(q))))
        return [ids[i] for i in np.argsort(-(matrix @ (vector / np.linalg.norm(vector))))[:K]]

    return search


def qmd_system(root: Path, docs: Corpus, mode: str) -> Search:
    """Run qmd search (BM25) or qmd query (expansion, vectors, reranker) on its own named index."""
    kit = make_kit(root, docs)
    qmd = [str(QMD), "--index", f"bench-{root.name}"]
    listed = subprocess.run(
        [*qmd, "collection", "list"], capture_output=True, text=True, check=False
    )
    if "kb" not in listed.stdout.split():
        add = [*qmd, "collection", "add", str(kit / "kb" / "docs"), "--name", "kb"]
        subprocess.run(add, check=True, capture_output=True)
    if mode == "query" and not (root / ".qmd-embedded").exists():
        subprocess.run([*qmd, "embed", "--timeout", "0"], check=True, capture_output=True)
        (root / ".qmd-embedded").touch()

    def search(q: str) -> list[str]:
        cmd = [*qmd, mode, q, "--format", "json", "--full-path", "-n", str(K)]
        out = subprocess.run(cmd, capture_output=True, text=True, check=False)
        try:
            return [Path(r["file"]).stem for r in json.loads(out.stdout or "[]")]
        except (ValueError, KeyError, TypeError):
            return []

    return search


def per_query(got: list[str], gold: Gold) -> Scores:
    dcg = sum((2 ** gold.get(d, 0) - 1) / math.log2(i + 2) for i, d in enumerate(got[:K]))
    ideal = sorted(gold.values(), reverse=True)[:K]
    idcg = sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(ideal))
    rank = next((i for i, d in enumerate(got[:K], 1) if d in gold), None)
    return {
        "ndcg10": dcg / idcg if idcg else 0.0,
        "recall10": len(set(got[:K]) & set(gold)) / len(gold),
        "mrr10": 1 / rank if rank else 0.0,
    }


def _load(dataset: str) -> tuple[Path, Corpus, list[Query], str]:
    if dataset == "k8s":
        return (*load_k8s(), "en")
    if dataset.startswith("miracl:"):
        lang = dataset.split(":", 1)[1]
        return (*load_beir(f"miracl-{lang}", MIRACL_QUERIES, MIRACL_DOCS), lang)
    return (*load_beir(dataset.split(":", 1)[1]), "en")


def _systems(root: Path, docs: Corpus, lang: str) -> dict[str, Callable[[], Search]]:
    return {
        "keel": lambda: keel_system(make_kit(root, docs, lang)),
        "bm25": lambda: bm25_system(docs),
        "dense": lambda: dense_system(docs, DENSE_MULTI if lang != "en" else DENSE_EN),
        "qmd-search": lambda: qmd_system(root, docs, "search"),
        "qmd-query": lambda: qmd_system(root, docs, "query"),
    }


def _summary(rows: list[Scores], build_seconds: float, query_seconds: float) -> SystemScore:
    def ci(metric: str) -> list[float]:
        return [round(x, 3) for x in mean_ci([r[metric] for r in rows])]

    return SystemScore(
        build_seconds=round(build_seconds, 1),
        seconds_per_query=round(query_seconds / max(len(rows), 1), 3),
        ndcg10=ci("ndcg10"),
        recall10=ci("recall10"),
        mrr10=ci("mrr10"),
    )


def run(dataset: str, systems: list[str], max_queries: int) -> Report:
    """Score each system on one dataset; full runs save after each system and keep earlier ones."""
    root, docs, qs, lang = _load(dataset)
    qs = qs[:max_queries] if max_queries else qs
    print(f"{dataset}: {len(docs)} docs, {len(qs)} test queries", file=sys.stderr)
    makers = _systems(root, docs, lang)
    name_part = dataset.replace(":", "-")
    out = REPO / "bench" / "results" / f"{name_part}.json"
    cache = WORK / f"scores-{name_part}.json"
    saved = out.exists() and cache.exists() and not max_queries
    results: dict[str, SystemScore] = json.loads(out.read_text())["systems"] if saved else {}
    scores: dict[str, list[Scores]] = json.loads(cache.read_text()) if saved else {}
    report = Report(dataset=dataset, docs=len(docs), queries=len(qs), k=K, systems=results)
    for name in systems:
        started = time.perf_counter()
        search = makers[name]()
        build_s = time.perf_counter() - started
        started = time.perf_counter()
        rows = [per_query(search(q), g) for _, q, g in qs]
        scores[name] = rows
        results[name] = _summary(rows, build_s, time.perf_counter() - started)
        print(f"  {name:6} nDCG@10 {results[name]['ndcg10'][0]:.3f}", file=sys.stderr)
        if not max_queries:
            cache.write_text(json.dumps(scores))
            out.write_text(json.dumps(report, indent=1))
    if "keel" in scores:
        keel = [r["ndcg10"] for r in scores["keel"]]
        for name in (n for n in scores if n != "keel"):
            other = [r["ndcg10"] for r in scores[name]]
            results[name]["p_vs_keel_ndcg10"] = round(paired_p(keel, other), 4)
    out.write_text(json.dumps(report, indent=1))
    return report


def _print_table(report: Report) -> None:
    print(f"\n## {report['dataset']} ({report['docs']} docs, {report['queries']} queries)\n")
    print("| system | nDCG@10 [95% CI] | recall@10 | MRR@10 | p vs keel | s/query |")
    print("|---|---|---|---|---|---|")
    for name, s in report["systems"].items():
        mean, low, high = s["ndcg10"]
        print(
            f"| {name} | {mean:.3f} [{low:.3f}, {high:.3f}] | {s['recall10'][0]:.3f} | "
            f"{s['mrr10'][0]:.3f} | {s.get('p_vs_keel_ndcg10', '-')} | {s['seconds_per_query']} |"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets", nargs="+", help="k8s, beir:<name>, or miracl:<lang>")
    parser.add_argument("--systems", default="keel,bm25,dense,qmd-search,qmd-query")
    parser.add_argument("--max-queries", type=int, default=0)
    args = parser.parse_args()
    for dataset in args.datasets:
        _print_table(run(dataset, args.systems.split(","), args.max_queries))


if __name__ == "__main__":
    main()
