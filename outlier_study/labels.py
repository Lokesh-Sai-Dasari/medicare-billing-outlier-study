"""Label rule: the same rule as `sql/03_labels.sql`.

A provider only counts as a positive example if the first exclusion came
AFTER the billing year, so the test is "would the score have flagged this
provider before the exclusion happened".
"""

from __future__ import annotations

from datetime import date, datetime

# This project's own grouping of exclusion authorities that concern billing.
BILLING_RELATED_TYPES = frozenset({"1128a1", "1128a3", "1128b1", "1128b6", "1128b7"})
NO_NPI = "0000000000"


def parse_exclusion_date(text: str | None) -> date | None:
    """Parse the list's YYYYMMDD date; blanks and zero dates give None."""
    if not text:
        return None
    text = text.strip()
    if len(text) != 8 or not text.isdigit() or text == "00000000":
        return None
    try:
        return datetime.strptime(text, "%Y%m%d").date()
    except ValueError:
        return None


def billing_year_end(billing_year: int) -> date:
    return date(billing_year, 12, 31)


def label_status(first_exclusion: date | None, billing_year: int) -> str:
    """'later', 'already' or 'none' for a provider that billed in `billing_year`."""
    if first_exclusion is None:
        return "none"
    if first_exclusion > billing_year_end(billing_year):
        return "later"
    return "already"


def has_usable_npi(npi: str | None) -> bool:
    """True if the exclusion row carries a real NPI that can be matched."""
    return bool(npi) and npi.strip() != NO_NPI and npi.strip().isdigit()


def is_billing_related(excl_type: str | None) -> bool:
    return (excl_type or "").strip() in BILLING_RELATED_TYPES
