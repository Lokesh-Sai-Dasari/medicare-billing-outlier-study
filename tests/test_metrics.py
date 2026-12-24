import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from outlier_study import metrics


def rng():
    return np.random.default_rng(0)


def test_top_k_count_rounds_up_and_never_exceeds_n():
    assert metrics.top_k_count(1000, 0.01) == 10
    assert metrics.top_k_count(1001, 0.01) == 11
    assert metrics.top_k_count(50, 0.01) == 1
    assert metrics.top_k_count(200, 0.05) == 10
    assert metrics.top_k_count(7, 1.0) == 7
    with pytest.raises(ValueError):
        metrics.top_k_count(10, 0)


def test_descending_ranks_put_the_highest_score_first():
    ranks = metrics.descending_ranks([0.1, 9.0, 3.0, -2.0], rng())
    assert ranks.tolist() == [3, 1, 2, 4]


def test_ties_get_distinct_ranks_that_do_not_follow_row_order():
    scores = np.zeros(2000)
    ranks = metrics.descending_ranks(scores, rng())
    assert sorted(ranks.tolist()) == list(range(1, 2001))
    assert ranks.tolist() != list(range(1, 2001))


def test_nan_scores_are_rejected():
    with pytest.raises(ValueError):
        metrics.descending_ranks([1.0, float("nan")], rng())


def test_recall_at_k():
    assert metrics.recall_at_k([1, 5, 50, 500], 10) == 0.5
    assert metrics.recall_at_k([1, 5, 50, 500], 500) == 1.0
    assert metrics.recall_at_k([11], 10) == 0.0
    assert np.isnan(metrics.recall_at_k([], 10))


def test_lift_is_recall_over_share_flagged():
    assert metrics.lift(0.05, 0.01) == pytest.approx(5.0)
    assert metrics.lift(0.05, 0.05) == pytest.approx(1.0)


def test_auroc_matches_scikit_learn():
    generator = np.random.default_rng(3)
    scores = generator.normal(size=500)
    labels = (generator.random(500) < 0.1).astype(int)
    scores[labels == 1] += 0.8
    ranks = metrics.descending_ranks(scores, rng())
    ours = metrics.auroc_from_ranks(ranks[labels == 1], 500)
    assert ours == pytest.approx(roc_auc_score(labels, scores))


def test_auroc_extremes():
    assert metrics.auroc_from_ranks([1, 2, 3], 100) == 1.0
    assert metrics.auroc_from_ranks([98, 99, 100], 100) == 0.0


def test_bootstrap_interval_brackets_the_mean_and_is_reproducible():
    hits = np.array([1] * 30 + [0] * 70)
    low, high = metrics.bootstrap_mean_interval(hits, 2000, np.random.default_rng(1))
    again = metrics.bootstrap_mean_interval(hits, 2000, np.random.default_rng(1))
    assert (low, high) == again
    assert low < 0.30 < high
    assert 0.18 < low and high < 0.42


def test_bootstrap_interval_of_no_labels_is_nan():
    low, high = metrics.bootstrap_mean_interval([], 100, rng())
    assert np.isnan(low) and np.isnan(high)


def test_paired_difference_sees_a_real_gap_and_no_gap():
    better = np.array([1] * 60 + [1000] * 40)   # 60% of positives in the top 10
    worse = np.array([1] * 20 + [1000] * 80)    # 20%
    diff, low, high = metrics.paired_difference_interval(better, worse, 10, 2000, rng())
    assert diff == pytest.approx(0.4)
    assert low > 0
    diff, low, high = metrics.paired_difference_interval(better, better, 10, 2000, rng())
    assert (diff, low, high) == (0.0, 0.0, 0.0)


def test_permutation_p_value_is_small_for_a_strong_ranking_and_large_for_chance():
    strong = metrics.permutation_p_value(hits=40, n=100_000, k=1000, n_pos=100,
                                         n_perm=5000, rng=rng())
    chance = metrics.permutation_p_value(hits=1, n=100_000, k=1000, n_pos=100,
                                         n_perm=5000, rng=rng())
    assert strong == pytest.approx(1 / 5001)
    assert chance > 0.3


def test_evaluate_ranking_end_to_end():
    n = 10_000
    is_positive = np.zeros(n, dtype=bool)
    is_positive[:50] = True
    scores = np.zeros(n)
    scores[:10] = 5.0  # 10 of the 50 positives get the top scores
    ranks = metrics.descending_ranks(scores, rng())
    result = metrics.evaluate_ranking(ranks, is_positive, (0.001,), 500, 500, rng())
    cell = result["at"]["0.001"]
    assert result["n_pos"] == 50 and cell["k"] == 10 and cell["hits"] == 10
    assert cell["recall"] == pytest.approx(0.2)
    assert cell["lift"] == pytest.approx(200)
    assert cell["precision"] == 1.0
    assert cell["recall_ci95"][0] <= 0.2 <= cell["recall_ci95"][1]


def test_evaluate_ranking_without_labels_does_not_crash():
    ranks = metrics.descending_ranks(np.arange(100.0), rng())
    result = metrics.evaluate_ranking(ranks, np.zeros(100), (0.05,), 100, 100, rng())
    assert result["n_pos"] == 0
    assert np.isnan(result["at"]["0.05"]["recall"])


def test_paired_auroc_difference_matches_the_two_aurocs():
    n = 1000
    ranks_a = np.array([1, 2, 3, 400])
    ranks_b = np.array([500, 600, 700, 800])
    diff, low, high = metrics.paired_auroc_difference_interval(ranks_a, ranks_b, n, 2000, rng())
    expected = metrics.auroc_from_ranks(ranks_a, n) - metrics.auroc_from_ranks(ranks_b, n)
    assert diff == pytest.approx(expected)
    assert low > 0 and low <= diff <= high


def test_ties_at_cutoff_counts_equal_scores_at_the_threshold():
    scores = [9.0, 5.0, 5.0, 5.0, 1.0, 0.5]
    assert metrics.ties_at_cutoff(scores, 1) == 1
    assert metrics.ties_at_cutoff(scores, 2) == 3
    assert metrics.ties_at_cutoff(scores, 4) == 3
    assert metrics.ties_at_cutoff(scores, 5) == 1
    with pytest.raises(ValueError):
        metrics.ties_at_cutoff(scores, 0)
