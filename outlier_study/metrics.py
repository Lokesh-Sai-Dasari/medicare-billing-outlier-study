"""How well does a ranking put the later-excluded providers near the top?

Everything here works on *ranks*: rank 1 is the provider a method considers
the most unusual. With N providers and a review budget of the top `frac`,
`k = ceil(frac * N)` providers get flagged.

    recall at k    = share of the later-excluded providers that are flagged
    lift           = recall / frac  (1.0 = no better than picking at random)
    precision at k = share of the flagged providers that were later excluded
"""

from __future__ import annotations

import math

import numpy as np


def top_k_count(n: int, frac: float) -> int:
    """Number of providers in the top `frac` of a list of `n`."""
    if not 0 < frac <= 1:
        raise ValueError("frac must be in (0, 1]")
    return min(n, math.ceil(frac * n - 1e-9))


def descending_ranks(scores, rng: np.random.Generator) -> np.ndarray:
    """Rank 1 = highest score. Ties are broken at random (seeded), not by row
    order, so a method cannot gain from the order of the input file."""
    scores = np.asarray(scores, dtype=float)
    if np.isnan(scores).any():
        raise ValueError("scores must not contain NaN")
    tiebreak = rng.random(scores.shape[0])
    order = np.lexsort((tiebreak, -scores))
    ranks = np.empty(scores.shape[0], dtype=np.int64)
    ranks[order] = np.arange(1, scores.shape[0] + 1)
    return ranks


def ties_at_cutoff(scores, k: int) -> int:
    """How many items share the score of the k-th highest one.

    If this is large, which of the tied items land in the top k is decided by
    the random tie-break, and the result for that cut-off is partly luck.
    """
    scores = np.asarray(scores, dtype=float)
    if not 1 <= k <= scores.size:
        raise ValueError("k must be between 1 and the number of scores")
    cutoff = np.partition(scores, scores.size - k)[scores.size - k]
    return int((scores == cutoff).sum())


def recall_at_k(positive_ranks, k: int) -> float:
    """Share of positives whose rank is within the top `k`."""
    positive_ranks = np.asarray(positive_ranks)
    if positive_ranks.size == 0:
        return float("nan")
    return float((positive_ranks <= k).mean())


def lift(recall: float, frac: float) -> float:
    """Recall divided by the recall a random ranking would reach."""
    return recall / frac


def auroc_contributions(positive_ranks, n: int) -> np.ndarray:
    """For each positive, the share of negatives ranked below it.

    The mean of these values is the AUROC, which makes it easy to bootstrap.
    """
    positive_ranks = np.asarray(positive_ranks, dtype=float)
    n_pos = positive_ranks.size
    n_neg = n - n_pos
    if n_pos == 0 or n_neg == 0:
        return np.array([], dtype=float)
    # positives ranked below positive i (0 for the lowest-ranked positive)
    positives_below = n_pos - 1 - np.argsort(np.argsort(positive_ranks))
    return (n - positive_ranks - positives_below) / n_neg


def auroc_from_ranks(positive_ranks, n: int) -> float:
    """Chance that a random positive is ranked above a random negative."""
    contributions = auroc_contributions(positive_ranks, n)
    return float(contributions.mean()) if contributions.size else float("nan")


def bootstrap_mean_interval(
    per_positive_values, n_boot: int, rng: np.random.Generator, level: float = 0.95
) -> tuple[float, float]:
    """Percentile bootstrap interval for a mean over the labelled providers.

    Recall at k is the mean of a hit/miss flag and the AUROC is the mean of
    `auroc_contributions`, so both use this. Only the labelled providers are
    resampled: the flagging threshold is set by the whole population, of which
    they are under 0.1%, so it is held fixed.
    """
    values = np.asarray(per_positive_values, dtype=float)
    if values.size == 0:
        return float("nan"), float("nan")
    idx = rng.integers(0, values.size, size=(n_boot, values.size))
    means = values[idx].mean(axis=1)
    alpha = (1 - level) / 2
    low, high = np.quantile(means, [alpha, 1 - alpha])
    return float(low), float(high)


def paired_difference_interval(
    ranks_a, ranks_b, k: int, n_boot: int, rng: np.random.Generator, level: float = 0.95
) -> tuple[float, float, float]:
    """Recall-at-k of method A minus method B, with a paired bootstrap interval.

    `ranks_a[i]` and `ranks_b[i]` are the two methods' ranks of the same
    labelled provider, so each resample keeps the pairs together.
    """
    hit_a = (np.asarray(ranks_a) <= k).astype(float)
    hit_b = (np.asarray(ranks_b) <= k).astype(float)
    if hit_a.size == 0:
        return float("nan"), float("nan"), float("nan")
    diff = hit_a - hit_b
    idx = rng.integers(0, diff.size, size=(n_boot, diff.size))
    values = diff[idx].mean(axis=1)
    alpha = (1 - level) / 2
    low, high = np.quantile(values, [alpha, 1 - alpha])
    return float(diff.mean()), float(low), float(high)


def paired_auroc_difference_interval(
    ranks_a, ranks_b, n: int, n_boot: int, rng: np.random.Generator, level: float = 0.95
) -> tuple[float, float, float]:
    """AUROC of method A minus method B over the same labelled providers."""
    diff = auroc_contributions(ranks_a, n) - auroc_contributions(ranks_b, n)
    if diff.size == 0:
        return float("nan"), float("nan"), float("nan")
    idx = rng.integers(0, diff.size, size=(n_boot, diff.size))
    values = diff[idx].mean(axis=1)
    alpha = (1 - level) / 2
    low, high = np.quantile(values, [alpha, 1 - alpha])
    return float(diff.mean()), float(low), float(high)


def permutation_p_value(
    hits: int, n: int, k: int, n_pos: int, n_perm: int, rng: np.random.Generator
) -> float:
    """One-sided p-value: how often would shuffled labels do at least as well?

    Shuffling the labels over the providers puts a hypergeometric number of
    positives in the top k, so the shuffles are drawn from that distribution
    directly instead of permuting a million-row array `n_perm` times.
    """
    if n_pos == 0:
        return float("nan")
    simulated = rng.hypergeometric(k, n - k, n_pos, size=n_perm)
    return float((1 + (simulated >= hits).sum()) / (n_perm + 1))


def evaluate_ranking(
    ranks, is_positive, fracs, n_boot: int, n_perm: int, rng: np.random.Generator
) -> dict:
    """All metrics for one ranking against one set of labels."""
    ranks = np.asarray(ranks)
    is_positive = np.asarray(is_positive).astype(bool)
    n = int(ranks.size)
    positive_ranks = ranks[is_positive]
    n_pos = int(positive_ranks.size)
    result: dict = {"n": n, "n_pos": n_pos, "at": {}}
    auroc = auroc_from_ranks(positive_ranks, n)
    lo, hi = bootstrap_mean_interval(
        auroc_contributions(positive_ranks, n), n_boot, rng
    )
    result["auroc"] = {"value": auroc, "ci95": [lo, hi]}
    for frac in fracs:
        k = top_k_count(n, frac)
        hits = int((positive_ranks <= k).sum())
        recall = recall_at_k(positive_ranks, k)
        lo, hi = bootstrap_mean_interval(positive_ranks <= k, n_boot, rng)
        result["at"][f"{frac:g}"] = {
            "frac": frac,
            "k": k,
            "hits": hits,
            "recall": recall,
            "recall_ci95": [lo, hi],
            "lift": lift(recall, frac) if n_pos else float("nan"),
            "lift_ci95": [lift(lo, frac), lift(hi, frac)],
            "precision": hits / k if k else float("nan"),
            "permutation_p": permutation_p_value(hits, n, k, n_pos, n_perm, rng),
        }
    return result


def recall_curve(ranks, is_positive, fracs) -> list[dict]:
    """Recall at a list of review budgets (for the chart)."""
    ranks = np.asarray(ranks)
    positive_ranks = ranks[np.asarray(is_positive).astype(bool)]
    n = int(ranks.size)
    return [
        {"frac": frac, "recall": recall_at_k(positive_ranks, top_k_count(n, frac))}
        for frac in fracs
    ]
