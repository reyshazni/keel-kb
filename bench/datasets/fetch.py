"""Download public datasets into bench/.work (gitignored); nothing here is redistributed."""

import argparse
import io
import json
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
BEIR = REPO / "bench" / ".work" / "beir"
BEIR_URL = "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/{}.zip"
MIRACL_URL = (
    "https://huggingface.co/datasets/mteb/MIRACLRetrievalHardNegatives/resolve/main/"
    "{}-{}/dev-00000-of-00001.parquet"
)


def _download(url: str) -> bytes:
    if not url.startswith("https://"):
        msg = f"refusing non-https URL {url}"
        raise ValueError(msg)
    with urllib.request.urlopen(url) as response:  # noqa: S310
        data: bytes = response.read()
        return data


def beir(name: str) -> None:
    """Fetch a BEIR test set (SciFact, NFCorpus, FiQA, ...), https://github.com/beir-cellar/beir."""
    if (BEIR / name / "corpus.jsonl").exists():
        return
    BEIR.mkdir(parents=True, exist_ok=True)
    zipfile.ZipFile(io.BytesIO(_download(BEIR_URL.format(name)))).extractall(BEIR)


def _select(parquet: Path, columns: list[str] | None, count: int) -> list[tuple[Any, ...]]:
    """Read named columns, or the first `count` columns, from a parquet file; names are quoted."""
    import duckdb

    source = str(parquet).replace("'", "''")
    with duckdb.connect() as con:
        if columns is None:
            described = con.execute(f"describe select * from '{source}'").fetchall()  # noqa: S608
            columns = [str(c[0]) for c in described[:count]]
        quoted = ", ".join(f'"{c}"' for c in columns)
        return con.execute(f"select {quoted} from '{source}'").fetchall()  # noqa: S608


def miracl(lang: str) -> None:
    """Fetch a MIRACL dev set (MTEB hard-negatives subset, CC BY-SA 4.0) in the BEIR layout."""
    out = BEIR / f"miracl-{lang}"
    if (out / "corpus.jsonl").exists():
        return
    (out / "qrels").mkdir(parents=True, exist_ok=True)
    raw = {part: out / f"{part}.parquet" for part in ("corpus", "queries", "qrels")}
    for part, path in raw.items():
        path.write_bytes(_download(MIRACL_URL.format(lang, part)))
    with (out / "corpus.jsonl").open("w", encoding="utf-8") as f:
        for doc_id, text, title in _select(raw["corpus"], ["id", "text", "title"], 3):
            record = {"_id": doc_id, "title": title or "", "text": text or ""}
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    with (out / "queries.jsonl").open("w", encoding="utf-8") as f:
        for query_id, text in _select(raw["queries"], None, 2):
            f.write(json.dumps({"_id": query_id, "text": text}, ensure_ascii=False) + "\n")
    with (out / "qrels" / "test.tsv").open("w", encoding="utf-8") as f:
        f.write("query-id\tcorpus-id\tscore\n")
        for query_id, doc_id, score in _select(raw["qrels"], None, 3):
            f.write(f"{query_id}\t{doc_id}\t{int(score)}\n")
    for path in raw.values():
        path.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets", nargs="+", help="beir:<name>, miracl:<lang>, or k8s")
    for dataset in parser.parse_args().datasets:
        kind, _, name = dataset.partition(":")
        if kind == "beir":
            beir(name)
        elif kind == "miracl":
            miracl(name)
        elif kind == "k8s":
            subprocess.run([sys.executable, "-m", "bench.datasets.k8s"], check=True, cwd=REPO)
        else:
            sys.exit(f"unknown dataset {dataset}")
        print("ready:", dataset)


if __name__ == "__main__":
    main()
