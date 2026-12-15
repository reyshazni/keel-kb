"""BM25F search in stdlib sqlite3 FTS5: an index file built by keel index, else one in memory."""

import math
import sqlite3
from collections.abc import Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from keel.kb import Doc, Kb, SearchSettings
from keel.text import tokenize

FILE = "search.sqlite"
# Raised when the table changes, so keel reads no index file in an older layout.
SCHEMA_VERSION = 5
_TOKENIZER = "unicode61 remove_diacritics 0 tokenchars '-./_'"
_SCHEMA = (
    "CREATE VIRTUAL TABLE notes USING fts5(id, title, aliases, summary, body, path UNINDEXED, "
    f'domain UNINDEXED, status UNINDEXED, tokenize="{_TOKENIZER}")'
)
# The scored fields, in column order, and the average length of each, in tokens.
FIELDS = ("id", "title", "aliases", "summary", "body")
_LENGTHS = "CREATE TABLE field_length (field TEXT PRIMARY KEY, average REAL)"
INACTIVE = frozenset({"deprecated", "superseded"})
# The idf floor of FTS5 bm25(): a term in more than half the docs still counts a little.
_IDF_FLOOR = 1e-6


@dataclass(frozen=True)
class Scope:
    """Which docs a search may return."""

    domain: str | None
    include_inactive: bool


def _tokens(text: str) -> str:
    return " ".join(tokenize(text))


def _key(kb: Kb, path: Path) -> str:
    """Return a doc path relative to kb_root, without the filesystem calls of Kb.rel."""
    try:
        return str(path.relative_to(kb.root))
    except ValueError:
        return kb.rel(path)


def _match(terms: Iterable[str]) -> str:
    """Return an FTS5 query that matches any term as a token prefix; several words make a phrase."""
    # Prefix match stands in for a stemmer in every language (docs/adr/0013).
    phrases = (_tokens(t).replace('"', '""') for t in terms)
    return " OR ".join(f'"{p}"*' for p in phrases if p)


def _rows(kb: Kb, docs: list[Doc]) -> list[tuple[str, ...]]:
    glossary = kb.glossary_path.resolve()
    return [
        (
            _tokens(d.id),
            _tokens(d.field("title")),
            _tokens(" ".join(d.items("aliases"))),
            _tokens(d.field("summary")),
            _tokens(d.body),
            _key(kb, d.path),
            d.field("domain"),
            d.status,
        )
        for d in docs
        if d.path.resolve() != glossary
    ]


def _fill(con: sqlite3.Connection, rows: list[tuple[str, ...]]) -> None:
    con.execute(_SCHEMA)
    con.execute(_LENGTHS)
    con.executemany("INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.executemany("INSERT INTO field_length VALUES (?, ?)", _averages(rows))
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _averages(rows: list[tuple[str, ...]]) -> list[tuple[str, float]]:
    """Average length per field over the docs that have the field, as Lucene does (ADR 0015)."""
    averages = []
    for i, name in enumerate(FIELDS):
        lengths = [n for r in rows if (n := len(r[i].split()))]
        averages.append((name, sum(lengths) / len(lengths) if lengths else 0.0))
    return averages


def build(kb: Kb, docs: list[Doc]) -> None:
    """Write .index/search.sqlite from scratch, then swap it in, so readers never see half."""
    kb.index_dir.mkdir(exist_ok=True)
    target = kb.index_dir / FILE
    tmp = target.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    with closing(sqlite3.connect(tmp)) as con, con:
        _fill(con, _rows(kb, docs))
    tmp.replace(target)


def _contents(path: Path) -> tuple[int, set[str]] | None:
    """Return the layout version and the doc paths of an index file, or None if unreadable."""
    try:
        with closing(sqlite3.connect(path)) as con:
            version = con.execute("PRAGMA user_version").fetchone()[0]
            return version, {p for (p,) in con.execute("SELECT path FROM notes")}
    except sqlite3.Error:
        return None


# Candidates in plain bm25() order; BM25F with a b per field then ranks them (docs/adr/0013).
_CANDIDATES = (
    "SELECT path, status, id, title, aliases, summary, body FROM notes"
    " WHERE notes MATCH ? AND (? = '' OR domain = ?) AND (? OR status != 'archived')"
    " ORDER BY bm25(notes, ?, ?, ?, ?, 1.0), path LIMIT ?"
)


@dataclass(frozen=True)
class Fields:
    """Per field, in FIELDS order: the weight, the length normalization b, the average length."""

    weight: tuple[float, ...]
    b: tuple[float, ...]
    average: tuple[float, ...]


def _fields(rank: SearchSettings, average: tuple[float, ...]) -> Fields:
    weight = (rank.id_weight, rank.title_weight, rank.alias_weight, rank.summary_weight, 1.0)
    b = (rank.id_b, rank.title_b, rank.alias_b, rank.summary_b, rank.body_b)
    return Fields(weight, b, average)


def bm25f(columns: Sequence[str], idfs: dict[str, float], fields: Fields, k1: float) -> float:
    """Score one doc by BM25F with a b per field (Robertson and Zaragoza 2009, eq. 3.19-3.21)."""
    norms = [
        (1 - b) + b * len(text.split()) / avg if avg else 1.0
        for text, b, avg in zip(columns, fields.b, fields.average, strict=True)
    ]
    padded = [f" {text}" for text in columns]
    score = 0.0
    for phrase, idf in idfs.items():
        # A phrase that starts with a space counts the tokens that start with it.
        tf = sum(
            w * text.count(phrase) / norm
            for text, w, norm in zip(padded, fields.weight, norms, strict=True)
        )
        score += idf * tf / (k1 + tf)
    return score


def idf(doc_freq: int, total: int) -> float:
    """Return the BM25 idf of a term in doc_freq of total docs, with the FTS5 floor."""
    return max(math.log((total - doc_freq + 0.5) / (doc_freq + 0.5)), _IDF_FLOOR)


@dataclass(frozen=True)
class SearchIndex:
    con: sqlite3.Connection
    root: Path
    total: int
    average: tuple[float, ...]

    @classmethod
    def _attach(cls, con: sqlite3.Connection, root: Path) -> "SearchIndex":
        total = con.execute("SELECT count(*) FROM notes").fetchone()[0]
        lengths = dict(con.execute("SELECT field, average FROM field_length").fetchall())
        return cls(con, root, total, tuple(lengths.get(f, 0.0) for f in FIELDS))

    @classmethod
    def open(cls, kb: Kb) -> "SearchIndex | None":
        """Return the index file when it holds exactly the current docs, each older than it."""
        path = kb.index_dir / FILE
        if not path.is_file():
            return None
        built = path.stat().st_mtime
        docs = kb.search_paths()
        if any(p.stat().st_mtime > built for p in docs):
            return None
        current = {_key(kb, p) for p in docs}
        if _contents(path) != (SCHEMA_VERSION, current):
            return None
        return cls._attach(sqlite3.connect(path), kb.root)

    @classmethod
    def memory(cls, kb: Kb) -> "SearchIndex":
        """Index every doc in memory, for a KB whose index file is missing or out of date."""
        con = sqlite3.connect(":memory:")
        _fill(con, _rows(kb, [Doc.load(p) for p in kb.search_paths()]))
        return cls._attach(con, kb.root)

    def close(self) -> None:
        self.con.close()

    def _idfs(self, terms: list[str]) -> dict[str, float]:
        """Return each term as a space-led phrase of its tokens, with its idf over all docs."""
        count = "SELECT count(*) FROM notes WHERE notes MATCH ?"
        return {
            f" {phrase}": idf(self.con.execute(count, [_match([term])]).fetchone()[0], self.total)
            for term in terms
            if (phrase := _tokens(term))
        }

    def rank(
        self, terms: list[str], limit: int, scope: Scope, rank: SearchSettings
    ) -> list[tuple[Path, float]]:
        """Return the best docs for any of the terms with their BM25F score, best first."""
        match = _match(terms)
        if not match:
            return []
        domain = scope.domain or ""
        weights = [rank.id_weight, rank.title_weight, rank.alias_weight, rank.summary_weight]
        params = [match, domain, domain, scope.include_inactive, *weights, rank.candidates]
        rows = self.con.execute(_CANDIDATES, params).fetchall()
        idfs, fields = self._idfs(terms), _fields(rank, self.average)
        scored = [
            (self.root / row[0], _scaled(bm25f(row[2:], idfs, fields, rank.k1), row[1], rank))
            for row in rows
        ]
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        return scored[:limit]


def _scaled(score: float, status: str, rank: SearchSettings) -> float:
    return score * rank.inactive_factor if status in INACTIVE else score
