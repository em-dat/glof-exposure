"""Unit tests for the D8 flow-path trace and buffer core (no network / heavy data).

These exercise ``_trace_d8`` and ``_buffer_line`` directly on synthetic
flow-direction arrays, so they run fast and offline. The data-backed
``trace_flow_path`` / ``build_flow_path_corridor`` wrappers (which resolve real
MERIT/HydroSHEDS rasters) are covered by the end-to-end pipeline run.
"""

import numpy as np
import pytest
from pyproj import Geod
from rasterio.transform import from_origin
from shapely.geometry import LineString, Point

from glofs_exposure.flow_routing import _trace_d8, _buffer_line

_GEOD = Geod(ellps="WGS84")
_RES = 0.001  # ~111 m cell at the equator, mimics a fine flow-direction grid

# D8 codes (ESRI/MERIT-Hydro): 1=E, 4=S. 0 = river mouth (terminal).


def _transform(nrows, ncols, west=0.0, north=0.05):
    """North-up affine for a synthetic grid at _RES resolution."""
    return from_origin(west, north, _RES, _RES)


def _origin_lonlat(transform, row, col):
    """Cell-centre lon/lat for a (row, col) so the trace starts on a cell centre."""
    x, y = transform * (col + 0.5, row + 0.5)
    return x, y


def test_straight_east_exact_length():
    ncols = 400
    fdir = np.ones((5, ncols), dtype=np.uint8)  # all cells flow East
    t = _transform(5, ncols)
    lon, lat = _origin_lonlat(t, row=2, col=5)
    L = 10.0
    line = _trace_d8(fdir, t, lon, lat, L)
    assert line is not None
    # exact-L truncation
    assert _GEOD.geometry_length(line) / 1000.0 == pytest.approx(L, abs=1e-6)
    # starts exactly at the origin, and heads east (increasing lon, ~constant lat)
    assert line.coords[0] == pytest.approx((lon, lat))
    assert line.coords[-1][0] > line.coords[0][0]
    assert line.coords[-1][1] == pytest.approx(lat, abs=1e-6)


def test_bend_east_then_south():
    ncols, nrows = 300, 300
    fdir = np.ones((nrows, ncols), dtype=np.uint8)  # East by default
    fdir[:, 150:] = 4                               # South beyond column 150
    t = _transform(nrows, ncols)
    lon, lat = _origin_lonlat(t, row=5, col=5)
    L = 30.0
    line = _trace_d8(fdir, t, lon, lat, L)
    assert line is not None
    assert _GEOD.geometry_length(line) / 1000.0 == pytest.approx(L, abs=1e-6)
    xs = [c[0] for c in line.coords]
    ys = [c[1] for c in line.coords]
    assert max(xs) > line.coords[0][0]          # went east
    assert min(ys) < line.coords[0][1] - _RES   # then turned south


def test_terminal_value_stops_before_L():
    ncols = 400
    fdir = np.ones((5, ncols), dtype=np.uint8)
    fdir[:, 30] = 0  # river mouth 25 cells east of the origin -> stops early
    t = _transform(5, ncols)
    lon, lat = _origin_lonlat(t, row=2, col=5)
    line = _trace_d8(fdir, t, lon, lat, L_km=50.0)
    assert line is not None
    length_km = _GEOD.geometry_length(line) / 1000.0
    assert 2.0 < length_km < 5.0  # ~25 cells * ~111 m, well short of 50 km


def test_origin_outside_grid_returns_none():
    fdir = np.ones((5, 5), dtype=np.uint8)
    t = _transform(5, 5)
    assert _trace_d8(fdir, t, lon=10.0, lat=10.0, L_km=5.0) is None


def test_buffer_metric_width_and_round_cap():
    import math

    # A straight ~10 km E-W line near the equator.
    width_m = 1000.0
    line = LineString([(0.0, 0.0), (0.09, 0.0)])
    poly = _buffer_line(line, width_m)
    assert poly is not None
    # Reproject to the line's UTM to measure metric geometry.
    import geopandas as gpd
    utm = gpd.GeoSeries([line], crs="EPSG:4326").estimate_utm_crs()
    line_m = gpd.GeoSeries([line], crs="EPSG:4326").to_crs(utm).iloc[0]
    poly_m = gpd.GeoSeries([poly], crs="EPSG:4326").to_crs(utm).iloc[0]
    # Round cap: area ~= length*(2*width) + a full disc of radius width (two half-caps).
    expected_area = line_m.length * 2 * width_m + math.pi * width_m**2
    assert poly_m.area == pytest.approx(expected_area, rel=0.02)
    # Along-flow extent is ~length + 2*width (a half-disc overshoot at each end).
    minx, _, maxx, _ = poly_m.bounds
    assert (maxx - minx) == pytest.approx(line_m.length + 2 * width_m, rel=0.02)
