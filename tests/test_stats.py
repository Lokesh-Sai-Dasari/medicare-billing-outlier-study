import numpy as np
import pytest

from outlier_study.stats import positive_mean, robust_center_scale, robust_z


def test_center_and_scale_use_median_and_mad():
    center, scale = robust_center_scale([1, 2, 3, 4, 5])
    assert center == 3
    assert scale == pytest.approx(1.4826 * 1.0)


def test_one_extreme_value_does_not_stretch_the_scale():
    calm = list(range(1, 12))
    _, scale_calm = robust_center_scale(calm)
    _, scale_wild = robust_center_scale(calm[:-1] + [10_000])
    assert scale_wild == pytest.approx(scale_calm)


def test_falls_back_to_mean_absolute_deviation_when_mad_is_zero():
    values = [0.0] * 8 + [1.0, 3.0]
    center, scale = robust_center_scale(values)
    assert center == 0.0
    assert scale == pytest.approx(1.253314 * 0.4)


def test_no_spread_means_no_scale():
    assert robust_center_scale([7.0] * 20) == (7.0, None)


def test_robust_z_matches_hand_calculation():
    values = np.arange(1.0, 12.0)  # median 6, MAD 3
    z = robust_z(values, clip=10, min_n=10)
    assert z[5] == 0
    assert z[-1] == pytest.approx((11 - 6) / (1.4826 * 3))
    assert z[0] == pytest.approx(-z[-1])


def test_robust_z_is_clipped():
    values = list(np.arange(1.0, 12.0)) + [1e9]
    z = robust_z(values, clip=10, min_n=10)
    assert z.max() == 10.0


def test_missing_values_score_zero_and_do_not_move_the_median():
    values = [np.nan, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, np.nan]
    z = robust_z(values, clip=10, min_n=10)
    assert z[0] == 0 and z[-1] == 0
    assert z[6] == 0  # the value 6 is still the median


def test_small_groups_are_not_scored():
    assert robust_z([1, 2, 300], clip=10, min_n=10).tolist() == [0, 0, 0]


def test_group_without_spread_scores_zero():
    assert not robust_z([4.0] * 30).any()


def test_positive_mean_ignores_billing_below_peers():
    z = np.array([[2.0, -8.0, 0.0, 6.0], [-1.0, -1.0, -1.0, -1.0]])
    assert positive_mean(z).tolist() == [2.0, 0.0]
