"""Write the run's outputs: metrics.json, report.md, a chart, the outlier CSV.

`metrics.json`, `report.md` and the chart hold aggregate numbers only.
`outlier_report.csv` is the one file with provider identifiers (NPIs); it is
written to the git-ignored output folder and nowhere else.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import config, metrics

SMALL_CELL = 11  # counts below this are folded into "other", as CMS does
MIN_LABELS_TO_COMPARE = 30  # fewer labelled providers than this: no verdict

# Chart colours: three categorical slots in a fixed order plus a neutral grey
# for the random-pick reference. Marker shapes repeat the identity so the lines
# can be told apart without colour.
SERIES_STYLE = {
    "total_payment": {"color": "#257de0", "marker": "o"},
    "peer_z_mean": {"color": "#f47230", "marker": "s"},
    "iforest": {"color": "#00b894", "marker": "^"},
}
SHORT_LABELS = {
    "total_payment": "Total payment (baseline)",
    "peer_z_mean": "Peer-group z-score",
    "iforest": "Isolation Forest",
}
TEXT_PRIMARY = "#191919"
TEXT_SECONDARY = "#666666"
GRID = "#e6e6e6"
REFERENCE = "#9c9c9c"


def fold_small_cells(counts: dict, minimum: int = SMALL_CELL, other: str = "other") -> dict:
    """Merge every count below `minimum` into one `other` entry."""
    kept = {k: v for k, v in counts.items() if v >= minimum}
    small = sum(v for v in counts.values() if v < minimum)
    if small:
        kept[other] = kept.get(other, 0) + small
    return kept


def _clean(value):
    """Make numpy scalars and NaN safe for JSON."""
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return None if math.isnan(value) or math.isinf(value) else value
    return value


def write_metrics_json(summary: dict, path: Path) -> None:
    summary = dict(summary)
    counts = dict(summary["counts"])
    counts["later_excluded_by_year"] = fold_small_cells(
        counts["later_excluded_by_year"], other="other years"
    )
    counts["later_excluded_by_type"] = fold_small_cells(
        counts["later_excluded_by_type"], other="other types"
    )
    counts["outlier_report_main_drivers"] = fold_small_cells(
        counts.get("outlier_report_main_drivers", {}), other="other features"
    )
    summary["counts"] = counts
    Path(path).write_text(json.dumps(_clean(summary), indent=2), encoding="utf-8")


def fine_recall_curves(ranks: dict, is_positive, points: int = 60) -> dict:
    """Recall at many review budgets between 0.1% and 20% (for the chart)."""
    fracs = np.logspace(math.log10(0.001), math.log10(0.20), points)
    return {
        "fracs": fracs.tolist(),
        "recall": {
            m: [row["recall"] for row in metrics.recall_curve(ranks[m], is_positive, fracs)]
            for m in config.METHODS
        },
    }


def _spread_labels(positions: list[float], gap: float) -> list[float]:
    """Push label heights apart so that end-of-line labels do not overlap."""
    order = np.argsort(positions)
    spread = list(positions)
    for prev, cur in zip(order[:-1], order[1:]):
        if spread[cur] - spread[prev] < gap:
            spread[cur] = spread[prev] + gap
    return spread


def write_chart(summary: dict, curves: dict, path: Path) -> None:
    """Two panels: recall against review budget, and lift at the two budgets."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FuncFormatter

    plt.rcParams.update({
        "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT_SECONDARY,
        "xtick.color": TEXT_SECONDARY, "ytick.color": TEXT_SECONDARY,
        "text.color": TEXT_PRIMARY, "axes.titlecolor": TEXT_PRIMARY,
    })
    fig, (left, right) = plt.subplots(
        1, 2, figsize=(12.5, 5.4), dpi=150, gridspec_kw={"width_ratios": [1.45, 1]}
    )
    fig.patch.set_facecolor("white")
    percent = FuncFormatter(lambda v, _: f"{v * 100:g}%")
    n_pos = summary["counts"]["scored_later_excluded"]
    n = summary["counts"]["scored_providers"]

    # Left panel: recall curve.
    fracs = np.array(curves["fracs"])
    left.plot(fracs, fracs, color=REFERENCE, linewidth=1.5, linestyle=(0, (4, 3)),
              label="Random pick")
    ends = []
    for method, style in SERIES_STYLE.items():
        recall = np.array(curves["recall"][method])
        left.plot(fracs, recall, color=style["color"], linewidth=2,
                  marker=style["marker"], markevery=[len(fracs) - 1], markersize=7,
                  markeredgecolor="white", markeredgewidth=1.2,
                  label=SHORT_LABELS[method])
        ends.append(float(recall[-1]))
    top = max(max(ends), 0.2) * 1.12
    for method, height in zip(SERIES_STYLE, _spread_labels(ends, gap=top * 0.055)):
        left.annotate(SHORT_LABELS[method], xy=(fracs[-1], height), xytext=(9, 0),
                      textcoords="offset points", va="center", fontsize=9,
                      color=TEXT_PRIMARY)
    left.annotate("Random pick", xy=(fracs[-1], fracs[-1]), xytext=(9, -11),
                  textcoords="offset points", va="center", fontsize=9,
                  color=TEXT_SECONDARY)
    left.set_xscale("log")
    left.set_xlim(0.001, 0.2)
    left.set_ylim(0, top)
    left.set_xticks([0.001, 0.002, 0.005, 0.01, 0.02, 0.05, 0.1, 0.2])
    left.xaxis.set_major_formatter(percent)
    left.yaxis.set_major_formatter(percent)
    left.minorticks_off()
    left.set_xlabel("Share of all providers flagged for review (highest score first)")
    left.set_ylabel("Share of later-excluded providers found")
    left.set_title("How many later-excluded providers each ranking finds",
                   loc="left", fontsize=11, fontweight="bold")
    left.legend(loc="upper left", frameon=False, fontsize=9)

    # Right panel: lift with its 95% interval at the two review budgets.
    budgets = [f"{f:g}" for f in summary["settings"]["top_fracs"]]
    offsets = np.linspace(-0.24, 0.24, len(SERIES_STYLE))
    highest = 1.0
    for offset, (method, style) in zip(offsets, SERIES_STYLE.items()):
        for position, budget in enumerate(budgets):
            cell = summary["methods"][method]["all"]["at"][budget]
            low, high = cell["lift_ci95"]
            x = position + offset
            right.plot([x, x], [low, high], color=style["color"], linewidth=2,
                       solid_capstyle="round")
            right.plot([x], [cell["lift"]], marker=style["marker"], markersize=8,
                       color=style["color"], markeredgecolor="white",
                       markeredgewidth=1.2, linestyle="none",
                       label=SHORT_LABELS[method] if position == 0 else None)
            right.annotate(f"{cell['lift']:.1f}x", xy=(x, high), xytext=(0, 5),
                           textcoords="offset points", ha="center", fontsize=9,
                           color=TEXT_PRIMARY)
            highest = max(highest, high)
    right.axhline(1.0, color=REFERENCE, linewidth=1.5, linestyle=(0, (4, 3)))
    right.annotate("1.0x = random pick", xy=(len(budgets) - 0.5, 1.0), xytext=(-4, 5),
                   textcoords="offset points", ha="right", fontsize=9,
                   color=TEXT_SECONDARY)
    right.set_xlim(-0.5, len(budgets) - 0.5)
    right.set_ylim(0, highest * 1.18)
    right.set_xticks(range(len(budgets)))
    right.set_xticklabels([f"Top {float(b) * 100:g}% flagged" for b in budgets])
    right.tick_params(axis="x", colors=TEXT_PRIMARY, length=0)
    right.set_ylabel("Lift over a random pick (bar = 95% interval)")
    right.set_title("Lift at the two review budgets", loc="left", fontsize=11,
                    fontweight="bold")
    right.legend(loc="upper center", bbox_to_anchor=(0.46, -0.09), ncol=3,
                 frameon=False, fontsize=8.5, handletextpad=0.1, columnspacing=0.7)

    for axis in (left, right):
        axis.grid(axis="y", color=GRID, linewidth=0.8)
        axis.set_axisbelow(True)
        for side in ("top", "right"):
            axis.spines[side].set_visible(False)
    scope = "all states" if summary["state"] is None else f"{summary['state']} only (smoke run)"
    fig.suptitle(
        f"Medicare billing year {summary['billing_year']}, {scope}: {n:,} providers ranked, "
        f"{n_pos:,} of them excluded after {summary['billing_year']}",
        x=0.01, ha="left", fontsize=10, color=TEXT_SECONDARY,
    )
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def write_outlier_report(frame, ranks: dict, settings: config.Settings, path: Path) -> dict:
    """The analyst-facing list: the providers furthest above their peers.

    It contains NPIs, so it only ever goes to the git-ignored output folder.
    A row here is a reason to look closer, never a finding of wrongdoing.
    """
    n = len(frame)
    z_columns = [f"z_{f}" for f in config.FEATURES]
    table = frame.copy()
    table["rank_peer_z"] = ranks["peer_z_mean"]
    table["percentile_isolation_forest"] = 100.0 * (1 - (ranks["iforest"] - 1) / n)
    table["percentile_total_payment"] = 100.0 * (1 - (ranks["total_payment"] - 1) / n)
    z_values = table[z_columns].to_numpy()
    table["main_driver"] = [
        config.FEATURE_LABELS[config.FEATURES[i]] for i in z_values.argmax(axis=1)
    ]
    table = table.sort_values("rank_peer_z").head(settings.outlier_report_rows)
    columns = [
        "rank_peer_z", "npi", "entity_code", "specialty", "state", "peer_group",
        "peer_size", "main_driver", "peer_z_mean", "peer_z_max",
        "percentile_isolation_forest", "percentile_total_payment", "total_payment",
        "raw_n_benes", "raw_pay_per_bene", "raw_srvcs_per_bene", *z_columns,
    ]
    table[columns].round(4).to_csv(path, index=False)
    # Aggregate only: which feature most often puts a provider on the list.
    return {str(k): int(v) for k, v in table["main_driver"].value_counts().items()}


# ---------------------------------------------------------------------------
# report.md
# ---------------------------------------------------------------------------

def _pct(value, digits: int = 1) -> str:
    return "n/a" if value is None or (isinstance(value, float) and math.isnan(value)) \
        else f"{value * 100:.{digits}f}%"


def _interval_pct(pair) -> str:
    return f"{pair[0] * 100:.1f}% to {pair[1] * 100:.1f}%"


def _p(value) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "n/a"
    return f"{value:.4f}" if value >= 0.0001 else "<0.0001"


def results_table(summary: dict, label_set: str) -> list[str]:
    """Markdown table of recall, lift and precision for one label set."""
    methods = {**config.METHODS, **config.SENSITIVITY_METHODS}
    lines = [
        "| Ranking | Flagged | Found | Recall (95% interval) | Lift (95% interval) "
        "| Precision | p vs. random |",
        "|---|---|---|---|---|---|---|",
    ]
    for frac in summary["settings"]["top_fracs"]:
        key = f"{frac:g}"
        for method, label in methods.items():
            block = summary["methods"][method][label_set]
            cell = block["at"][key]
            if block["n_pos"] == 0:
                lines.append(f"| {label} | top {frac * 100:g}% | 0 of 0 | n/a | n/a | n/a | n/a |")
                continue
            lines.append(
                f"| {label} | top {frac * 100:g}% ({cell['k']:,}) "
                f"| {cell['hits']:,} of {block['n_pos']:,} "
                f"| {_pct(cell['recall'])} ({_interval_pct(cell['recall_ci95'])}) "
                f"| {cell['lift']:.2f}x ({cell['lift_ci95'][0]:.2f} to {cell['lift_ci95'][1]:.2f}) "
                f"| {_pct(cell['precision'], 2)} | {_p(cell['permutation_p'])} |"
            )
    return lines


def tie_notes(summary: dict) -> list[str]:
    """Say so when a cut-off falls inside a large group of equal scores."""
    methods = {**config.METHODS, **config.SENSITIVITY_METHODS}
    notes = []
    for method, label in methods.items():
        ties = summary["methods"][method].get("ties_at_cutoff", {})
        for frac in summary["settings"]["top_fracs"]:
            tied = ties.get(f"{frac:g}", 1)
            k = summary["methods"][method]["all"]["at"][f"{frac:g}"]["k"]
            if tied > max(10, 0.01 * k):
                notes.append(
                    f"Ties: for \"{label}\" {tied:,} providers share the score at the "
                    f"top {frac * 100:g}% cut-off, so which of them are flagged is decided "
                    "by a seeded random tie-break and that row is partly luck."
                )
    return notes or ["Ties: no cut-off falls inside a large group of equal scores."]


def auroc_table(summary: dict) -> list[str]:
    methods = {**config.METHODS, **config.SENSITIVITY_METHODS}
    lines = ["| Ranking | AUROC, all later-excluded (95% interval) "
             "| AUROC, billing-related only (95% interval) |", "|---|---|---|"]
    for method, label in methods.items():
        cells = []
        for label_set in ("all", "billing_related"):
            a = summary["methods"][method][label_set]["auroc"]
            if a["value"] is None or (isinstance(a["value"], float) and math.isnan(a["value"])):
                cells.append("n/a")
            else:
                cells.append(f"{a['value']:.3f} ({a['ci95'][0]:.3f} to {a['ci95'][1]:.3f})")
        lines.append(f"| {label} | {cells[0]} | {cells[1]} |")
    return lines


def difference_table(summary: dict, label_set: str) -> list[str]:
    names = {
        "peer_z_mean_minus_total_payment": "Peer z-score minus baseline",
        "iforest_minus_total_payment": "Isolation Forest minus baseline",
        "iforest_minus_peer_z_mean": "Isolation Forest minus peer z-score",
    }
    lines = ["| Comparison | Budget | Difference (95% interval) | Clear difference? |",
             "|---|---|---|---|"]
    for key, label in names.items():
        for frac in summary["settings"]["top_fracs"]:
            cell = summary["differences"][label_set][key][f"{frac:g}"]
            diff, (lo, hi) = cell["recall_difference"], cell["ci95"]
            if diff is None or (isinstance(diff, float) and math.isnan(diff)):
                lines.append(f"| {label} | top {frac * 100:g}% | n/a | n/a |")
                continue
            clear = "yes" if (lo > 0 or hi < 0) else "no (interval includes 0)"
            lines.append(
                f"| {label} | top {frac * 100:g}% | {diff * 100:+.1f} points "
                f"({lo * 100:+.1f} to {hi * 100:+.1f}) | {clear} |"
            )
        cell = summary["differences"][label_set][key]["auroc"]
        diff, (lo, hi) = cell["difference"], cell["ci95"]
        if diff is None or (isinstance(diff, float) and math.isnan(diff)):
            lines.append(f"| {label} | whole list (AUROC) | n/a | n/a |")
            continue
        clear = "yes" if (lo > 0 or hi < 0) else "no (interval includes 0)"
        lines.append(f"| {label} | whole list (AUROC) | {diff:+.3f} "
                     f"({lo:+.3f} to {hi:+.3f}) | {clear} |")
    return lines


COMPARISON_NAMES = {
    "peer_z_mean_minus_total_payment": ("Peer-group robust z-score", "the total-payment baseline"),
    "iforest_minus_total_payment": ("Isolation Forest", "the total-payment baseline"),
    "iforest_minus_peer_z_mean": ("Isolation Forest", "the peer-group z-score"),
}
LABEL_SET_NAMES = {
    "all": "all later-excluded providers",
    "billing_related": "billing-related exclusions only",
}


def clear_differences(summary: dict) -> list[str]:
    """Every method-vs-method comparison whose 95% interval excludes zero."""
    found = []
    for label_set, block in summary["differences"].items():
        if summary["methods"]["total_payment"][label_set]["n_pos"] < MIN_LABELS_TO_COMPARE:
            continue  # a bootstrap over a handful of cases proves nothing
        label_name = LABEL_SET_NAMES.get(label_set, label_set)
        for key, (first, second) in COMPARISON_NAMES.items():
            entry = block[key]
            for budget, cell in entry.items():
                if budget == "auroc":
                    diff, (lo, hi), unit = cell["difference"], cell["ci95"], "auroc"
                else:
                    diff, (lo, hi), unit = cell["recall_difference"], cell["ci95"], "recall"
                if diff is None or (isinstance(diff, float) and math.isnan(diff)):
                    continue
                if not (lo > 0 or hi < 0):
                    continue
                direction = "above" if diff > 0 else "below"
                if unit == "auroc":
                    size = f"AUROC {abs(diff):.3f} {direction}"
                    where = "over the whole list"
                else:
                    size = f"recall {abs(diff) * 100:.1f} points {direction}"
                    where = f"at the top {float(budget) * 100:g}%"
                found.append(f"{first} is {size} {second} {where} ({label_name})")
    return found


def count_comparisons(summary: dict) -> int:
    return sum(
        len(entry)
        for label_set, block in summary["differences"].items()
        if summary["methods"]["total_payment"][label_set]["n_pos"] >= MIN_LABELS_TO_COMPARE
        for entry in block.values()
    )


def verdict_lines(summary: dict) -> list[str]:
    """Plain-language verdict, written from the numbers so it cannot drift."""
    lines = []
    block = summary["methods"]
    n_pos = block["total_payment"]["all"]["n_pos"]
    if n_pos == 0:
        return ["- There are no later-excluded providers in this run, so no ranking can be scored."]
    for frac in summary["settings"]["top_fracs"]:
        key = f"{frac:g}"
        cells = {m: block[m]["all"]["at"][key] for m in config.METHODS}
        most = max(cell["hits"] for cell in cells.values())
        if most == 0:
            lines.append(
                f"- **Top {frac * 100:g}% flagged:** none of the three rankings put a "
                f"single one of the {n_pos:,} later-excluded providers in the flagged group."
            )
            continue
        leaders = [m for m in config.METHODS if cells[m]["hits"] == most]
        lead = cells[leaders[0]]
        who = " and ".join(config.METHODS[m] for m in leaders)
        text = (
            f"- **Top {frac * 100:g}% flagged:** the highest recall is "
            f"{_pct(lead['recall'])} ({most:,} of {n_pos:,}; lift {lead['lift']:.2f}x), "
            f"reached by {who}{' (a tie)' if len(leaders) > 1 else ''}. "
        )
        beats_random = [m for m in config.METHODS if cells[m]["lift_ci95"][0] > 1]
        if len(beats_random) == len(config.METHODS):
            text += "All three rankings beat a random pick."
        elif beats_random:
            text += ("Only these clearly beat a random pick: "
                     + ", ".join(config.METHODS[m] for m in beats_random) + ".")
        else:
            text += "None of the three rankings clearly beats a random pick."
        lines.append(text)
    clear = clear_differences(summary)
    total = count_comparisons(summary)
    if total == 0:
        lines.append(
            f"- **Which ranking wins:** not answerable here. With fewer than "
            f"{MIN_LABELS_TO_COMPARE} labelled providers this run only checks that the "
            "pipeline works."
        )
    elif clear:
        lines.append(
            f"- **Which ranking wins:** no single one. {len(clear)} of the {total} "
            "method-against-method comparisons have a 95% interval that excludes zero: "
            + "; ".join(clear) + ". "
            "Every other comparison has an interval that includes zero, and with "
            f"{total} comparisons one of them can cross that line by luck."
        )
    else:
        lines.append(
            f"- **Which ranking wins:** none. All {total} method-against-method "
            "comparisons have a 95% interval that includes zero."
        )
    largest = f"{max(summary['settings']['top_fracs']):g}"
    worst_miss = 1 - max(block[m]["all"]["at"][largest]["recall"] for m in config.METHODS)
    lines.append(
        f"- **Where none of them works:** even the best ranking misses "
        f"{_pct(worst_miss)} of the later-excluded providers at the larger budget. "
        "Most of them billed like their peers in this one year of public data."
    )
    return lines


def write_report_md(summary: dict, path: Path) -> None:
    c = summary["counts"]
    s = summary["settings"]
    year = summary["billing_year"]
    scope = "all states (full run)" if summary["state"] is None \
        else f"{summary['state']} only (smoke run, not a result)"
    base_rate = c["scored_later_excluded"] / c["scored_providers"]
    levels = c["peer_levels"]
    by_year = fold_small_cells(c["later_excluded_by_year"], other="other years")
    by_type = fold_small_cells(c["later_excluded_by_type"], other="other types")
    lines = [
        f"# Billing outlier study: report ({scope})",
        "",
        f"Run date {summary['run_date']}. Billing year {year}. "
        "Every number below was produced by this run; see `metrics.json` for the full set.",
        "",
        "An outlier is not an accusation: a high score means a provider billed differently "
        "from comparable providers, which has many innocent explanations.",
        "",
        "## Summary",
        "",
        f"- **Question.** Using only Medicare's public billing totals for {year}, does a simple "
        f"outlier score rank the providers who were excluded from federal health programs "
        f"*after* {year} near the top of the list?",
        f"- **Data.** {c['scored_providers']:,} providers were ranked. Only "
        f"{c['scored_later_excluded']:,} of them ({_pct(base_rate, 3)}) were later excluded, "
        f"so every result rests on a small number of known cases.",
        *verdict_lines(summary),
        "",
        "## Data used",
        "",
        "| Item | Count |",
        "|---|---|",
        f"| Rows in the provider file (one per provider) | {c['provider_file_rows']:,} |",
        f"| Rows in the provider-and-service file | {c['service_file_rows']:,} |",
        f"| Providers kept (United States, known state and specialty) | {c['providers_kept']:,} |",
        f"| ...of which individuals / organisations | {c['providers_individual']:,} / "
        f"{c['providers_organisation']:,} |",
        f"| Specialties / states and territories | {c['specialties']} / {c['states']} |",
        f"| Medicare payment covered | ${c['total_payment_usd'] / 1e9:,.2f} billion |",
        f"| Rows on the exclusion list | {c['exclusion_rows']:,} |",
        f"| ...with a usable NPI | {c['exclusion_rows_with_npi']:,} "
        f"({c['exclusion_distinct_npi']:,} distinct) |",
        f"| ...first excluded after {year} | {c['exclusion_distinct_npi_after_year']:,} |",
        f"| Exclusion dates on the list | {c['exclusion_date_min']} to {c['exclusion_date_max']} |",
        "",
        "## Labels: how few there are",
        "",
        f"- Providers who billed in {year} and were first excluded after {year}: "
        f"**{c['billed_later_excluded']:,}**.",
        f"- Of those, {c['later_excluded_without_peer_group']:,} had no peer group and could "
        f"not be ranked, leaving **{c['scored_later_excluded']:,}** labelled providers "
        f"({c['scored_later_excluded_billing_related']:,} with a billing-related exclusion type).",
        f"- Providers who billed in {year} but were already excluded by the end of {year}: "
        f"{c['billed_already_excluded']:,} (dropped, because flagging them proves nothing).",
        "- By exclusion year: " + ", ".join(f"{k}: {v}" for k, v in by_year.items()) + ".",
        "- By exclusion type: " + ", ".join(f"{k}: {v}" for k, v in by_type.items()) + ".",
        "- The list only carries people and companies that are excluded *today*, and most "
        "rows have no NPI, so the true number of later-excluded billers is higher than this.",
        "",
        "## Peer groups and features",
        "",
        f"- Peer groups: **{c['peer_groups']:,}** (median size {c['peer_size_median']:,.0f}). "
        f"Minimum size {s['min_peer_size']}.",
    ]
    for level, label in (("specialty x state", "same specialty and state"),
                         ("specialty", "same specialty, all states (state cell too small)"),
                         ("none", "no peer group (left out)")):
        if level in levels:
            lines.append(f"  - {label}: {levels[level]['providers']:,} providers"
                         + (f" in {levels[level]['groups']:,} groups" if level != "none" else ""))
    lines += [
        "- Features, each turned into a robust z-score inside the peer group "
        "(share of ranked providers that have the feature):",
    ]
    for feature in config.FEATURES:
        share = c["feature_coverage"].get(feature, 0.0)
        lines.append(f"  - {config.FEATURE_LABELS[feature]} ({_pct(share)})")
    lines += [
        f"- {c['features_not_scored_groups']:,} of {c['peer_feature_cells']:,} peer-group x "
        "feature cells had no usable spread or too few values and were not scored.",
        "",
        "## Results: all later-excluded providers",
        "",
        *results_table(summary, "all"),
        "",
        "Recall = share of the later-excluded providers that land in the flagged group. "
        "Lift = recall divided by the share flagged (1.00x = random). "
        "Precision = share of the flagged providers that were later excluded. "
        f"Intervals are percentile bootstraps over the labelled providers ({s['n_boot']:,} "
        f"resamples); p is a one-sided label-shuffling test ({s['n_perm']:,} shuffles).",
        "An interval of 0.0% to 0.0% only means that no labelled provider was found; a "
        "bootstrap cannot show uncertainty around zero hits.",
        "",
        *tie_notes(summary),
        "",
        "## Results: billing-related exclusion types only",
        "",
        *results_table(summary, "billing_related"),
        "",
        "## Whole-list view (AUROC)",
        "",
        *auroc_table(summary),
        "",
        "AUROC is the chance that a later-excluded provider is ranked above a provider who "
        "was not; 0.5 is a coin flip.",
        "",
        "## Is one ranking really better than another?",
        "",
        "All later-excluded providers:",
        "",
        *difference_table(summary, "all"),
        "",
        "Billing-related exclusion types only:",
        "",
        *difference_table(summary, "billing_related"),
        "",
        "## Isolation Forest: does the seed matter?",
        "",
        "| Seed | " + " | ".join(f"Recall, top {f * 100:g}%" for f in s["top_fracs"]) + " |",
        "|---|" + "---|" * len(s["top_fracs"]),
    ]
    for run in summary["iforest_seed_runs"]:
        lines.append(f"| {run['seed']} | " + " | ".join(
            _pct(run["recall"][f"{f:g}"]) for f in s["top_fracs"]) + " |")
    lines += [
        "",
        f"The reported Isolation Forest ranking averages the {len(s['iforest_seeds'])} seeds.",
        "",
        "## Do the rankings flag the same later-excluded providers?",
        "",
        "| Budget | Flagged by at least one ranking | Later-excluded among them "
        "| Later-excluded flagged by all three |",
        "|---|---|---|---|",
    ]
    for frac in s["top_fracs"]:
        o = summary["overlap"][f"{frac:g}"]
        lines.append(
            f"| top {frac * 100:g}% | {o['flagged_by_any_method']:,} "
            f"| {o['later_excluded_flagged_by_any_method']:,} "
            f"| {o['later_excluded_flagged_by_all_methods']:,} |"
        )
    drivers = fold_small_cells(c.get("outlier_report_main_drivers", {}), other="other features")
    if drivers:
        listed = sum(drivers.values())
        lines += [
            "",
            "## What puts a provider on the outlier report",
            "",
            f"The feature with the largest z-score for each of the {listed:,} providers "
            "on the outlier report (the top of the peer z-score ranking):",
            "",
            "| Main driver | Providers |",
            "|---|---|",
            *[f"| {name} | {count:,} |" for name, count in drivers.items()],
        ]
    lines += ["", "## Where the later-excluded providers are", ""]
    if c["specialty_label_rates"]:
        lines += ["| Specialty | Providers ranked | Later excluded | Per 10,000 |",
                  "|---|---|---|---|"]
        for row in c["specialty_label_rates"]:
            lines.append(f"| {row['specialty']} | {row['providers']:,} "
                         f"| {row['later_excluded']} | {row['rate_per_10k']:.1f} |")
        lines += ["", f"Only specialties with at least {SMALL_CELL} later-excluded providers "
                  "are shown. Peer-group scores compare a provider with the same specialty, "
                  "so they cannot use these differences between specialties."]
    else:
        lines.append(f"No specialty has {SMALL_CELL} or more later-excluded providers in this run.")
    lines += [
        "",
        "## Files",
        "",
        "- `recall_chart.png`: recall against the share of providers flagged, and lift "
        "with intervals.",
        f"- `outlier_report.csv`: the {s.get('outlier_report_rows', 'top')} providers furthest "
        "above their peers, with the feature that drives each score. It contains NPIs and "
        "stays in this git-ignored folder. It is a list of billing patterns worth a second "
        "look, not a list of wrongdoers.",
        "- `metrics.json`: every aggregate number in this report.",
        "",
        "## Limits",
        "",
        "- One year of public totals. No claim lines, dates, diagnoses or referral patterns, "
        "which is where most real fraud signals live.",
        "- CMS hides any line with 10 or fewer patients, so small billers are partly invisible.",
        "- Exclusion is a narrow label: many exclusions follow licence actions or convictions "
        "that have nothing to do with billing volume, and most improper billing never ends "
        "in exclusion.",
        "- The exclusion list is today's list; reinstated providers have been removed from it.",
        "- Intervals reflect the small number of labelled providers, not errors in the "
        "source data.",
        "",
        f"Run time {summary['timings']['total_s']} s "
        f"(download {summary['timings']['download_s']} s, SQL {summary['timings']['sql_s']} s, "
        f"Isolation Forest {summary['timings']['iforest_s']} s, "
        f"scoring {summary['timings']['evaluation_s']} s)"
        + (f", peak memory {summary['timings']['peak_memory_mb']:,.0f} MB."
           if summary["timings"].get("peak_memory_mb") else "."),
        "",
    ]
    Path(path).write_text("\n".join(lines), encoding="utf-8")
