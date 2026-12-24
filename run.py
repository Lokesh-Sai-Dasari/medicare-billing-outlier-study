"""Run the billing outlier study.

    python run.py --smoke     one small state through the CMS data API (under a minute)
    python run.py             every state from the bulk files (about 3.7 GB download)

Outputs go to out/ (full run) or out/smoke/ (smoke run).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from outlier_study import config, pipeline


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--smoke", action="store_true",
                        help="fast check on one state via the data API")
    parser.add_argument("--state", default="NV",
                        help="two-letter state for --smoke (default NV)")
    parser.add_argument("--data-dir", type=Path, default=Path("data"),
                        help="where downloads are cached (default data/)")
    parser.add_argument("--out-dir", type=Path, default=None,
                        help="where results go (default out/ or out/smoke/)")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    if args.smoke:
        state = args.state.upper()
        if len(state) != 2 or not state.isalpha():
            print("--state must be a two-letter code such as NV", file=sys.stderr)
            return 2
        settings = config.Settings.smoke(state)
    else:
        settings = config.Settings()
    settings = replace(settings, data_dir=args.data_dir)
    if args.out_dir is not None:
        settings = replace(settings, out_dir=args.out_dir)
    summary = pipeline.run(settings)

    counts = summary["counts"]
    print()
    print(f"providers ranked: {counts['scored_providers']:,}   "
          f"peer groups: {counts['peer_groups']:,}   "
          f"later excluded: {counts['scored_later_excluded']:,}")
    for method, label in config.METHODS.items():
        block = summary["methods"][method]["all"]
        cells = "   ".join(
            f"top {cell['frac'] * 100:g}%: recall {cell['recall'] * 100:.1f}% "
            f"lift {cell['lift']:.2f}x"
            for cell in block["at"].values()
        ) if block["n_pos"] else "no labelled providers"
        print(f"  {label:<36} {cells}")
    print(f"report: {(settings.out_dir / 'report.md').as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
