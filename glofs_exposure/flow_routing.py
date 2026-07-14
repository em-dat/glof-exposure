"""D8 flow-direction-raster downstream trace for GLOF exposure corridors.

Traces the flow path directly on a D8 flow-direction *raster* (3 arc-second /
~90 m). Starting from the GLOF origin cell it steps cell-to-cell down the D8
pointer, accumulating true geodesic distance, and stops at exactly ``L_km`` (or
at a river mouth / ocean / depression). This gives a path that

* starts exactly at the origin (no snap-to-channel step),
* follows the routed path across terrain even where no reach is mapped, and
* terminates at exactly the target length ``L`` (no reach-segmentation overshoot).

Two interchangeable flow-direction sources (``source=``):

* ``"merit"`` — MERIT-Hydro (Yamazaki et al. 2019), ``flowdir{basin}.tif``
  fetched through the ``delineator`` data cache. Global coverage.
* ``"hydrosheds"`` — HydroSHEDS v1 DIR 3s continental grids under
  ``data/hydrosheds_dir/``. Coverage stops at 60 deg N (no Iceland).

Both share the ESRI D8 encoding. Tracing/buffering use ``rasterio`` + ``pyproj``.
Corridors are buffered in a per-event UTM CRS (so the width is a true ground
distance, with no Web-Mercator latitude inflation) using round caps.
"""

import os
from pathlib import Path
import sqlite3

import numpy as np
import rasterio
from rasterio.windows import from_bounds
import geopandas as gpd
from pyproj import Geod
from shapely.geometry import LineString, Point

from glofs_exposure.config import CFG, get_path

from delineator.constants import MEGABASINS_DB_FILE, USE_SPATIALITE
from delineator.data import _find_data_file
from delineator.settings import DelineatorConfig
from delineator.spatial import _point_in_polygon_analysis

_OUT_CRS = CFG.get("crs", {}).get("default", "EPSG:4326")
_GEOD = Geod(ellps=CFG.get("crs", {}).get("geodetic_ellipsoid", "WGS84"))

# Root for HydroSHEDS v1 DIR 3s continental grids.
_HYDROSHEDS_DIR = Path(os.environ.get("GLOF_HYDROSHEDS_DIR", get_path("hydrosheds_dir")))

# MERIT-Hydro / ESRI D8 encoding -> (drow, dcol) in raster space (row increases south)
_D8 = {
    1: (0, 1),    # E
    2: (1, 1),    # SE
    4: (1, 0),    # S
    8: (1, -1),   # SW
    16: (0, -1),  # W
    32: (-1, -1),  # NW
    64: (-1, 0),  # N
    128: (-1, 1),  # NE
}
# Any value not in _D8 (0 mouth, 247/255 ocean-or-pit, nodata) terminates the trace.

_MAX_STEPS = CFG.get("routing", {}).get("max_steps", 500_000)


def find_basin(lon: float, lat: float) -> int | None:
    """Return the 2-digit Pfafstetter level-2 basin containing (lon, lat)."""
    conn = sqlite3.connect(MEGABASINS_DB_FILE)
    try:
        basin = _point_in_polygon_analysis(
            conn, Point(lon, lat), table="megabasins",
            geom_col="geometry", id_col="basin",
            use_spatialite=USE_SPATIALITE, search_dist=0.1,
        )
    finally:
        conn.close()
    return int(basin) if basin is not None else None


def _hydrosheds_tiles() -> list[Path]:
    """Return all HydroSHEDS DIR 3s GeoTIFFs under the data dir (any nesting)."""
    if not _HYDROSHEDS_DIR.exists():
        return []
    return sorted(_HYDROSHEDS_DIR.rglob("*_dir_3s.tif"))


def _resolve_raster(
    lon: float, lat: float, source: str, config: DelineatorConfig
) -> Path | str | None:
    """Return the flow-direction raster path for (lon, lat) under the given source.

    ``"merit"``: the MERIT-Hydro ``flowdir{basin}.tif`` for the containing basin.
    ``"hydrosheds"``: the HydroSHEDS DIR 3s continental tile whose bounds contain
    the point (None if none does, e.g. above 60 deg N).
    """
    if source == "merit":
        basin = find_basin(lon, lat)
        if basin is None:
            return None
        return _find_data_file(f"flowdir{basin:02d}.tif", config)
    if source == "hydrosheds":
        for tile in _hydrosheds_tiles():
            with rasterio.open(tile) as src:
                b = src.bounds
            if b.left <= lon <= b.right and b.bottom <= lat <= b.top:
                return tile
        return None
    raise ValueError(f"unknown flow-direction source: {source!r}")


def trace_flow_path(
    lon: float,
    lat: float,
    L_km: float,
    source: str = "merit",
    config: DelineatorConfig | None = None,
) -> LineString | None:
    """Trace the D8 flow path downstream from (lon, lat) for L_km.

    Returns a LineString in EPSG:4326 (origin first), truncated to exactly
    ``L_km`` of geodesic length, or None if the basin/raster is unavailable or
    the origin sits on a non-flowing cell.
    """
    if config is None:
        config = DelineatorConfig()

    fdir_path = _resolve_raster(lon, lat, source, config)
    if fdir_path is None:
        return None

    with rasterio.open(fdir_path) as src:
        # A downstream path of length L cannot stray more than L km (straight
        # line) from the origin, so a window of that radius fully contains it.
        lat_deg = L_km / 110.57 + 0.05
        lon_deg = L_km / (111.32 * max(np.cos(np.radians(lat)), 0.1)) + 0.05
        left = max(lon - lon_deg, src.bounds.left)
        right = min(lon + lon_deg, src.bounds.right)
        bottom = max(lat - lat_deg, src.bounds.bottom)
        top = min(lat + lat_deg, src.bounds.top)
        win = from_bounds(left, bottom, right, top, src.transform)
        fdir = src.read(1, window=win)
        wt = src.window_transform(win)

    return _trace_d8(fdir, wt, lon, lat, L_km)


def _trace_d8(fdir, window_transform, lon: float, lat: float, L_km: float) -> LineString | None:
    """Step cell-to-cell down a D8 flow-direction array from (lon, lat) for L_km.

    ``fdir`` is a 2-D array of D8 codes; ``window_transform`` is its affine
    (lon/lat) transform. Returns an EPSG:4326 LineString (exact origin first),
    truncated to exactly ``L_km`` of geodesic length, or None if the origin cell
    is outside the array or has no downstream path. Pure geometry — no file I/O —
    so it is directly unit-testable with a synthetic raster.
    """
    if fdir.size == 0:
        return None

    wt = window_transform
    inv = ~wt
    col0, row0 = inv * (lon, lat)
    row, col = int(row0), int(col0)
    nrows, ncols = fdir.shape
    if not (0 <= row < nrows and 0 <= col < ncols):
        return None

    def cell_lonlat(r: int, c: int) -> tuple[float, float]:
        x, y = wt * (c + 0.5, r + 0.5)
        return x, y

    # Prepend the exact origin, then the origin cell centre.
    path: list[tuple[float, float]] = [(lon, lat)]
    cx, cy = cell_lonlat(row, col)
    if (cx, cy) != (lon, lat):
        path.append((cx, cy))
    cum = _GEOD.inv(path[0][0], path[0][1], path[-1][0], path[-1][1])[2] / 1000.0

    for _ in range(_MAX_STEPS):
        d = int(fdir[row, col])
        step = _D8.get(d)
        if step is None:
            break  # river mouth / ocean / depression: path ends before L
        r2, c2 = row + step[0], col + step[1]
        if not (0 <= r2 < nrows and 0 <= c2 < ncols):
            break  # window edge (should not happen given sizing) — stop safely
        lon1, lat1 = path[-1]
        lon2, lat2 = cell_lonlat(r2, c2)
        seg = _GEOD.inv(lon1, lat1, lon2, lat2)[2] / 1000.0
        if cum + seg >= L_km:
            # Truncate the final step so total length is exactly L_km.
            frac = (L_km - cum) / seg if seg > 0 else 0.0
            path.append((lon1 + frac * (lon2 - lon1), lat1 + frac * (lat2 - lat1)))
            cum = L_km
            break
        cum += seg
        path.append((lon2, lat2))
        row, col = r2, c2

    if len(path) < 2:
        return None
    return LineString(path)


def build_flow_path_corridor(
    lon: float,
    lat: float,
    L_km: float,
    width_m: float,
    source: str = "merit",
    config: DelineatorConfig | None = None,
) -> "shapely.geometry.base.BaseGeometry | None":
    """Trace the D8 flow path for L_km and buffer it by width_m.

    Returns a Polygon/MultiPolygon in EPSG:4326, or None if no path is found.

    The buffer is computed in a per-event UTM CRS (metrically accurate width, no
    latitude inflation) with a round cap, so the corridor is width_m wide
    perpendicular to the flow and follows the L_km-long flow path with rounded
    ends (a half-disk of radius width_m past each endpoint).
    """
    line = trace_flow_path(lon, lat, L_km, source=source, config=config)
    if line is None:
        return None
    return _buffer_line(line, width_m)


def _buffer_line(line: LineString, width_m: float):
    """Buffer an EPSG:4326 line by width_m in per-event UTM with a round cap.

    Metrically accurate width (no Web-Mercator latitude inflation); the round cap
    gives clean, natural corridor ends (a half-disk of radius width_m past each
    endpoint). Returns an EPSG:4326 geometry, or None if empty. Pure geometry —
    directly unit-testable.
    """
    line_gs = gpd.GeoSeries([line], crs=_OUT_CRS)
    utm_crs = line_gs.estimate_utm_crs()
    buffered = (
        line_gs.to_crs(utm_crs)
        .buffer(width_m, cap_style="round")
        .to_crs(_OUT_CRS)
    )
    geom = buffered.iloc[0]
    return geom if not geom.is_empty else None
