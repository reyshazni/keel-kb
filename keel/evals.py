"""Retrieval regression on evals/golden.jsonl: recall@k and MRR, zero LLM tokens."""

import json
from dataclasses import dataclass, field

from keel.frontmatter import as_list
from keel.kb import Kb
from keel.search import search


@dataclass(frozen=True)
class Miss:
    question: str
    expected: list[str]
    got: list[str]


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
    lines = kb.evals.read_text(encoding="utf-8").splitlines()
    report = EvalReport()
    for case in (json.loads(x) for x in lines if x.strip() and not x.startswith("//")):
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
            report.misses.append(Miss(case["q"], sorted(expected), got))
    return report
