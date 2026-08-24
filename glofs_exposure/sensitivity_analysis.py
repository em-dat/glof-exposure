"""Sensitivity analysis: aggregate exposure estimates and compute mortality incidence rates."""

import pandas as pd

from glofs_exposure.config import CFG

DEATHS_SCALE = 1_000  # per 1,000 person-years


def compute_incidence(df: pd.DataFrame) -> pd.DataFrame:
    """Add mortality_per_1k_py column. Requires deaths and PTAR_person_years columns.

    Events with zero exposed population yield NaN (not inf) so they are excluded
    from median calculations rather than dominating them.
    """
    import numpy as np

    df = df.copy()
    df["mortality_per_1k_py"] = (df["deaths"] / df["PTAR_person_years"]) * DEATHS_SCALE
    df["mortality_per_1k_py"] = df["mortality_per_1k_py"].replace([np.inf, -np.inf], np.nan)
    return df


def sensitivity_table(df: pd.DataFrame, group_col: str = "region") -> pd.DataFrame:
    """Pivot to (region, method) × (L_km, width_km) table of median mortality incidence rates.

    Produces a column for each (L_km, width_km) variant in the data.
    For the circular baseline (no width_km), width_km defaults to 0.
    Includes a pooled 'All' row and an n_events column showing non-NaN event count.
    """
    import numpy as np

    L_ref = CFG.get("sensitivity", {}).get("L_km", [50.0])[0]
    w_ref = CFG.get("sensitivity", {}).get("width_km", [1.0])[0]
    baseline_radius = CFG.get("sensitivity", {}).get("baseline_radius_km", 50.0)
    baseline_method = f"circular ({int(baseline_radius)} km)"

    df = df.copy()
    if "width_km" not in df.columns:
        df["width_km"] = 0.0
    df["width_km"] = df["width_km"].fillna(0.0)

    def _build_pivot(data: pd.DataFrame, label: str) -> pd.DataFrame:
        summary = (
            data.groupby([group_col, "method", "L_km", "width_km"])["mortality_per_1k_py"]
            .agg(median="median", n=lambda x: x.notna().sum())
            .reset_index()
        )
        summary["col_med"] = summary.apply(
            lambda r: f"L={int(r['L_km'])}km_w={r['width_km']:.0f}km"
            if r["width_km"] > 0
            else f"L={int(r['L_km'])}km",
            axis=1,
        )
        pivot_med = summary.pivot_table(
            index=[group_col, "method"], columns="col_med", values="median"
        )
        # n_events: number of events with non-NaN incidence for the reference L/w corridor
        # (or baseline); representative count per row
        n_ref = summary[
            ((summary["L_km"] == L_ref) & (summary["width_km"] == w_ref))
            | ((summary["method"] == baseline_method) & (summary["L_km"] == baseline_radius))
        ].set_index([group_col, "method"])["n"]
        pivot_med["n_events"] = n_ref
        return pivot_med.reset_index()

    regional = _build_pivot(df, group_col)

    # Pooled "All" row
    pooled = df.copy()
    pooled[group_col] = "All"
    pooled_row = _build_pivot(pooled, group_col)

    return pd.concat([regional, pooled_row], ignore_index=True)
