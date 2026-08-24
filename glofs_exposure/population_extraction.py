"""Zonal population sums for exposure estimation."""

from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio
from rasterstats import zonal_stats
from shapely.geometry import mapping

from glofs_exposure.config import CFG


def compute_population(zones: gpd.GeoDataFrame, pop_raster: Path) -> pd.DataFrame:
    """Sum population raster within each zone polygon. Returns DataFrame (no geometry)."""
    with rasterio.open(pop_raster) as src:
        nodata = src.nodata
    stats = zonal_stats(
        [mapping(g) for g in zones.geometry],
        str(pop_raster),
        stats=["sum"],
        nodata=nodata,
        all_touched=False,
    )
    out = zones.drop(columns="geometry").copy()
    out["exposed_population"] = [s["sum"] if s["sum"] is not None else 0.0 for s in stats]
    out["PTAR_person_years"] = out["exposed_population"] * 1.0
    return out


def circular_buffer(events: pd.DataFrame, radius_m: float = None) -> gpd.GeoDataFrame:
    """Original circular buffer around each event point. Used as regression baseline."""
    if radius_m is None:
        radius_m = CFG.get("sensitivity", {}).get("baseline_radius_km", 50.0) * 1000.0

    gdf = gpd.GeoDataFrame(
        events, geometry=gpd.points_from_xy(events.longitude, events.latitude), crs="EPSG:4326"
    )
    projected = gdf.to_crs("EPSG:3857")
    projected["geometry"] = projected.geometry.buffer(radius_m)
    result = projected.to_crs("EPSG:4326").copy()
    radius_km = int(radius_m / 1000.0)
    result["method"] = f"circular ({radius_km} km)"
    result["L_km"] = float(radius_km)
    return result[["event_id", "L_km", "method", "geometry"]]
