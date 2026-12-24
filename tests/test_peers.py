import pytest

from outlier_study.peers import assign_peer_group, assign_peer_groups


def test_large_state_cell_is_its_own_peer_group():
    assert assign_peer_group("Cardiology", "WI", 40, 900, 30) == "Cardiology | WI"


def test_small_state_cell_falls_back_to_the_national_specialty():
    assert assign_peer_group("Cardiology", "WY", 12, 900, 30) == "Cardiology | all states"


def test_rare_specialty_gets_no_peer_group():
    assert assign_peer_group("Rare", "WY", 3, 20, 30) is None


def test_threshold_is_inclusive():
    assert assign_peer_group("A", "TX", 30, 30, 30) == "A | TX"
    assert assign_peer_group("A", "TX", 29, 30, 30) == "A | all states"
    assert assign_peer_group("A", "TX", 29, 29, 30) is None


def test_assign_peer_groups_counts_cells_itself():
    specialties = ["A"] * 5 + ["B"] * 2
    states = ["TX", "TX", "TX", "WY", "WY", "TX", "TX"]
    groups = assign_peer_groups(specialties, states, min_size=3)
    assert groups == ["A | TX"] * 3 + ["A | all states"] * 2 + [None, None]


def test_assign_peer_groups_rejects_unequal_lengths():
    with pytest.raises(ValueError):
        assign_peer_groups(["A"], ["TX", "WY"], 3)
