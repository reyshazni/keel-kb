"""Keyword search: weighted fields, glossary aliases, and an optional ripgrep prefilter."""

import re
import shutil
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from keel.fts import SearchIndex, idf
from keel.kb import Doc, Kb, SearchSettings, is_skipped
from keel.text import fold, is_cjk, term_pattern, tokenize, word_pattern

INACTIVE = frozenset({"deprecated", "superseded"})
SNIPPET_CHARS = 180
SNIPPETS_PER_HIT = 2
RG_TIMEOUT_SECONDS = 30
# A Latin letter in a ripgrep pattern also matches its accented forms, precomposed or not.
_RG_LETTER = "[{}À-ɏ][̀-ͯ]*"
# ripgrep exits 1 when nothing matches, which is not a failure.
_RG_OK = frozenset({0, 1})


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


def _rg_pattern(term: str) -> str:
    letters = (_RG_LETTER.format(c) if c.isascii() and c.isalpha() else re.escape(c) for c in term)
    return "".join(letters)


def _rg_candidates(kb: Kb, terms: list[str]) -> list[Path] | None:
    """Files that contain any term, or None when ripgrep is missing or fails."""
    rg = shutil.which("rg")
    if not rg or not kb.kb.exists():
        return None
    cmd = [rg, "-l", "-i", "--glob", "*.md", "--glob", "!archive/**"]
    for term in terms:
        cmd += ["-e", _rg_pattern(term)]
    cmd.append(str(kb.kb))
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=RG_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode not in _RG_OK:
        return None
    return [p for p in map(Path, out.stdout.splitlines()) if not is_skipped(p.name)]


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


def _candidates(kb: Kb, terms: list[str], domain: str | None) -> tuple[list[Doc], dict[str, float]]:
    """Return the docs worth scoring and an idf weight per term, from the index or a file scan."""
    index = SearchIndex.open(kb)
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
    """Load the docs ripgrep finds, else every doc, and count the docs each term is in."""
    every = kb.search_paths()
    found = _rg_candidates(kb, terms)
    glossary = kb.glossary_path.resolve()
    scanned = every if found is None else [p for p in found if p.resolve() != glossary]
    docs = [Doc.load(p) for p in scanned]
    return docs, _doc_freq(docs, terms), len(every)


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
    groups = expand_terms(kb, query)
    if not groups:
        return []
    terms = sorted({t for group in groups for t in group})
    docs, weights = _candidates(kb, terms, domain)
    rank = kb.config.search
    docs = [d for d in docs if _in_scope(d, domain, include_inactive=include_inactive)]
    hits = [_hit(kb, d, score, terms) for d in docs if (score := _score(d, groups, weights, rank))]
    hits.sort(key=lambda h: (-h.score, h.id))
    return hits[: n or rank.results]


def search_many(
    kb: Kb,
    queries: list[str],
    n: int | None = None,
    domain: str | None = None,
    *,
    include_inactive: bool = False,
) -> list[Hit]:
    """Search each query, then merge the lists by reciprocal rank fusion."""
    if len(queries) == 1:
        return search(kb, queries[0], n, domain, include_inactive=include_inactive)
    n = n or kb.config.search.results
    fused: dict[str, float] = {}
    best: dict[str, Hit] = {}
    for query in queries:
        for rank, hit in enumerate(search(kb, query, n, domain, include_inactive=include_inactive)):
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
