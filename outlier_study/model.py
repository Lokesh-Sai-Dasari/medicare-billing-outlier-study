"""Isolation Forest on the peer-normalised features (scikit-learn).

An Isolation Forest splits the data at random again and again; a point that
ends up alone after only a few splits is unusual. It sees no labels, so there
is no train/test leak: it is fitted on every provider and scores every one.
"""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest


def isolation_forest_score(
    z_matrix, seed: int, n_trees: int = 200, n_jobs: int = -1
) -> np.ndarray:
    """Higher = more unusual. One forest, one seed."""
    forest = IsolationForest(
        n_estimators=n_trees,
        max_samples=256,
        contamination="auto",
        random_state=seed,
        n_jobs=n_jobs,
    )
    forest.fit(z_matrix)
    return -forest.score_samples(z_matrix)


def isolation_forest_ensemble(
    z_matrix, seeds, n_trees: int = 200, n_jobs: int = -1
) -> tuple[np.ndarray, list[np.ndarray]]:
    """Average score over several seeds, plus each seed's own score so the
    report can show how much the result moves from seed to seed."""
    z_matrix = np.asarray(z_matrix, dtype=np.float32)
    per_seed = [
        isolation_forest_score(z_matrix, seed, n_trees, n_jobs) for seed in seeds
    ]
    return np.mean(per_seed, axis=0), per_seed
