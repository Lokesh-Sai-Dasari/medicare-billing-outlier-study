from outlier_study.report import clear_differences, count_comparisons, verdict_lines


def cell(hits, n_pos, frac, low, high):
    recall = hits / n_pos
    return {"frac": frac, "k": 100, "hits": hits, "recall": recall,
            "recall_ci95": [low, high], "lift": recall / frac,
            "lift_ci95": [low / frac, high / frac], "precision": 0.0, "permutation_p": 0.5}


def summary(hits, difference_ci):
    methods = {
        name: {"all": {"n_pos": 100, "at": {"0.01": cell(h, 100, 0.01, lo, hi)}}}
        for name, (h, lo, hi) in hits.items()
    }
    pairs = ("peer_z_mean_minus_total_payment", "iforest_minus_total_payment",
             "iforest_minus_peer_z_mean")
    differences = {
        "all": {
            pair: {"0.01": {"recall_difference": sum(difference_ci[pair]) / 2,
                            "ci95": list(difference_ci[pair])},
                   "auroc": {"difference": 0.0, "ci95": [-0.01, 0.01]}}
            for pair in pairs
        }
    }
    return {"settings": {"top_fracs": [0.01]}, "methods": methods, "differences": differences}


def test_verdict_reports_a_tie_and_no_winner():
    s = summary(
        {"total_payment": (5, 0.02, 0.09), "peer_z_mean": (5, 0.02, 0.09),
         "iforest": (3, 0.0, 0.07)},
        {"peer_z_mean_minus_total_payment": (-0.03, 0.03),
         "iforest_minus_total_payment": (-0.05, 0.01),
         "iforest_minus_peer_z_mean": (-0.05, 0.01)},
    )
    text = "\n".join(verdict_lines(s))
    assert "(a tie)" in text
    assert "**Which ranking wins:** none" in text
    assert clear_differences(s) == []
    assert count_comparisons(s) == 6


def test_verdict_names_a_clear_difference_and_its_direction():
    s = summary(
        {"total_payment": (20, 0.13, 0.28), "peer_z_mean": (6, 0.02, 0.11),
         "iforest": (7, 0.03, 0.12)},
        {"peer_z_mean_minus_total_payment": (-0.22, -0.06),
         "iforest_minus_total_payment": (-0.21, -0.05),
         "iforest_minus_peer_z_mean": (-0.02, 0.04)},
    )
    found = clear_differences(s)
    assert len(found) == 2
    assert all("below the total-payment baseline" in line for line in found)
    assert "All three rankings beat a random pick." in "\n".join(verdict_lines(s))


def test_verdict_says_so_when_nothing_is_found():
    s = summary(
        {"total_payment": (0, 0.0, 0.0), "peer_z_mean": (0, 0.0, 0.0), "iforest": (0, 0.0, 0.0)},
        {"peer_z_mean_minus_total_payment": (0.0, 0.0),
         "iforest_minus_total_payment": (0.0, 0.0),
         "iforest_minus_peer_z_mean": (0.0, 0.0)},
    )
    assert "none of the three rankings put a single one" in "\n".join(verdict_lines(s))


def test_no_verdict_from_a_handful_of_labels():
    s = summary(
        {"total_payment": (20, 0.13, 0.28), "peer_z_mean": (6, 0.02, 0.11),
         "iforest": (7, 0.03, 0.12)},
        {"peer_z_mean_minus_total_payment": (-0.22, -0.06),
         "iforest_minus_total_payment": (-0.21, -0.05),
         "iforest_minus_peer_z_mean": (-0.02, 0.04)},
    )
    for block in s["methods"].values():
        block["all"]["n_pos"] = 12
    assert clear_differences(s) == []
    assert count_comparisons(s) == 0
    assert "not answerable here" in "\n".join(verdict_lines(s))
