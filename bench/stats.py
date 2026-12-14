"""Bootstrap confidence intervals and a paired randomization test over per-query scores."""

import random
import statistics
from collections.abc import Sequence

_LOW = 0.025
_HIGH = 0.975
_COIN = 0.5
_TOLERANCE = 1e-12


def mean_ci(scores: Sequence[float], n: int = 2000, seed: int = 7) -> tuple[float, float, float]:
    """Return the mean and its 95% bootstrap interval, resampling queries."""
    rnd = random.Random(seed)
    means = sorted(statistics.fmean(rnd.choices(scores, k=len(scores))) for _ in range(n))
    return statistics.fmean(scores), means[int(_LOW * n)], means[int(_HIGH * n) - 1]


def paired_p(a: Sequence[float], b: Sequence[float], n: int = 5000, seed: int = 7) -> float:
    """Return the two-sided p-value that systems a and b differ, by swapping scores per query."""
    rnd = random.Random(seed)
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    observed = abs(sum(diffs))
    hits = sum(
        abs(sum(d if rnd.random() < _COIN else -d for d in diffs)) >= observed - _TOLERANCE
        for _ in range(n)
    )
    return (hits + 1) / (n + 1)
