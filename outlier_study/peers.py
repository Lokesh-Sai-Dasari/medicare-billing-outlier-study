"""Peer grouping rule: the same rule as `sql/06_peer_groups.sql`."""

from __future__ import annotations

from collections import Counter


def assign_peer_group(
    specialty: str,
    state: str,
    n_specialty_state: int,
    n_specialty: int,
    min_size: int,
) -> str | None:
    """Pick the group a provider is compared with.

    Same specialty in the same state if that cell has at least `min_size`
    providers; otherwise the specialty across all states if that is large
    enough; otherwise `None` (too few comparable providers to judge fairly).
    """
    if n_specialty_state >= min_size:
        return f"{specialty} | {state}"
    if n_specialty >= min_size:
        return f"{specialty} | all states"
    return None


def assign_peer_groups(
    specialties: list[str], states: list[str], min_size: int
) -> list[str | None]:
    """Apply `assign_peer_group` to parallel lists of specialty and state."""
    if len(specialties) != len(states):
        raise ValueError("specialties and states must have the same length")
    by_cell = Counter(zip(specialties, states))
    by_specialty = Counter(specialties)
    return [
        assign_peer_group(sp, st, by_cell[(sp, st)], by_specialty[sp], min_size)
        for sp, st in zip(specialties, states)
    ]
