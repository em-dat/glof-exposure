"""CLI: compute exposed population for corridor and baseline zones."""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
import rasterio
from rasterio.mask import mask as rio_mask

from glofs_exposure.population_extraction import circular_buffer, compute_population
from glofs_exposure.qgis_export import create_event_project, write_fgb


_CLIP_MARGIN_DEG = 0.5  # ~55 km buffer so the largest corridors don't clip edge pixels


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


def main():
    parser = argparse.ArgumentParser(description="Extract exposed population per zone")
    parser.add_argument("pop_raster", type=Path, help="GPWv4 population GeoTIFF")
    parser.add_argument("events", type=Path, help="Processed events CSV")
    parser.add_argument("output", type=Path, help="Output population CSV")
    parser.add_argument("--corridors", type=Path, help="Corridor polygons GeoJSON (from script 02)")
    parser.add_argument("--baseline", action="store_true", help="Also compute 50 km circular buffer")
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=None,
        help="Per-event output root (e.g. data/processed/events); updates event.gpkg corridors layer",
    )
    args = parser.parse_args()

    events = pd.read_csv(args.events)
    results = []

    if args.corridors:
        corridors = gpd.read_file(args.corridors)
        results.append(compute_population(corridors, args.pop_raster))

        if args.events_dir:
            pop_df = results[-1]
            method = corridors["method"].iloc[0] if not corridors.empty else "corridor"
            per_event_fname = (
                "merit_corridors_pop.fgb" if method == "flow_corridor"
                else "hydro_corridors_pop.fgb"
            )
            for event_id, grp in corridors.groupby("event_id"):
                event_dir = args.events_dir / str(event_id)
                if not event_dir.exists():
                    continue

                # clip raster (only for HydroRIVERS corridors — avoids double-writing)
                if method != "flow_corridor":
                    _clip_raster_to_event(grp, args.pop_raster, event_dir / "population.tif")

                pop_cols = pop_df[pop_df["event_id"] == event_id][
                    ["event_id", "L_km", "width_km", "exposed_population", "PTAR_person_years"]
                ]
                merged = grp.merge(pop_cols, on=["event_id", "L_km", "width_km"], how="left")
                write_fgb(merged, event_dir / per_event_fname)

                # regenerate QGIS project so it picks up the new layer
                b = grp.total_bounds
                margin = 0.1
                create_event_project(
                    event_dir, str(event_id),
                    (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin),
                )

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
