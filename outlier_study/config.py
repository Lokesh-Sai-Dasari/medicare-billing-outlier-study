"""Every setting of the study in one place.

The choices below were fixed before any result was looked at, so that the
comparison between the ranking methods is not tuned to the labels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

BILLING_YEAR = 2019

# CMS "Medicare Physician & Other Practitioners" public use files, 2019 data
# year, as listed in the catalog at https://data.cms.gov/data.json.
PROVIDERS_CSV_URL = (
    "https://data.cms.gov/sites/default/files/2025-11/"
    "ac110c46-3429-4f3c-9348-56f0a5312cb8/MUP_PHY_R25_P07_V20_D19_Prov.csv"
)
SERVICES_CSV_URL = (
    "https://data.cms.gov/sites/default/files/2025-11/"
    "7befba27-752e-47a8-a76c-6c6d4f74f2e3/MUP_PHY_R25_P04_V20_D19_Prov_Svc.csv"
)
# The same two datasets through the paged data API (used by the smoke run).
PROVIDERS_API = (
    "https://data.cms.gov/data-api/v1/dataset/"
    "6a53afe5-1cbc-4b33-9dc8-926ee532dc66/data"
)
SERVICES_API = (
    "https://data.cms.gov/data-api/v1/dataset/"
    "867b8ac7-ccb7-4cc9-873d-b24340d89e32/data"
)
# HHS OIG List of Excluded Individuals/Entities (current full list).
EXCLUSIONS_CSV_URL = "https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv"

# Columns the SQL reads. Names, street addresses and credentials are never
# requested from the API and never selected from the bulk files.
PROVIDER_COLUMNS = (
    "Rndrng_NPI",
    "Rndrng_Prvdr_Ent_Cd",
    "Rndrng_Prvdr_State_Abrvtn",
    "Rndrng_Prvdr_Cntry",
    "Rndrng_Prvdr_Type",
    "Tot_Benes",
    "Tot_Srvcs",
    "Tot_Sbmtd_Chrg",
    "Tot_Mdcr_Alowd_Amt",
    "Tot_Mdcr_Pymt_Amt",
    "Tot_Mdcr_Stdzd_Amt",
    "Drug_Mdcr_Pymt_Amt",
)
SERVICE_COLUMNS = (
    "Rndrng_NPI",
    "HCPCS_Cd",
    "Place_Of_Srvc",
    "Tot_Srvcs",
    "Avg_Mdcr_Pymt_Amt",
)

# The eight peer-normalised features, in the order used everywhere.
FEATURES = (
    "pay_per_bene",
    "srvcs_per_bene",
    "pay_per_service",
    "charge_ratio",
    "n_benes",
    "drug_pay_share",
    "top_visit_share",
    "top_code_pay_share",
)

FEATURE_LABELS = {
    "pay_per_bene": "payment per patient",
    "srvcs_per_bene": "services per patient",
    "pay_per_service": "payment per service",
    "charge_ratio": "billed charge vs. allowed amount",
    "n_benes": "number of patients",
    "drug_pay_share": "share of payment from drugs",
    "top_visit_share": "share of office visits billed at the top level",
    "top_code_pay_share": "share of payment from one billing code",
}

# Ranking methods: key -> label used in tables and the chart.
METHODS = {
    "total_payment": "Baseline: total Medicare payment",
    "peer_z_mean": "Peer-group robust z-score",
    "iforest": "Isolation Forest on peer z-scores",
}
# Reported as a sensitivity check only; not one of the three compared methods.
SENSITIVITY_METHODS = {
    "peer_z_max": "Peer z-score, largest single feature",
}


@dataclass(frozen=True)
class Settings:
    """Run settings. `smoke()` returns the fast one-state variant."""

    mode: str = "full"
    state: str | None = None  # None = every state (bulk CSV files)
    data_dir: Path = Path("data")
    out_dir: Path = Path("out")
    billing_year: int = BILLING_YEAR
    min_peer_size: int = 30  # smallest group a provider is compared within
    min_feature_n: int = 10  # peers that must have a feature to score it
    min_office_visits: int = 30  # office visits needed for the top-level share
    z_clip: float = 10.0
    top_fracs: tuple[float, ...] = (0.01, 0.05)
    n_boot: int = 10_000
    n_perm: int = 10_000
    seed: int = 20261224
    iforest_seeds: tuple[int, ...] = (0, 1, 2, 3, 4)
    iforest_trees: int = 200
    outlier_report_rows: int = 1000
    duckdb_memory_limit: str = "4GB"
    curve_fracs: tuple[float, ...] = field(
        default=(0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.10, 0.20, 0.50, 1.0)
    )

    @staticmethod
    def smoke(state: str = "NV") -> "Settings":
        return Settings(
            mode="smoke",
            state=state,
            out_dir=Path("out") / "smoke",
            n_boot=2_000,
            n_perm=2_000,
            iforest_seeds=(0, 1),
            iforest_trees=100,
            outlier_report_rows=100,
        )
