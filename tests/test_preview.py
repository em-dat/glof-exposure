"""Tests for the per-event preview renderer (script 06) and its tile helper.

Rendering runs with ``basemap=False`` so the suite never touches the network.
"""

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import Point, box

from glofs_exposure import basemap as bm
from glofs_exposure.preview import render_event_preview


# --- tile-math helpers (pure, no network) ----------------------------------

def test_merc_roundtrip():
    for lon, lat in [(0, 0), (7.3, 46.0), (-77.2, -9.5), (-17.4, 64.4)]:
        x, y = bm.lonlat_to_merc(lon, lat)
        assert bm.merc_x_to_lon(x) == pytest.approx(lon, abs=1e-6)
        assert bm.merc_y_to_lat(y) == pytest.approx(lat, abs=1e-4)


def test_pick_zoom_is_bounded_and_monotone():
    wide = bm.pick_zoom(0, 0, 40, 40)
    narrow = bm.pick_zoom(7.0, 46.0, 7.1, 46.1)
    assert 4 <= wide <= 15
    assert 4 <= narrow <= 15
    assert narrow > wide  # a smaller extent supports a higher zoom


# --- event rendering fixture ------------------------------------------------

@pytest.fixture
def event_dir(tmp_path):
    """Minimal event folder: origin point, both-width corridors, population raster."""
    d = tmp_path / "5"
    d.mkdir()

    gpd.GeoDataFrame(
        [{"event_id": 5, "country": "Testland", "year": 2000, "region": "Range",
          "deaths": 12, "geometry": Point(7.30, 46.00)}],
        crs="OGC:CRS84",
    ).to_file(d / "origin.fgb", driver="FlatGeobuf")

    rows = []
    for L in (50.0, 75.0, 100.0):
        span = 0.02 + L / 5000.0  # nested boxes grow with L
        for w in (1.0, 2.0):
            rows.append({
                "event_id": 5, "L_km": L, "width_km": w, "method": "corridor (MERIT-Hydro)",
                "exposed_population": 1000.0, "PTAR_person_years": 1000.0,
                "geometry": box(7.28, 45.98, 7.28 + span, 45.98 + span),
            })
    gpd.GeoDataFrame(rows, crs="OGC:CRS84").to_file(
        d / "merit_corridors_pop.fgb", driver="FlatGeobuf"
    )

    pop = np.full((10, 10), 50.0, dtype=np.float32)
    transform = from_bounds(7.27, 45.97, 7.42, 46.12, 10, 10)
    with rasterio.open(
        d / "population.tif", "w", driver="GTiff", height=10, width=10, count=1,
        dtype=np.float32, crs="EPSG:4326", transform=transform, nodata=-9999,
    ) as dst:
        dst.write(pop, 1)
    return d


def test_render_writes_png(event_dir, tmp_path):
    out = tmp_path / "previews" / "glof_005.png"
    assert render_event_preview(event_dir, out, basemap=False) is True
    assert out.exists() and out.stat().st_size > 5000


def test_render_without_corridors_returns_false(tmp_path):
    d = tmp_path / "9"
    d.mkdir()
    gpd.GeoDataFrame([{"event_id": 9, "geometry": Point(7.3, 46.0)}], crs="OGC:CRS84").to_file(
        d / "origin.fgb", driver="FlatGeobuf"
    )
    out = tmp_path / "glof_009.png"
    assert render_event_preview(d, out, basemap=False) is False
    assert not out.exists()
