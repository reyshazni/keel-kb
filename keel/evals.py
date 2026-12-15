"""Retrieval regression on evals/golden.jsonl: recall@k and MRR, zero LLM tokens."""

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from keel.errors import KeelError
from keel.frontmatter import as_list
from keel.kb import Kb
from keel.search import search


@dataclass(frozen=True)
class Miss:
    question: str
    expected: list[str]
    got: list[str]
    unknown: list[str] = field(default_factory=list)


@dataclass
class EvalReport:
    cases: int = 0
    hits: int = 0
    reciprocal_rank: float = 0.0
    misses: list[Miss] = field(default_factory=list)

    @property
    def recall(self) -> float:
        return self.hits / self.cases if self.cases else 0.0

    @property
    def mrr(self) -> float:
        return self.reciprocal_rank / self.cases if self.cases else 0.0


def run_eval(kb: Kb, k: int) -> EvalReport | None:
    """None when there is no golden file; cases without expect_ids are skipped."""
    if not kb.evals.exists():
        return None
    report = EvalReport()
    known = set(kb.by_id())
    for case in _cases(kb):
        expected = set(as_list(case.get("expect_ids")))
        if not expected:
            continue
        report.cases += 1
        got = [hit.id for hit in search(kb, case["q"], n=k)]
        rank = next((i for i, doc_id in enumerate(got, 1) if doc_id in expected), None)
        if rank:
            report.hits += 1
            report.reciprocal_rank += 1.0 / rank
        else:
            report.misses.append(Miss(case["q"], sorted(expected), got, sorted(expected - known)))
    return report


def _cases(kb: Kb) -> Iterator[dict[str, Any]]:
    """Yield each case of the golden file, or raise a KeelError that names the bad line."""
    lines = kb.evals.read_text(encoding="utf-8-sig").splitlines()
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text.startswith("//"):
            continue
        where = f"evals/golden.jsonl line {number}"
        try:
            case = json.loads(text)
        except ValueError as e:
            msg = f"{where}: invalid JSON ({e})"
            raise KeelError(msg) from None
        if not isinstance(case, dict):
            msg = f'{where}: must be a JSON object, for example {{"q": "a question"}}'
            raise KeelError(msg)
        if not isinstance(case.get("q"), str) or not case["q"].strip():
            msg = f'{where}: needs "q", the question as text'
            raise KeelError(msg)
        yield case
