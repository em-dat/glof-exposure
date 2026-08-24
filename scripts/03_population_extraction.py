"""CLI: compute exposed population for corridor and baseline zones.

Accepts one or more corridor GeoJSONs (e.g. the HydroSHEDS and MERIT sets) and,
optionally, the 50 km circular baseline, and writes a single combined population
CSV. Rows are distinguished by the ``method`` column carried in each corridor file.
"""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio
from rasterio.mask import mask as rio_mask

from glofs_exposure.config import CFG, get_path
from glofs_exposure.population_extraction import circular_buffer, compute_population
from glofs_exposure.qgis_export import create_event_project, write_fgb

_CLIP_MARGIN_DEG = CFG.get("routing", {}).get("clip_margin_deg", 0.5)

# Per-method per-event FlatGeobuf filename for QGIS inspection.
_METHOD_FGB = {
    "corridor (MERIT-Hydro)": "merit_corridors_pop.fgb",
    "corridor (HydroSHEDS v1)": "hydro_corridors_pop.fgb",
}


def _clip_raster_to_event(corridors: gpd.GeoDataFrame, pop_raster: Path, out_path: Path) -> None:
    """Clip population raster to the bounding envelope of all corridors for one event."""
    from shapely.geometry import box
    b = corridors.total_bounds  # (minx, miny, maxx, maxy)
    bounds_geom = box(
        b[0] - _CLIP_MARGIN_DEG, b[1] - _CLIP_MARGIN_DEG,
        b[2] + _CLIP_MARGIN_DEG, b[3] + _CLIP_MARGIN_DEG,
    )
    with rasterio.open(pop_raster) as src:
        out_image, out_transform = rio_mask(src, [bounds_geom], crop=True, nodata=src.nodata)
        meta = src.meta.copy()
        meta.update(
            height=out_image.shape[1],
            width=out_image.shape[2],
            transform=out_transform,
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out_path, "w", **meta) as dst:
        dst.write(out_image)


def _process_corridor_file(
    corridors_path: Path, pop_raster: Path, events_dir: Path | None
) -> pd.DataFrame:
    """Compute population for one corridor GeoJSON and write its per-event QGIS layers."""
    corridors = gpd.read_file(corridors_path)
    pop_df = compute_population(corridors, pop_raster)

    if events_dir and not corridors.empty:
        method = corridors["method"].iloc[0]
        per_event_fname = _METHOD_FGB.get(method, "corridors_pop.fgb")
        for event_id, grp in corridors.groupby("event_id"):
            event_dir = events_dir / str(event_id)
            if not event_dir.exists():
                continue

            # Clip raster once per event (skip for MERIT to avoid double-writing
            # when both corridor sets share the same event folder).
            if method != "corridor (MERIT-Hydro)":
                _clip_raster_to_event(grp, pop_raster, event_dir / "population.tif")

            pop_cols = pop_df[pop_df["event_id"] == event_id][
                ["event_id", "L_km", "width_km", "exposed_population", "PTAR_person_years"]
            ]
            merged = grp.merge(pop_cols, on=["event_id", "L_km", "width_km"], how="left")
            write_fgb(merged, event_dir / per_event_fname)

            # regenerate QGIS project so it picks up the new layer
            b = grp.total_bounds
            margin = CFG.get("routing", {}).get("qgis_margin", 0.1)
            create_event_project(
                event_dir, str(event_id),
                (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin),
            )
    return pop_df


def main():
    parser = argparse.ArgumentParser(description="Extract exposed population per zone")
    parser.add_argument(
        "pop_raster",
        type=Path,
        nargs="?",
        default=get_path("population_raster"),
        help=f"GPWv4 population GeoTIFF (default: {get_path('population_raster')})",
    )
    parser.add_argument(
        "events",
        type=Path,
        nargs="?",
        default=get_path("events"),
        help=f"Cleaned events CSV (default: {get_path('events')})",
    )
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        default=get_path("results_dir") / "all_population.csv",
        help=f"Output population CSV (default: {get_path('results_dir') / 'all_population.csv'})",
    )
    parser.add_argument(
        "--corridors",
        type=Path,
        nargs="+",
        help="One or more corridor GeoJSONs (from script 02)",
    )
    parser.add_argument("--baseline", action="store_true", help="Also compute 50 km circular buffer")
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=get_path("events_dir"),
        help=f"Per-event output root (default: {get_path('events_dir')})",
    )
    args = parser.parse_args()

    events = pd.read_csv(args.events)
    results = []

    for corridors_path in args.corridors or []:
        results.append(_process_corridor_file(corridors_path, args.pop_raster, args.events_dir))

    if args.baseline:
        results.append(compute_population(circular_buffer(events), args.pop_raster))

    if not results:
        raise ValueError("Provide at least --corridors or --baseline")

    out = pd.concat(results, ignore_index=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(args.output, index=False)
    print(f"Saved {len(out)} population estimates -> {args.output}")


if __name__ == "__main__":
    main()
