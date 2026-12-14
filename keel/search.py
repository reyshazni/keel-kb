"""Keyword search: weighted fields, glossary aliases, and an optional ripgrep prefilter."""

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from keel.fts import SearchIndex, idf
from keel.kb import Doc, Kb, is_skipped
from keel.text import is_cjk, term_pattern, tokenize, word_pattern

# ponytail: one cutoff tuned on bench/questions.jsonl, make it per KB if real KBs disagree.
WEAK_SCORE = 6
TITLE_WEIGHT = 5
ALIAS_WEIGHT = 4
SUMMARY_WEIGHT = 3
ID_WEIGHT = 3
BODY_HIT_CAP = 5
COVERAGE_WEIGHT = 4
INACTIVE_FACTOR = 0.3
INACTIVE = frozenset({"deprecated", "superseded"})
SNIPPET_CHARS = 180
SNIPPETS_PER_HIT = 2
RG_TIMEOUT_SECONDS = 30
CANDIDATES = 200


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


def expand_terms(kb: Kb, query: str) -> list[list[str]]:
    """Return one term group per query token, plus one per glossary row the query names."""
    lowered = query.lower()
    tokens = tokenize(lowered)
    groups = [[t] for t in tokens if (len(t) > 1 or is_cjk(t)) and t not in kb.stopwords]
    for row in kb.glossary():
        names = [n.lower() for n in row.names]
        if any(_mentions(lowered, n) for n in names if n):
            groups.append(names)
    return groups


def _rg_candidates(kb: Kb, terms: list[str]) -> list[Path] | None:
    """Files that contain any term, or None when ripgrep is missing or fails."""
    rg = shutil.which("rg")
    if not rg or not kb.kb.exists():
        return None
    cmd = [rg, "-l", "-i", "-F", "--glob", "*.md", "--glob", "!archive/**"]
    for term in terms:
        cmd += ["-e", term]
    cmd.append(str(kb.kb))
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=RG_TIMEOUT_SECONDS, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode not in {0, 1}:
        return None
    return [Path(p) for p in out.stdout.splitlines() if not is_skipped(Path(p).name)]


def _score(doc: Doc, groups: list[list[str]], weights: dict[str, float]) -> float:
    """Score field matches per term, weighted by term rarity, plus a bonus for covering groups."""
    fields = [
        (doc.field("title").lower(), TITLE_WEIGHT),
        (doc.field("summary").lower(), SUMMARY_WEIGHT),
        (" ".join(doc.items("aliases")).lower(), ALIAS_WEIGHT),
        (doc.id.lower(), ID_WEIGHT),
    ]
    body = doc.body.lower()
    score, covered, possible = 0.0, 0.0, 0.0
    for group in groups:
        group_weight = max(weights.get(t, 1.0) for t in group)
        possible += group_weight
        group_score = 0.0
        for term in group:
            pattern = term_pattern(term)
            hits = sum(weight * len(pattern.findall(text)) for text, weight in fields)
            hits += min(len(pattern.findall(body)), BODY_HIT_CAP)
            group_score += weights.get(term, 1.0) * hits
        if group_score:
            covered += group_weight
            score += group_score
    if not score:
        return 0.0
    score += COVERAGE_WEIGHT * len(groups) * (covered / possible) ** 2 if possible else 0.0
    return score * INACTIVE_FACTOR if doc.status in INACTIVE else score


def _candidates(kb: Kb, terms: list[str], domain: str | None) -> tuple[list[Doc], dict[str, float]]:
    """Return the docs worth scoring and an idf weight per term, from the index or a file scan."""
    glossary = kb.glossary_path.resolve()
    index = SearchIndex.open(kb)
    if index is not None:
        docs = [Doc.load(p) for p in index.candidates(terms, CANDIDATES, domain) if p.is_file()]
        freq, total = index.doc_freq(terms), index.total
    else:
        paths = _rg_candidates(kb, terms)
        scanned = paths if paths is not None else list(kb.doc_paths())
        docs = [Doc.load(p) for p in scanned if p.resolve() != glossary]
        total = sum(1 for p in kb.doc_paths() if p.resolve() != glossary)
        lowered = [d.text.lower() for d in docs]
        freq = {t: sum(1 for x in lowered if term_pattern(t).search(x)) for t in terms}
    return docs, {t: idf(max(freq.get(t, 0), 1), total) for t in terms}


def _snippets(doc: Doc, terms: list[str]) -> list[Snippet]:
    """Return the best matching lines, each with the heading it sits under, for get --section."""
    ranked, heading = [], ""
    for number, line in enumerate(doc.text.splitlines(), 1):
        if number > doc.offset and line.startswith("#"):
            heading = line.lstrip("#").strip()
        lowered = line.lower()
        hits = sum(1 for t in terms if t in lowered)
        if number > doc.offset and hits:
            ranked.append((-hits, number, line.strip()[:SNIPPET_CHARS], heading))
    best = sorted(ranked)[:SNIPPETS_PER_HIT]
    return [Snippet(number, text, under) for _, number, text, under in best]


def search(
    kb: Kb, query: str, n: int = 5, domain: str | None = None, *, include_inactive: bool = False
) -> list[Hit]:
    groups = expand_terms(kb, query)
    if not groups:
        return []
    terms = sorted({t for group in groups for t in group})
    docs, weights = _candidates(kb, terms, domain)
    hits = []
    for doc in docs:
        if domain and doc.field("domain") != domain:
            continue
        if not include_inactive and doc.status == "archived":
            continue
        score = _score(doc, groups, weights)
        if not score:
            continue
        hits.append(
            Hit(
                id=doc.id,
                path=kb.show(doc.path),
                title=doc.field("title"),
                summary=doc.field("summary"),
                status=doc.status,
                type=doc.type,
                score=round(score, 1),
                weak=score < WEAK_SCORE,
                snippets=_snippets(doc, terms),
            )
        )
    hits.sort(key=lambda h: (-h.score, h.id))
    return hits[:n]
