"""Download public benchmark datasets into bench/.work (gitignored). Nothing here is redistributed.

  beir:<name>   BEIR test sets (SciFact, NFCorpus, FiQA, ...), https://github.com/beir-cellar/beir
  miracl:<lang> MIRACL dev set, MTEB hard-negatives subset (CC BY-SA 4.0), converted to the BEIR layout
  k8s           Kubernetes docs + Stack Overflow questions, built by bench/datasets/k8s.py

Run: bench/.work/venv/bin/python bench/datasets/fetch.py beir:scifact miracl:ja k8s
"""
import io
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BEIR = REPO / "bench" / ".work" / "beir"
BEIR_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{}.zip"
MIRACL_URL = "https://huggingface.co/datasets/mteb/MIRACLRetrievalHardNegatives/resolve/main/{}-{}/dev-00000-of-00001.parquet"


def beir(name):
    if (BEIR / name / "corpus.jsonl").exists():
        return
    BEIR.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(BEIR_URL.format(name)) as r:
        zipfile.ZipFile(io.BytesIO(r.read())).extractall(BEIR)


def miracl(lang):
    import duckdb
    out = BEIR / ("miracl-" + lang)
    if (out / "corpus.jsonl").exists():
        return
    (out / "qrels").mkdir(parents=True, exist_ok=True)
    raw = {}
    for part in ("corpus", "queries", "qrels"):
        raw[part] = out / (part + ".parquet")
        urllib.request.urlretrieve(MIRACL_URL.format(lang, part), raw[part])

    def cols(part):
        return ['"{}"'.format(c[0]) for c in duckdb.sql("describe select * from '{}'".format(raw[part])).fetchall()]
    with open(out / "corpus.jsonl", "w", encoding="utf-8") as f:
        for i, text, title in duckdb.sql("select id, text, title from '{}'".format(raw["corpus"])).fetchall():
            f.write(json.dumps({"_id": i, "title": title or "", "text": text or ""}, ensure_ascii=False) + "\n")
    q = cols("queries")
    with open(out / "queries.jsonl", "w", encoding="utf-8") as f:
        for i, text in duckdb.sql("select {}, {} from '{}'".format(q[0], q[1], raw["queries"])).fetchall():
            f.write(json.dumps({"_id": i, "text": text}, ensure_ascii=False) + "\n")
    r = cols("qrels")
    with open(out / "qrels" / "test.tsv", "w", encoding="utf-8") as f:
        f.write("query-id\tcorpus-id\tscore\n")
        for qid, did, score in duckdb.sql("select {}, {}, {} from '{}'".format(r[0], r[1], r[2], raw["qrels"])).fetchall():
            f.write("{}\t{}\t{}\n".format(qid, did, int(score)))
    for p in raw.values():
        p.unlink()


def main():
    for d in sys.argv[1:]:
        kind, _, name = d.partition(":")
        if kind == "beir":
            beir(name)
        elif kind == "miracl":
            miracl(name)
        elif kind == "k8s":
            subprocess.run([sys.executable, str(REPO / "bench" / "datasets" / "k8s.py")], check=True)
        else:
            sys.exit("unknown dataset " + d)
        print("ready:", d)


if __name__ == "__main__":
    main()
