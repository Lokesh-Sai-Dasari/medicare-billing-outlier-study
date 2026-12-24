"""The whole study, start to finish: download, SQL features, rankings, scoring."""

from __future__ import annotations

import platform
import time
from datetime import date
from pathlib import Path

import numpy as np

from . import config, db, download, metrics, model, report
from .labels import billing_year_end


def peak_memory_mb() -> float | None:
    """Peak memory of this process in MB (DuckDB runs in-process, so it counts)."""
    try:
        if platform.system() == "Windows":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
                    (name, ctypes.c_size_t)
                    for name in (
                        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                        "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                    )
                ]

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            psapi = ctypes.WinDLL("psapi", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD
            ]
            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            if not psapi.GetProcessMemoryInfo(
                kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
            ):
                return None
            return round(counters.PeakWorkingSetSize / 2**20, 1)
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(peak / (2**20 if platform.system() == "Darwin" else 2**10), 1)
    except Exception:  # memory reporting is a nicety, never a reason to fail a run
        return None


def package_versions() -> dict:
    import duckdb
    import matplotlib
    import pandas
    import sklearn

    return {
        "duckdb": duckdb.__version__, "numpy": np.__version__,
        "pandas": pandas.__version__, "scikit-learn": sklearn.__version__,
        "matplotlib": matplotlib.__version__,
    }


def acquire_data(settings: config.Settings, log=print) -> dict:
    """Fetch the three source files (cached in `data/`). Returns paths + metadata."""
    data_dir = Path(settings.data_dir)
    year = settings.billing_year
    exclusions = data_dir / "oig_exclusions.csv"
    if settings.state is None:
        providers = data_dir / f"cms_by_provider_{year}.csv"
        services = data_dir / f"cms_by_provider_and_service_{year}.csv"
        meta = {
            "providers": download.download_file(config.PROVIDERS_CSV_URL, providers, log),
            "services": download.download_file(config.SERVICES_CSV_URL, services, log),
        }
    else:
        state_dir = data_dir / f"smoke_{settings.state}"
        providers = state_dir / f"cms_by_provider_{year}_{settings.state}.csv"
        services = state_dir / f"cms_by_provider_and_service_{year}_{settings.state}.csv"
        meta = {
            "providers": download.fetch_state_via_api(
                config.PROVIDERS_API, settings.state, config.PROVIDER_COLUMNS,
                providers, unique_key=("Rndrng_NPI",), log=log,
            ),
            "services": download.fetch_state_via_api(
                config.SERVICES_API, settings.state, config.SERVICE_COLUMNS,
                services, unique_key=("Rndrng_NPI", "HCPCS_Cd", "Place_Of_Srvc"), log=log,
            ),
        }
    meta["exclusions"] = download.download_file(config.EXCLUSIONS_CSV_URL, exclusions, log)
    return {
        "paths": {"providers": providers, "services": services, "exclusions": exclusions},
        "meta": meta,
    }


def build_tables(con, settings: config.Settings, paths: dict, log=print) -> dict:
    """Run the SQL files in order. Returns seconds spent per file."""
    db.set_variables(
        con,
        providers_csv=paths["providers"],
        services_csv=paths["services"],
        exclusions_csv=paths["exclusions"],
        billing_year_end=billing_year_end(settings.billing_year),
        min_peer_size=settings.min_peer_size,
        min_feature_n=settings.min_feature_n,
        min_office_visits=settings.min_office_visits,
        z_clip=settings.z_clip,
    )
    seconds = {}
    for name in db.SQL_FILES:
        started = time.time()
        db.run_sql_file(con, name)
        seconds[name] = round(time.time() - started, 2)
        log(f"  {name}: {seconds[name]} s")
    return seconds


def collect_counts(con) -> dict:
    """Aggregate row counts for the report. No provider-level values leave here."""
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    one = lambda sql: q(sql)[0][0]  # noqa: E731
    counts: dict = {}
    counts["provider_file_rows"] = one(
        "SELECT count(*) FROM read_csv(getvariable('providers_csv'), header=true, all_varchar=true)"
    )
    counts["service_file_rows"] = one(
        "SELECT count(*) FROM read_csv(getvariable('services_csv'), header=true, all_varchar=true)"
    )
    counts["providers_kept"] = one("SELECT count(*) FROM providers")
    counts["providers_individual"] = one("SELECT count(*) FROM providers WHERE entity_code = 'I'")
    counts["providers_organisation"] = one("SELECT count(*) FROM providers WHERE entity_code = 'O'")
    counts["specialties"] = one("SELECT count(DISTINCT specialty) FROM providers")
    counts["states"] = one("SELECT count(DISTINCT state) FROM providers")
    counts["total_payment_usd"] = one("SELECT sum(total_payment) FROM providers")

    counts["exclusion_rows"] = one("SELECT count(*) FROM exclusions_raw")
    counts["exclusion_rows_with_npi"] = one(
        "SELECT count(*) FROM exclusions_raw WHERE npi IS NOT NULL AND npi <> '0000000000'"
    )
    counts["exclusion_distinct_npi"] = one("SELECT count(*) FROM exclusions")
    counts["exclusion_distinct_npi_after_year"] = one(
        "SELECT count(*) FROM exclusions WHERE first_excl_date > getvariable('billing_year_end')"
    )
    counts["exclusion_date_min"], counts["exclusion_date_max"] = [
        str(v) for v in q("SELECT min(excl_date), max(excl_date) FROM exclusions_raw")[0]
    ]

    label_rows = dict(q("SELECT label_status, count(*) FROM labels GROUP BY 1"))
    counts["billed_later_excluded"] = int(label_rows.get("later", 0))
    counts["billed_already_excluded"] = int(label_rows.get("already", 0))
    counts["billed_later_excluded_billing_related"] = one(
        "SELECT count(*) FROM labels WHERE label_status = 'later' AND billing_related"
    )

    levels = q(
        """SELECT peer_level, count(*) AS providers, count(DISTINCT peer_group) AS n_groups
           FROM peer_groups GROUP BY 1"""
    )
    counts["peer_levels"] = {
        level: {"providers": int(n), "groups": int(g)} for level, n, g in levels
    }
    counts["peer_groups"] = one(
        "SELECT count(DISTINCT peer_group) FROM peer_groups WHERE peer_group IS NOT NULL"
    )
    counts["peer_size_median"] = one(
        """SELECT median(peer_size) FROM (SELECT DISTINCT peer_group, peer_size
           FROM peer_groups WHERE peer_group IS NOT NULL)"""
    )
    counts["providers_without_peer_group"] = one(
        "SELECT count(*) FROM peer_groups WHERE peer_group IS NULL"
    )
    counts["later_excluded_without_peer_group"] = one(
        """SELECT count(*) FROM peer_groups g JOIN labels l USING (npi)
           WHERE g.peer_group IS NULL AND l.label_status = 'later'"""
    )

    counts["scored_providers"] = one("SELECT count(*) FROM scores")
    counts["scored_later_excluded"] = one("SELECT sum(later_excluded) FROM scores") or 0
    counts["scored_later_excluded_billing_related"] = (
        one("SELECT sum(later_excluded_billing) FROM scores") or 0
    )
    counts["later_excluded_by_year"] = {
        str(int(y)): int(n)
        for y, n in q(
            """SELECT year(l.first_excl_date), count(*) FROM scores s JOIN labels l USING (npi)
               WHERE s.later_excluded = 1 GROUP BY 1 ORDER BY 1"""
        )
    }
    counts["later_excluded_by_type"] = {
        str(t): int(n)
        for t, n in q(
            """SELECT r.excl_type, count(DISTINCT r.npi)
               FROM scores s JOIN exclusions_raw r USING (npi)
               WHERE s.later_excluded = 1 AND r.excl_date > getvariable('billing_year_end')
               GROUP BY 1 ORDER BY 2 DESC, 1"""
        )
    }
    counts["feature_coverage"] = {
        f: float(share)
        for f, share in q(
            """SELECT z.feature, count(*) / (SELECT count(*) FROM scores)
               FROM z_long z JOIN scores s USING (npi) GROUP BY 1 ORDER BY 1"""
        )
    }
    counts["features_not_scored_groups"] = one(
        "SELECT count(*) FROM peer_stats WHERE scale IS NULL"
    )
    counts["peer_feature_cells"] = one("SELECT count(*) FROM peer_stats")
    # Specialties with enough labelled providers to report a rate (11 or more,
    # the same small-cell rule CMS uses for its own public files).
    counts["specialty_label_rates"] = [
        {"specialty": sp, "providers": int(n), "later_excluded": int(pos),
         "rate_per_10k": float(pos) / float(n) * 1e4}
        for sp, n, pos in q(
            """SELECT specialty, count(*), sum(later_excluded) FROM scores
               GROUP BY 1 HAVING sum(later_excluded) >= 11 ORDER BY 3 DESC, 1"""
        )
    ]
    return counts


def evaluate(frame, iforest_per_seed, settings: config.Settings) -> dict:
    """Rank the providers by each method and score every ranking."""
    rng = np.random.default_rng(settings.seed)
    label_sets = {
        "all": frame["later_excluded"].to_numpy(),
        "billing_related": frame["later_excluded_billing"].to_numpy(),
    }
    all_methods = {**config.METHODS, **config.SENSITIVITY_METHODS}
    ranks = {m: metrics.descending_ranks(frame[m].to_numpy(), rng) for m in all_methods}

    results: dict = {"methods": {}, "differences": {}, "curves": {}}
    for method in all_methods:
        results["methods"][method] = {
            name: metrics.evaluate_ranking(
                ranks[method], labels, settings.top_fracs,
                settings.n_boot, settings.n_perm, rng,
            )
            for name, labels in label_sets.items()
        }
        results["curves"][method] = metrics.recall_curve(
            ranks[method], label_sets["all"], settings.curve_fracs
        )
        results["methods"][method]["ties_at_cutoff"] = {
            f"{frac:g}": metrics.ties_at_cutoff(
                frame[method].to_numpy(), metrics.top_k_count(len(frame), frac)
            )
            for frac in settings.top_fracs
        }

    n = len(frame)
    pairs = [
        ("peer_z_mean", "total_payment"),
        ("iforest", "total_payment"),
        ("iforest", "peer_z_mean"),
    ]
    for name, labels in label_sets.items():
        positive = labels.astype(bool)
        results["differences"][name] = {}
        for a, b in pairs:
            entry = {}
            for frac in settings.top_fracs:
                k = metrics.top_k_count(n, frac)
                diff, lo, hi = metrics.paired_difference_interval(
                    ranks[a][positive], ranks[b][positive], k, settings.n_boot, rng
                )
                entry[f"{frac:g}"] = {"recall_difference": diff, "ci95": [lo, hi]}
            diff, lo, hi = metrics.paired_auroc_difference_interval(
                ranks[a][positive], ranks[b][positive], n, settings.n_boot, rng
            )
            entry["auroc"] = {"difference": diff, "ci95": [lo, hi]}
            results["differences"][name][f"{a}_minus_{b}"] = entry

    # How much does the Isolation Forest result move from seed to seed?
    positive = label_sets["all"].astype(bool)
    seed_runs = []
    for seed, score in zip(settings.iforest_seeds, iforest_per_seed):
        seed_ranks = metrics.descending_ranks(score, rng)
        seed_runs.append({
            "seed": seed,
            "recall": {
                f"{frac:g}": metrics.recall_at_k(
                    seed_ranks[positive], metrics.top_k_count(n, frac)
                )
                for frac in settings.top_fracs
            },
        })
    results["iforest_seed_runs"] = seed_runs

    # Overlap: how many labelled providers does each pair of methods both flag?
    overlap = {}
    for frac in settings.top_fracs:
        k = metrics.top_k_count(n, frac)
        flagged = {m: ranks[m] <= k for m in config.METHODS}
        any_flag = np.zeros(n, dtype=bool)
        for mask in flagged.values():
            any_flag |= mask
        overlap[f"{frac:g}"] = {
            "flagged_by_any_method": int(any_flag.sum()),
            "later_excluded_flagged_by_any_method": int((any_flag & positive).sum()),
            "later_excluded_flagged_by_all_methods": int(
                (np.logical_and.reduce(list(flagged.values())) & positive).sum()
            ),
        }
    results["overlap"] = overlap
    return {"results": results, "ranks": ranks}


def run(settings: config.Settings, log=print) -> dict:
    """Run the study and write everything under `settings.out_dir`."""
    started = time.time()
    timings: dict = {}
    out_dir = Path(settings.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)

    log(f"[1/5] data ({settings.mode})")
    t = time.time()
    sources = acquire_data(settings, log)
    timings["download_s"] = round(time.time() - t, 1)

    log("[2/5] SQL features in DuckDB")
    t = time.time()
    db_path = Path(settings.data_dir) / f"study_{settings.mode}.duckdb"
    for stale in (db_path, db_path.with_name(db_path.name + ".wal")):
        if stale.exists():
            stale.unlink()
    con = db.connect(db_path, settings.duckdb_memory_limit)
    try:
        sql_seconds = build_tables(con, settings, sources["paths"], log)
        counts = collect_counts(con)
        z_columns = ", ".join(f"z_{f}" for f in config.FEATURES)
        frame = con.execute(
            f"""SELECT npi, entity_code, state, specialty, peer_group, peer_size,
                       total_payment, raw_n_benes, raw_pay_per_bene, raw_srvcs_per_bene,
                       {z_columns}, peer_z_mean, peer_z_max,
                       later_excluded, later_excluded_billing
                FROM scores ORDER BY npi"""
        ).df()
    finally:
        con.close()
    timings["sql_s"] = round(time.time() - t, 1)
    timings["sql_files_s"] = sql_seconds
    if len(frame) == 0:
        raise RuntimeError("No provider ended up with a peer group; nothing to rank.")

    log(f"[3/5] Isolation Forest on {len(frame):,} providers")
    t = time.time()
    z_matrix = frame[[f"z_{f}" for f in config.FEATURES]].to_numpy()
    frame["iforest"], per_seed = model.isolation_forest_ensemble(
        z_matrix, settings.iforest_seeds, settings.iforest_trees
    )
    timings["iforest_s"] = round(time.time() - t, 1)

    log("[4/5] scoring the rankings")
    t = time.time()
    evaluation = evaluate(frame, per_seed, settings)
    timings["evaluation_s"] = round(time.time() - t, 1)

    log("[5/5] writing outputs")
    t = time.time()
    summary = {
        "mode": settings.mode,
        "state": settings.state,
        "run_date": date.today().isoformat(),
        "billing_year": settings.billing_year,
        "settings": {
            "min_peer_size": settings.min_peer_size,
            "min_feature_n": settings.min_feature_n,
            "min_office_visits": settings.min_office_visits,
            "z_clip": settings.z_clip,
            "top_fracs": list(settings.top_fracs),
            "n_boot": settings.n_boot,
            "n_perm": settings.n_perm,
            "seed": settings.seed,
            "iforest_seeds": list(settings.iforest_seeds),
            "iforest_trees": settings.iforest_trees,
            "outlier_report_rows": settings.outlier_report_rows,
            "features": list(config.FEATURES),
        },
        "sources": sources["meta"],
        "counts": counts,
        **evaluation["results"],
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "packages": package_versions(),
        },
    }
    chart_curves = report.fine_recall_curves(evaluation["ranks"], frame["later_excluded"])
    report.write_chart(summary, chart_curves, out_dir / "recall_chart.png")
    summary["counts"]["outlier_report_main_drivers"] = report.write_outlier_report(
        frame, evaluation["ranks"], settings, out_dir / "outlier_report.csv"
    )
    timings["outputs_s"] = round(time.time() - t, 1)
    timings["total_s"] = round(time.time() - started, 1)
    timings["peak_memory_mb"] = peak_memory_mb()
    summary["timings"] = timings
    report.write_metrics_json(summary, out_dir / "metrics.json")
    report.write_report_md(summary, out_dir / "report.md")
    log(f"done in {timings['total_s']} s -> {out_dir.as_posix()}/")
    return summary
