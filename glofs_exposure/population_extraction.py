"""Zonal population sums for exposure estimation."""

from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio
from rasterstats import zonal_stats
from shapely.geometry import mapping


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


def circular_buffer(events: pd.DataFrame, radius_m: float = 50_000.0) -> gpd.GeoDataFrame:
    """Original 50 km circular buffer around each event point. Used as regression baseline."""
    gdf = gpd.GeoDataFrame(
        events, geometry=gpd.points_from_xy(events.longitude, events.latitude), crs="EPSG:4326"
    )
    projected = gdf.to_crs("EPSG:3857")
    projected["geometry"] = projected.geometry.buffer(radius_m)
    result = projected.to_crs("EPSG:4326").copy()
    result["method"] = "circular_50km"
    result["L_km"] = 50.0
    return result[["event_id", "L_km", "method", "geometry"]]
