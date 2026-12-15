"""Keyword search: BM25F over weighted fields, glossary aliases, and merged queries."""

from contextlib import closing
from dataclasses import dataclass, replace

from keel.fts import Scope, SearchIndex
from keel.kb import Doc, Kb
from keel.text import fold, is_cjk, tokenize, word_pattern

SNIPPET_CHARS = 180
SNIPPETS_PER_HIT = 2


@dataclass(frozen=True)
class Snippet:
    line: int
    text: str
    heading: str


@dataclass(frozen=True)
class Hit:
    id: str
    path: str
    title: str
    summary: str
    status: str
    type: str
    score: float
    weak: bool
    snippets: list[Snippet]


def _mentions(text: str, name: str) -> bool:
    return name in text if is_cjk(name) else word_pattern(name).search(text) is not None


def _is_query_term(token: str) -> bool:
    """Keep a token unless it is a lone Latin letter: BM25 idf already weighs common words down."""
    return len(token) > 1 or is_cjk(token)


def expand_terms(kb: Kb, query: str) -> list[list[str]]:
    """Return one term group per query token, plus one per glossary row the query names."""
    lowered = fold(query)
    tokens = dict.fromkeys(tokenize(lowered))
    groups = [[t] for t in tokens if _is_query_term(t)]
    return groups + _glossary_groups(kb, lowered)


def _glossary_groups(kb: Kb, lowered: str) -> list[list[str]]:
    """Return the folded names of each glossary row that the query mentions by any name."""
    groups = []
    for row in kb.glossary():
        names = [fold(n) for n in row.names]
        if any(_mentions(lowered, n) for n in names if n):
            groups.append(names)
    return groups


def _snippets(doc: Doc, terms: list[str]) -> list[Snippet]:
    """Return the best matching lines, each with the heading it sits under, for get --section."""
    ranked, heading = [], ""
    body_lines = doc.text.splitlines()[doc.offset :]
    for number, line in enumerate(body_lines, doc.offset + 1):
        if line.startswith("#"):
            heading = line.lstrip("#").strip()
        lowered = fold(line)
        if hits := sum(1 for t in terms if t in lowered):
            ranked.append((-hits, number, line.strip()[:SNIPPET_CHARS], heading))
    best = sorted(ranked)[:SNIPPETS_PER_HIT]
    return [Snippet(number, text, under) for _, number, text, under in best]


def _hit(kb: Kb, doc: Doc, score: float, terms: list[str]) -> Hit:
    return Hit(
        id=doc.id,
        path=kb.show(doc.path),
        title=doc.field("title"),
        summary=doc.field("summary"),
        status=doc.status,
        type=doc.type,
        score=round(score, 1),
        weak=score < kb.config.search.weak_score,
        snippets=_snippets(doc, terms),
    )


def search(
    kb: Kb,
    query: str,
    n: int | None = None,
    domain: str | None = None,
    *,
    include_inactive: bool = False,
) -> list[Hit]:
    scope = Scope(domain, include_inactive)
    with closing(_index(kb)) as index:
        return _search(kb, query, n or kb.config.search.results, scope, index)


def _index(kb: Kb) -> SearchIndex:
    return SearchIndex.open(kb) or SearchIndex.memory(kb)


def _search(kb: Kb, query: str, n: int, scope: Scope, index: SearchIndex) -> list[Hit]:
    """Rank the docs for one query by BM25F; only the top n are read, for their snippets."""
    terms = sorted({t for group in expand_terms(kb, query) for t in group})
    if not terms:
        return []
    ranked = index.rank(terms, n, scope, kb.config.search)
    return [_hit(kb, Doc.load(path), score, terms) for path, score in ranked if path.is_file()]


def search_many(
    kb: Kb,
    queries: list[str],
    n: int | None = None,
    domain: str | None = None,
    *,
    include_inactive: bool = False,
) -> list[Hit]:
    """Search each query, then merge the lists by reciprocal rank fusion."""
    n = n or kb.config.search.results
    scope = Scope(domain, include_inactive)
    with closing(_index(kb)) as index:
        lists = [_search(kb, query, n, scope, index) for query in queries]
    return lists[0] if len(lists) == 1 else _fuse(lists, n, kb.config.search.rrf_k)


def _fuse(lists: list[list[Hit]], n: int, rrf_k: int) -> list[Hit]:
    """Merge ranked lists: rank r in one list adds 1 / (rrf_k + r) to the doc."""
    fused: dict[str, float] = {}
    best: dict[str, Hit] = {}
    for hits in lists:
        for rank, hit in enumerate(hits):
            fused[hit.id] = fused.get(hit.id, 0.0) + 1 / (rrf_k + rank)
            best[hit.id] = _stronger(best.get(hit.id), hit)
    ranked = sorted(fused, key=lambda doc_id: (-fused[doc_id], doc_id))
    return [best[doc_id] for doc_id in ranked[:n]]


def _stronger(seen: Hit | None, hit: Hit) -> Hit:
    """Keep the higher score of a doc found by two queries; it is weak only if both are weak."""
    if seen is None:
        return hit
    top = hit if hit.score > seen.score else seen
    return replace(top, weak=seen.weak and hit.weak)
