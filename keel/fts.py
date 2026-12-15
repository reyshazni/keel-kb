"""Persistent BM25 search index in stdlib sqlite3 FTS5, rebuilt by keel index (docs/adr/0008)."""

import math
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from keel.kb import Doc, Kb
from keel.text import tokenize

FILE = "search.sqlite"
# Column weights for bm25(), in column order: id, title, aliases, summary, body.
BM25_WEIGHTS = (3.0, 5.0, 4.0, 3.0, 1.0)
_TOKENIZER = "unicode61 remove_diacritics 0 tokenchars '-./_'"
_SCHEMA = (
    "CREATE VIRTUAL TABLE notes USING fts5("
    f'id, title, aliases, summary, body, path UNINDEXED, domain UNINDEXED, tokenize="{_TOKENIZER}")'
)


def _tokens(text: str) -> str:
    return " ".join(tokenize(text))


def _key(kb: Kb, path: Path) -> str:
    """Return a doc path relative to kb_root, without the filesystem calls of Kb.rel."""
    try:
        return str(path.relative_to(kb.root))
    except ValueError:
        return kb.rel(path)


def _match(terms: Iterable[str]) -> str:
    """Return an FTS5 query that matches any term as a token prefix."""
    return " OR ".join('"{}"*'.format(t.replace('"', '""')) for t in terms)


def idf(doc_freq: int, total: int) -> float:
    """Return BM25 idf scaled so a term in one doc weighs 1 and a term in every doc nearly 0."""

    def raw(df: int) -> float:
        return math.log(1 + (total - df + 0.5) / (df + 0.5))

    return raw(doc_freq) / raw(1) if total > 1 else 1.0


def build(kb: Kb, docs: list[Doc]) -> None:
    """Write .index/search.sqlite from scratch, then swap it in, so readers never see half."""
    kb.index_dir.mkdir(exist_ok=True)
    target = kb.index_dir / FILE
    tmp = target.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    glossary = kb.glossary_path.resolve()
    rows = [
        (
            _tokens(d.id),
            _tokens(d.field("title")),
            _tokens(" ".join(d.items("aliases"))),
            _tokens(d.field("summary")),
            _tokens(d.body),
            _key(kb, d.path),
            d.field("domain"),
        )
        for d in docs
        if d.path.resolve() != glossary
    ]
    with closing(sqlite3.connect(tmp)) as con, con:
        con.execute(_SCHEMA)
        con.executemany("INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    tmp.replace(target)


def _indexed_paths(path: Path) -> set[str] | None:
    """Return the doc paths the index holds, or None when it cannot be read."""
    try:
        with closing(sqlite3.connect(path)) as con:
            return {p for (p,) in con.execute("SELECT path FROM notes")}
    except sqlite3.Error:
        return None


@dataclass(frozen=True)
class SearchIndex:
    path: Path
    root: Path
    total: int

    @classmethod
    def open(cls, kb: Kb) -> "SearchIndex | None":
        """Return the index when it holds exactly the current docs, each older than the index."""
        path = kb.index_dir / FILE
        if not path.is_file():
            return None
        built = path.stat().st_mtime
        docs = kb.search_paths()
        if any(p.stat().st_mtime > built for p in docs):
            return None
        current = {_key(kb, p) for p in docs}
        return cls(path, kb.root, len(docs)) if _indexed_paths(path) == current else None

    def candidates(self, terms: list[str], limit: int, domain: str | None) -> list[Path]:
        """Return the best-ranked doc paths for any of the terms, by weighted BM25."""
        sql = "SELECT path FROM notes WHERE notes MATCH ?"
        params: list[str | int] = [_match(terms)]
        if domain:
            sql += " AND domain = ?"
            params.append(domain)
        weights = ", ".join(str(w) for w in BM25_WEIGHTS)
        sql += f" ORDER BY bm25(notes, {weights}) LIMIT ?"
        params.append(limit)
        with closing(sqlite3.connect(self.path)) as con:
            return [self.root / p for (p,) in con.execute(sql, params).fetchall()]

    def doc_freq(self, terms: list[str]) -> dict[str, int]:
        sql = "SELECT count(*) FROM notes WHERE notes MATCH ?"
        with closing(sqlite3.connect(self.path)) as con:
            return {t: con.execute(sql, [_match([t])]).fetchone()[0] for t in terms}
