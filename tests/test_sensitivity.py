"""Tests for sensitivity analysis monotonicity (script 05)."""

import pandas as pd
import pytest

from glofs_exposure.config import CFG
from glofs_exposure.sensitivity_analysis import compute_incidence, sensitivity_table


def _make_results(method: str, L_values: list[int], pop_values: list[float]) -> pd.DataFrame:
    rows = []
    for L, pop in zip(L_values, pop_values):
        rows.append({
            "event_id": "E001",
            "region": "HMA",
            "method": method,
            "L_km": L,
            "exposed_population": pop,
            "PTAR_person_years": pop,
            "deaths": 5.0,
        })
    return pd.DataFrame(rows)


def test_larger_L_gives_more_or_equal_population():
    """For any fixed method, population at L=100 must be >= population at L=50."""
    for method in ["corridor", "flow_corridor"]:
        df = _make_results(method, [50, 75, 100], [1000, 1500, 2000])
        df = compute_incidence(df)
        pop_by_L = df.set_index("L_km")["exposed_population"]
        assert pop_by_L[100] >= pop_by_L[75] >= pop_by_L[50], (
            f"Monotonicity violated for method={method}"
        )


def test_incidence_inversely_proportional_to_population():
    """More exposed population → lower incidence rate (deaths held constant)."""
    df = _make_results("corridor", [50, 100], [1000, 2000])
    df = compute_incidence(df)
    rates = df.set_index("L_km")["mortality_per_1k_py"]
    assert rates[100] < rates[50]


def test_sensitivity_table_shape():
    rows = []
    for method in ["corridor", "flow_corridor"]:
        for L in [50, 75, 100]:
            rows.append({"event_id": "E001", "region": "HMA", "method": method,
                         "L_km": L, "exposed_population": 1000, "PTAR_person_years": 1000,
                         "deaths": 3, "mortality_per_1k_py": 3.0})
    df = pd.DataFrame(rows)
    table = sensitivity_table(df)
    assert "L=50km" in table.columns
    assert "L=100km" in table.columns
    assert len(table) == 4  # 2 methods × 1 region + 2 methods × "All" pooled row


def test_sensitivity_includes_flow_corridor():
    """flow_corridor entries appear in the sensitivity table with non-NaN n_events."""
    rows = []
    for L in [50, 75, 100]:
        for w in [1.0, 2.0]:
            rows.append({
                "event_id": "E001", "region": "HMA", "method": "flow_corridor",
                "L_km": L, "width_km": w,
                "exposed_population": 1000 + L * 10,
                "PTAR_person_years": 1000 + L * 10,
                "deaths": 5.0, "mortality_per_1k_py": 5.0,
            })
    for L in [50, 75, 100]:
        for w in [1.0, 2.0]:
            rows.append({
                "event_id": "E001", "region": "HMA", "method": "corridor",
                "L_km": L, "width_km": w,
                "exposed_population": 800 + L * 8,
                "PTAR_person_years": 800 + L * 8,
                "deaths": 4.0, "mortality_per_1k_py": 4.0,
            })

    df = pd.DataFrame(rows)
    result = sensitivity_table(df)

    assert "flow_corridor" in result["method"].values
    flow_rows = result[result["method"] == "flow_corridor"]
    assert len(flow_rows) > 0
    for _, row in flow_rows.iterrows():
        assert pd.notna(row["n_events"]), f"n_events NaN for flow_corridor region={row['region']}"
