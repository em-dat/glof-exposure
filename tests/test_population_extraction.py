"""Tests for population extraction (script 04)."""

import geopandas as gpd
import numpy as np
import pytest
from shapely.geometry import box

from glofs_exposure.population_extraction import compute_population, circular_buffer
import pandas as pd


def test_zonal_sum_known_values(mock_pop_raster):
    # 5×5 grid, all cells = 100; a polygon covering 4 cells should sum ~400
    zone = gpd.GeoDataFrame(
        [{"event_id": "E001", "L_km": 50, "method": "test", "geometry": box(0.01, 0.01, 0.03, 0.03)}],
        crs="EPSG:4326",
    )
    result = compute_population(zone, mock_pop_raster)
    assert result.iloc[0]["exposed_population"] == pytest.approx(400.0, rel=0.2)


def test_ptar_equals_population(mock_pop_raster):
    zone = gpd.GeoDataFrame(
        [{"event_id": "E001", "L_km": 50, "method": "test", "geometry": box(0.0, 0.0, 0.05, 0.05)}],
        crs="EPSG:4326",
    )
    result = compute_population(zone, mock_pop_raster)
    row = result.iloc[0]
    assert row["PTAR_person_years"] == row["exposed_population"]


def test_circular_buffer_produces_one_row_per_event():
    events = pd.DataFrame({
        "event_id": ["E001", "E002"],
        "latitude": [28.0, 46.0],
        "longitude": [85.0, 8.0],
    })
    gdf = circular_buffer(events, radius_m=50_000)
    assert len(gdf) == 2
    assert set(gdf["method"]) == {"circular (50 km)"}
