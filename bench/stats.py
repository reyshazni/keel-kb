"""Bootstrap confidence intervals and a paired randomization test over per-query scores.

Stdlib only. Both resample queries, so they answer: would the result hold on other questions like these?
"""
import random
import statistics


def mean_ci(scores, n=2000, seed=7):
    """Mean and 95% bootstrap interval of per-query scores."""
    rnd = random.Random(seed)
    k = len(scores)
    means = sorted(statistics.fmean(rnd.choices(scores, k=k)) for _ in range(n))
    return statistics.fmean(scores), means[int(0.025 * n)], means[int(0.975 * n) - 1]


def paired_p(a, b, n=5000, seed=7):
    """Two-sided p-value that systems a and b differ, by randomly swapping their score per query."""
    rnd = random.Random(seed)
    diffs = [x - y for x, y in zip(a, b)]
    observed = abs(sum(diffs))
    hits = sum(abs(sum(d if rnd.random() < 0.5 else -d for d in diffs)) >= observed - 1e-12 for _ in range(n))
    return (hits + 1) / (n + 1)


if __name__ == "__main__":
    m, lo, hi = mean_ci([1.0] * 50 + [0.0] * 50)
    assert lo < 0.5 < hi and m == 0.5, (m, lo, hi)
    assert paired_p([1.0] * 40, [0.0] * 40) < 0.01
    assert paired_p([1.0, 0.0] * 20, [0.0, 1.0] * 20) > 0.5
    print("stats ok")
