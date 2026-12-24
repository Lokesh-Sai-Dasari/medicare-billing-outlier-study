from datetime import date

from outlier_study.labels import (
    has_usable_npi,
    is_billing_related,
    label_status,
    parse_exclusion_date,
)


def test_parse_exclusion_date():
    assert parse_exclusion_date("20210415") == date(2021, 4, 15)
    assert parse_exclusion_date(" 20210415 ") == date(2021, 4, 15)


def test_zero_blank_and_broken_dates_are_missing():
    for text in ("00000000", "", None, "2021", "20211345", "abcdefgh"):
        assert parse_exclusion_date(text) is None


def test_only_exclusions_after_the_billing_year_are_positives():
    assert label_status(date(2020, 1, 1), 2019) == "later"
    assert label_status(date(2026, 6, 30), 2019) == "later"


def test_exclusions_in_or_before_the_billing_year_are_not_positives():
    assert label_status(date(2019, 12, 31), 2019) == "already"
    assert label_status(date(2019, 3, 1), 2019) == "already"
    assert label_status(date(2005, 3, 1), 2019) == "already"


def test_no_exclusion_date_means_no_label():
    assert label_status(None, 2019) == "none"


def test_placeholder_npi_cannot_be_matched():
    assert not has_usable_npi("0000000000")
    assert not has_usable_npi("")
    assert not has_usable_npi(None)
    assert has_usable_npi("9000000017")  # made up; real NPIs start with 1 or 2


def test_billing_related_types():
    assert is_billing_related("1128a1")
    assert is_billing_related(" 1128b7 ")
    assert not is_billing_related("1128b4")  # licence action
    assert not is_billing_related(None)
