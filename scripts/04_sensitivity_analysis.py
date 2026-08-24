"""CLI: aggregate exposure estimates and compute sensitivity table."""

import argparse
from pathlib import Path

import pandas as pd

from glofs_exposure.config import get_path
from glofs_exposure.sensitivity_analysis import compute_incidence, sensitivity_table


def main():
    parser = argparse.ArgumentParser(description="Sensitivity analysis on exposure estimates")
    parser.add_argument(
        "population_csv",
        type=Path,
        nargs="?",
        default=get_path("results_dir") / "all_population.csv",
        help=f"Combined population CSV (default: {get_path('results_dir') / 'all_population.csv'})",
    )
    parser.add_argument(
        "events_csv",
        type=Path,
        nargs="?",
        default=get_path("events"),
        help=f"Events CSV with deaths column (default: {get_path('events')})",
    )
    parser.add_argument(
        "output_dir",
        type=Path,
        nargs="?",
        default=get_path("results_dir"),
        help=f"Directory for output tables (default: {get_path('results_dir')})",
    )
    args = parser.parse_args()

    pop = pd.read_csv(args.population_csv)
    events = pd.read_csv(args.events_csv)
    merged = pop.merge(
        events[["event_id", "country", "region", "deaths", "year"]], on="event_id", how="left"
    )
    merged = merged[merged["deaths"].notna()]
    merged = compute_incidence(merged)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    merged.to_csv(args.output_dir / "full_results.csv", index=False)

    table = sensitivity_table(merged)
    table.to_csv(args.output_dir / "sensitivity_table.csv", index=False)

    print(f"Results saved to {args.output_dir}")
    print("\nSensitivity table (median mortality incidence per 1,000 person-years):")
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
