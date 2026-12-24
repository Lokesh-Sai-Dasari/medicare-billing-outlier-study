"""The SQL files are the real pipeline. These tests run them on a small
made-up dataset and check them against the plain-Python copies of each rule."""

import csv
from datetime import date

import numpy as np
import pytest

from outlier_study import config, db
from outlier_study.labels import label_status, parse_exclusion_date
from outlier_study.peers import assign_peer_groups
from outlier_study.report import fold_small_cells
from outlier_study.stats import robust_z

MIN_PEER = 12
MIN_FEATURE_N = 10
MADE_UP = {}  # the made-up exclusion rows, filled in by the fixture


def make_inputs(folder):
    """Made-up providers: two specialties in two states plus one rare specialty."""
    generator = np.random.default_rng(42)
    providers, services = [], []
    plan = [("Alpha", "TX", 40), ("Alpha", "WY", 5), ("Beta", "TX", 15), ("Rare", "TX", 4)]
    npi = 9_000_000_000  # real NPIs start with 1 or 2, so these cannot be real
    for specialty, state, count in plan:
        for _ in range(count):
            npi += 1
            benes = int(generator.integers(11, 400))
            srvcs = benes * float(generator.uniform(1, 6))
            allowed = srvcs * float(generator.uniform(40, 120))
            providers.append({
                "Rndrng_NPI": str(npi), "Rndrng_Prvdr_Ent_Cd": "I",
                "Rndrng_Prvdr_State_Abrvtn": state, "Rndrng_Prvdr_Cntry": "US",
                "Rndrng_Prvdr_Type": specialty, "Tot_Benes": benes,
                "Tot_Srvcs": round(srvcs, 1),
                "Tot_Sbmtd_Chrg": round(allowed * float(generator.uniform(1.5, 4)), 2),
                "Tot_Mdcr_Alowd_Amt": round(allowed, 2),
                "Tot_Mdcr_Pymt_Amt": round(allowed * 0.78, 2),
                "Tot_Mdcr_Stdzd_Amt": round(allowed * 0.75, 2),
                "Drug_Mdcr_Pymt_Amt": "" if generator.random() < 0.2 else 0,
            })
            for code, share in (("99213", 0.6), ("99215", 0.1), ("G0000", 0.3)):
                services.append({
                    "Rndrng_NPI": str(npi), "HCPCS_Cd": code, "Place_Of_Srvc": "O",
                    "Tot_Srvcs": srvcs * share, "Avg_Mdcr_Pymt_Amt": 55.0,
                })
    # one foreign row that must be filtered out
    providers.append({**providers[0], "Rndrng_NPI": "9999999999", "Rndrng_Prvdr_Cntry": "CA"})
    first = providers[0]["Rndrng_NPI"]
    exclusions = [
        {"NPI": first, "EXCLTYPE": "1128a1", "EXCLDATE": "20210601"},
        {"NPI": first, "EXCLTYPE": "1128b4", "EXCLDATE": "20230101"},
        {"NPI": providers[1]["Rndrng_NPI"], "EXCLTYPE": "1128b4", "EXCLDATE": "20200101"},
        {"NPI": providers[2]["Rndrng_NPI"], "EXCLTYPE": "1128a1", "EXCLDATE": "20191231"},
        {"NPI": providers[3]["Rndrng_NPI"], "EXCLTYPE": "1128a1", "EXCLDATE": "20150101"},
        {"NPI": "0000000000", "EXCLTYPE": "1128a1", "EXCLDATE": "20220101"},
    ]
    paths = {}
    for name, rows in (("providers", providers), ("services", services),
                       ("exclusions", exclusions)):
        paths[name] = folder / f"{name}.csv"
        with open(paths[name], "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return paths, exclusions


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    paths, exclusions = make_inputs(tmp_path_factory.mktemp("inputs"))
    connection = db.connect()
    db.set_variables(
        connection,
        providers_csv=paths["providers"], services_csv=paths["services"],
        exclusions_csv=paths["exclusions"], billing_year_end=date(2019, 12, 31),
        min_peer_size=MIN_PEER, min_feature_n=MIN_FEATURE_N,
        min_office_visits=30, z_clip=10.0,
    )
    for name in db.SQL_FILES:
        db.run_sql_file(connection, name)
    MADE_UP["exclusions"] = exclusions
    yield connection
    connection.close()


def rows(con, query):
    return con.execute(query).fetchall()


def test_foreign_rows_are_dropped(con):
    assert rows(con, "SELECT count(*) FROM providers")[0][0] == 64


def test_sql_peer_groups_match_python_rule(con):
    data = rows(con, "SELECT f.specialty, f.state, g.peer_group FROM features f "
                     "JOIN peer_groups g USING (npi) ORDER BY f.npi")
    expected = assign_peer_groups([r[0] for r in data], [r[1] for r in data], MIN_PEER)
    assert [r[2] for r in data] == expected
    assert set(expected) == {"Alpha | TX", "Alpha | all states", "Beta | TX", None}


def test_sql_robust_z_matches_python_rule(con):
    for feature in config.FEATURES:
        data = rows(con, f"""
            SELECT g.peer_group, f.{feature}, z.z_{feature}
            FROM features f JOIN peer_groups g USING (npi) JOIN z_wide z USING (npi)
            ORDER BY f.npi""")
        for group in {r[0] for r in data}:
            values = [np.nan if r[1] is None else r[1] for r in data if r[0] == group]
            sql_z = [r[2] for r in data if r[0] == group]
            expected = robust_z(values, clip=10.0, min_n=MIN_FEATURE_N)
            assert sql_z == pytest.approx(expected.tolist(), abs=1e-9), (feature, group)


def test_sql_labels_match_python_rule(con):
    first_dates = {}
    for row in MADE_UP["exclusions"]:
        if row["NPI"] == "0000000000":
            continue
        parsed = parse_exclusion_date(row["EXCLDATE"])
        first_dates[row["NPI"]] = min(parsed, first_dates.get(row["NPI"], parsed))
    data = rows(con, "SELECT npi, label_status, billing_related FROM labels")
    for npi, status, _ in data:
        assert status == label_status(first_dates.get(npi), 2019)
    counts = {s: sum(1 for r in data if r[1] == s) for s in ("later", "already", "none")}
    assert counts == {"later": 2, "already": 2, "none": 60}
    assert sum(1 for r in data if r[2]) == 1  # only the 1128a1 exclusion after 2019


def test_scores_drop_unranked_and_already_excluded_providers(con):
    total, positives = rows(con, "SELECT count(*), sum(later_excluded) FROM scores")[0]
    assert total == 64 - 4 - 2  # minus the rare specialty, minus already excluded
    assert positives == 2
    assert rows(con, "SELECT count(*) FROM scores WHERE peer_z_mean < 0")[0][0] == 0


def test_visit_mix_shares(con):
    # every made-up provider bills 60% code 99213, 10% code 99215, 30% another code
    low, high = rows(con, "SELECT min(top_level_visits / office_visits), "
                          "max(top_level_visits / office_visits) FROM visit_mix")[0]
    assert low == pytest.approx(0.1 / 0.7) and high == pytest.approx(0.1 / 0.7)
    low, high = rows(con, "SELECT min(top_code_pay_share), max(top_code_pay_share) "
                          "FROM visit_mix")[0]
    assert low == pytest.approx(0.6) and high == pytest.approx(0.6)


def test_small_counts_are_folded_before_publishing():
    folded = fold_small_cells({"a": 40, "b": 3, "c": 10, "d": 11})
    assert folded == {"a": 40, "d": 11, "other": 13}
