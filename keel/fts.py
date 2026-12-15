"""BM25F search in stdlib sqlite3 FTS5: an index file built by keel index, else one in memory."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from keel.kb import Doc, Kb, SearchSettings
from keel.text import tokenize

FILE = "search.sqlite"
# Raised when the table changes, so keel reads no index file in an older layout.
SCHEMA_VERSION = 3
_TOKENIZER = "unicode61 remove_diacritics 0 tokenchars '-./_'"
_SCHEMA = (
    "CREATE VIRTUAL TABLE notes USING fts5(id, title, aliases, summary, body, path UNINDEXED, "
    f'domain UNINDEXED, status UNINDEXED, tokenize="{_TOKENIZER}")'
)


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
    con.executemany("INSERT INTO notes VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
    con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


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


# BM25F over id, title, aliases, summary, body; inactive docs scaled down (docs/adr/0013).
_RANK = (
    "SELECT path, -bm25(notes, ?, ?, ?, ?, 1.0)"
    " * (CASE WHEN status IN ('deprecated', 'superseded') THEN ? ELSE 1 END) AS score"
    " FROM notes WHERE notes MATCH ? AND (? = '' OR domain = ?) AND (? OR status != 'archived')"
    " ORDER BY score DESC, path LIMIT ?"
)


def _params(match: str, limit: int, scope: Scope, rank: SearchSettings) -> list[object]:
    weights = [rank.id_weight, rank.title_weight, rank.alias_weight, rank.summary_weight]
    domain = scope.domain or ""
    return [*weights, rank.inactive_factor, match, domain, domain, scope.include_inactive, limit]


@dataclass(frozen=True)
class SearchIndex:
    con: sqlite3.Connection
    root: Path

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
        return cls(sqlite3.connect(path), kb.root)

    @classmethod
    def memory(cls, kb: Kb) -> "SearchIndex":
        """Index every doc in memory, for a KB whose index file is missing or out of date."""
        con = sqlite3.connect(":memory:")
        _fill(con, _rows(kb, [Doc.load(p) for p in kb.search_paths()]))
        return cls(con, kb.root)

    def close(self) -> None:
        self.con.close()

    def rank(
        self, terms: list[str], limit: int, scope: Scope, rank: SearchSettings
    ) -> list[tuple[Path, float]]:
        """Return the best docs for any of the terms with their BM25F score, best first."""
        match = _match(terms)
        if not match:
            return []
        rows = self.con.execute(_RANK, _params(match, limit, scope, rank)).fetchall()
        return [(self.root / p, s) for p, s in rows]
