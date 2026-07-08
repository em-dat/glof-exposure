"""Regression test: circular buffer results must match manuscript values within 1%.

Golden values (event_id → exposed_population) are derived from the manuscript's
supplementary data. Update this file after the first confirmed run against real data.
"""

import pytest
import pandas as pd
import geopandas as gpd
from pathlib import Path

from glofs_exposure.population_extraction import circular_buffer, compute_population


# Placeholder golden values — replace with actual manuscript values once GPWv4 is downloaded.
# Keys are event_ids; values are exposed population from the original 50 km buffer.
GOLDEN = {
    # "E001": 125_000,
    # "E002": 4_200_000,
}

TOLERANCE = 0.01  # 1%


_POP_RASTER = Path(
    "data/raw/gpw-v4-population-count-rev11_2020_30_sec_tif"
    "/gpw_v4_population_count_rev11_2020_30_sec.tif"
)


@pytest.mark.skipif(
    not _POP_RASTER.exists() or not GOLDEN,
    reason="GPWv4 raster not present or GOLDEN values not yet populated",
)
def test_circular_buffer_matches_manuscript():
    events = pd.read_csv("data/processed/events.csv")
    # Filter to golden events only
    test_events = events[events["event_id"].isin(GOLDEN)]
    assert len(test_events) > 0, "No golden events found in events.csv"

    zones = circular_buffer(test_events, radius_m=50_000)
    results = compute_population(zones, _POP_RASTER)

    for _, row in results.iterrows():
        eid = row["event_id"]
        if eid in GOLDEN:
            expected = GOLDEN[eid]
            actual = row["exposed_population"]
            rel_err = abs(actual - expected) / expected
            assert rel_err <= TOLERANCE, (
                f"Event {eid}: expected {expected}, got {actual:.0f} (rel error {rel_err:.2%})"
            )
