"""Compare new exposure estimates against the original 50 km circular buffer results.

Produces a comparison CSV and summary statistics of percentage change in:
- Exposed population
- Mortality incidence rates

by region and method.
"""

import argparse
from pathlib import Path

import pandas as pd

from glofs_exposure.config import CFG, get_path


def percent_change(new: pd.Series, baseline: pd.Series) -> pd.Series:
    return ((new - baseline) / baseline.replace(0, float("nan"))) * 100


def compare(results: pd.DataFrame) -> pd.DataFrame:
    baseline_radius_km = int(CFG.get("sensitivity", {}).get("baseline_radius_km", 50.0))
    baseline_method = f"circular ({baseline_radius_km} km)"

    baseline = results[results["method"] == baseline_method][
        ["event_id", "exposed_population", "mortality_per_1k_py"]
    ].rename(columns={"exposed_population": "pop_baseline", "mortality_per_1k_py": "incidence_baseline"})

    new_methods = results[results["method"] != baseline_method].copy()
    merged = new_methods.merge(baseline, on="event_id", how="left")
    merged["pct_change_pop"] = percent_change(merged["exposed_population"], merged["pop_baseline"])
    merged["pct_change_incidence"] = percent_change(merged["mortality_per_1k_py"], merged["incidence_baseline"])

    # Flag events where circular baseline captured < 1 person — % changes are meaningless
    # (typically subglacial lake starting coordinates, e.g. Iceland jökulhlaups)
    merged["baseline_too_small"] = merged["pop_baseline"] < 1.0

    return merged


def main():
    parser = argparse.ArgumentParser(description="Compare new methods to original buffer")
    parser.add_argument(
        "results_csv",
        type=Path,
        nargs="?",
        default=get_path("results_dir") / "full_results.csv",
        help=f"Full results CSV from script 04 (default: {get_path('results_dir') / 'full_results.csv'})",
    )
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        default=get_path("results_dir") / "comparison.csv",
        help=f"Output comparison CSV (default: {get_path('results_dir') / 'comparison.csv'})",
    )
    args = parser.parse_args()

    results = pd.read_csv(args.results_csv)
    comparison = compare(results)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(args.output, index=False)

    # Exclude events with near-zero baseline (< 1 person) from summary statistics
    valid = comparison[~comparison["baseline_too_small"]]
    n_excluded = comparison["baseline_too_small"].sum() // 6  # 6 corridor variants per event
    if n_excluded:
        print(f"Note: {n_excluded} events excluded from summary (pop_baseline < 1 person — subglacial start coordinates)")

    summary = (
        valid.groupby(["region", "method", "L_km"])[["pct_change_pop", "pct_change_incidence"]]
        .median()
        .round(1)
    )
    baseline_radius_km = int(CFG.get("sensitivity", {}).get("baseline_radius_km", 50.0))
    print(f"Median % change vs. original {baseline_radius_km} km circular buffer:")
    print(summary.to_string())


if __name__ == "__main__":
    main()
