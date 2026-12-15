"""Keyword search: weighted fields, glossary aliases, and merged queries."""

import re
from dataclasses import dataclass, replace

from keel.fts import SearchIndex, idf
from keel.kb import Doc, Kb, SearchSettings
from keel.text import fold, is_cjk, term_pattern, tokenize, word_pattern

INACTIVE = frozenset({"deprecated", "superseded"})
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


def _is_query_term(token: str, stopwords: frozenset[str]) -> bool:
    """Keep a token unless it is a stopword, a lone Latin letter, or only punctuation."""
    meaningful = len(token) > 1 or is_cjk(token)
    return meaningful and token not in stopwords and any(c.isalnum() for c in token)


def expand_terms(kb: Kb, query: str) -> list[list[str]]:
    """Return one term group per query token, plus one per glossary row the query names."""
    lowered = fold(query)
    tokens = dict.fromkeys(tokenize(lowered))
    groups = [[t] for t in tokens if _is_query_term(t, kb.stopwords)]
    return groups + _glossary_groups(kb, lowered)


def _glossary_groups(kb: Kb, lowered: str) -> list[list[str]]:
    """Return the folded names of each glossary row that the query mentions by any name."""
    groups = []
    for row in kb.glossary():
        names = [fold(n) for n in row.names]
        if any(_mentions(lowered, n) for n in names if n):
            groups.append(names)
    return groups


def _weighted_fields(doc: Doc, rank: SearchSettings) -> list[tuple[str, float]]:
    return [
        (fold(doc.field("title")), rank.title_weight),
        (fold(doc.field("summary")), rank.summary_weight),
        (fold(" ".join(doc.items("aliases"))), rank.alias_weight),
        (fold(doc.id), rank.id_weight),
    ]


def _term_hits(pattern: re.Pattern[str], doc: Doc, body: str, rank: SearchSettings) -> float:
    """Count field matches times the field weight, plus body matches up to a cap."""
    fields = _weighted_fields(doc, rank)
    hits = sum(weight * len(pattern.findall(text)) for text, weight in fields)
    return hits + min(len(pattern.findall(body)), rank.body_hit_cap)


def _score(
    doc: Doc, groups: list[list[str]], weights: dict[str, float], rank: SearchSettings
) -> float:
    """Score field matches per term, weighted by term rarity, plus a bonus for covering groups."""
    body = fold(doc.body)
    score, covered, possible = 0.0, 0.0, 0.0
    for group in groups:
        group_weight = max(weights.get(t, 1.0) for t in group)
        possible += group_weight
        group_score = sum(
            weights.get(t, 1.0) * _term_hits(term_pattern(t), doc, body, rank) for t in group
        )
        if group_score:
            covered += group_weight
            score += group_score
    if not score:
        return 0.0
    score += rank.coverage_weight * len(groups) * (covered / possible) ** 2 if possible else 0.0
    return score * rank.inactive_factor if doc.status in INACTIVE else score


@dataclass(frozen=True)
class _Scope:
    """Which docs a search may return."""

    domain: str | None
    include_inactive: bool


def _candidates(
    kb: Kb, terms: list[str], domain: str | None, index: SearchIndex | None
) -> tuple[list[Doc], dict[str, float]]:
    """Return the docs worth scoring and an idf weight per term, from the index or a file scan."""
    if index is not None:
        docs = [
            Doc.load(p)
            for p in index.candidates(terms, kb.config.search.candidates, domain)
            if p.is_file()
        ]
        freq, total = index.doc_freq(terms), index.total
    else:
        docs, freq, total = _scan(kb, terms)
    return docs, {t: idf(max(freq.get(t, 0), 1), total) for t in terms}


def _scan(kb: Kb, terms: list[str]) -> tuple[list[Doc], dict[str, int], int]:
    """Load every doc, for a KB without a current search index, and count the docs per term."""
    docs = [Doc.load(p) for p in kb.search_paths()]
    return docs, _doc_freq(docs, terms), len(docs)


def _doc_freq(docs: list[Doc], terms: list[str]) -> dict[str, int]:
    texts = [fold(d.text) for d in docs]
    return {t: sum(1 for text in texts if term_pattern(t).search(text)) for t in terms}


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


def _in_scope(doc: Doc, domain: str | None, *, include_inactive: bool) -> bool:
    if domain and doc.field("domain") != domain:
        return False
    return include_inactive or doc.status != "archived"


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
    scope = _Scope(domain, include_inactive)
    return _search(kb, query, n or kb.config.search.results, scope, SearchIndex.open(kb))


def _search(kb: Kb, query: str, n: int, scope: _Scope, index: SearchIndex | None) -> list[Hit]:
    """Rank the docs for one query; only the top n get snippets, which cost a pass per doc."""
    groups = expand_terms(kb, query)
    if not groups:
        return []
    terms = sorted({t for group in groups for t in group})
    docs, weights = _candidates(kb, terms, scope.domain, index)
    rank = kb.config.search
    docs = [d for d in docs if _in_scope(d, scope.domain, include_inactive=scope.include_inactive)]
    scored = [(round(score, 1), d) for d in docs if (score := _score(d, groups, weights, rank))]
    scored.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [_hit(kb, doc, score, terms) for score, doc in scored[:n]]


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
    scope, index = _Scope(domain, include_inactive), SearchIndex.open(kb)
    if len(queries) == 1:
        return _search(kb, queries[0], n, scope, index)
    fused: dict[str, float] = {}
    best: dict[str, Hit] = {}
    for query in queries:
        for rank, hit in enumerate(_search(kb, query, n, scope, index)):
            fused[hit.id] = fused.get(hit.id, 0.0) + 1 / (kb.config.search.rrf_k + rank)
            best[hit.id] = _stronger(best.get(hit.id), hit)
    ranked = sorted(fused, key=lambda doc_id: (-fused[doc_id], doc_id))
    return [best[doc_id] for doc_id in ranked[:n]]


def _stronger(seen: Hit | None, hit: Hit) -> Hit:
    """Keep the higher score of a doc found by two queries; it is weak only if both are weak."""
    if seen is None:
        return hit
    top = hit if hit.score > seen.score else seen
    return replace(top, weak=seen.weak and hit.weak)
