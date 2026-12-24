"""Robust z-score: the same rule as `sql/07_robust_z.sql`, in plain Python.

The SQL does the real work on a million rows. This copy exists so the rule can
be unit-tested on small hand-made examples and compared with the SQL result.
"""

from __future__ import annotations

import numpy as np

MAD_TO_SD = 1.4826  # MAD x 1.4826 estimates a standard deviation for normal data
MEAN_AD_TO_SD = 1.253314  # the same for the mean absolute deviation
EPS = 1e-12


def robust_center_scale(values) -> tuple[float, float | None]:
    """Median and a robust spread of `values` (missing values ignored).

    The spread is 1.4826 x MAD. If the MAD is zero (over half the values are
    identical) it falls back to 1.253314 x the mean absolute deviation, and if
    that is zero too there is no usable spread and `None` is returned.
    """
    arr = np.asarray(values, dtype=float)
    arr = arr[~np.isnan(arr)]
    if arr.size == 0:
        return float("nan"), None
    center = float(np.median(arr))
    abs_dev = np.abs(arr - center)
    mad = float(np.median(abs_dev))
    if mad > EPS:
        return center, MAD_TO_SD * mad
    mean_ad = float(abs_dev.mean())
    if mean_ad > EPS:
        return center, MEAN_AD_TO_SD * mean_ad
    return center, None


def robust_z(values, clip: float = 10.0, min_n: int = 10) -> np.ndarray:
    """Robust z-score of each value within its group.

    Returns 0 ("no evidence") for missing values, for groups with fewer than
    `min_n` non-missing values and for groups with no spread. Scores are
    clipped to +/- `clip` so one absurd value cannot dominate a sum.
    """
    arr = np.asarray(values, dtype=float)
    out = np.zeros(arr.shape, dtype=float)
    present = ~np.isnan(arr)
    if present.sum() < min_n:
        return out
    center, scale = robust_center_scale(arr)
    if scale is None:
        return out
    out[present] = np.clip((arr[present] - center) / scale, -clip, clip)
    return out


def positive_mean(z_matrix) -> np.ndarray:
    """Average of the z-scores of each row, counting only the part above zero."""
    z = np.asarray(z_matrix, dtype=float)
    return np.clip(z, 0.0, None).mean(axis=1)
