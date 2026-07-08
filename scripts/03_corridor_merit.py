"""CLI: build MERIT-Hydro D8 flow-path corridors from GLOF events.

Traces the downstream flow path directly on the MERIT-Hydro D8 flow-direction
raster (~90 m) from the origin cell, stopping at exactly L km (or a river
mouth / ocean), then buffers by a fixed width. Unlike the HydroRIVERS method
(script 02, vector reach network) this follows the routed grid path, starts
exactly at the origin, and hits the target length exactly.

Produces a GeoJSON of corridor polygons for
  L_km  ∈ {50, 75, 100} km
  width ∈ {1, 2} km
Method label: "flow_corridor".
"""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd

from glofs_exposure.flow_routing import build_flow_path_corridor
from glofs_exposure.qgis_export import create_event_project, write_fgb

L_KM_VALUES = [50.0, 75.0, 100.0]
WIDTH_M_VALUES = [1000.0, 2000.0]


def main():
    parser = argparse.ArgumentParser(
        description="Build MERIT-Basins flow-path corridors from GLOF events"
    )
    parser.add_argument("events", type=Path, help="Processed events CSV (from script 01)")
    parser.add_argument("output", type=Path, help="Output GeoJSON of corridor polygons")
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=Path("data/processed/events"),
        help="Root dir for per-event FlatGeobuf files for QGIS (default: data/processed/events)",
    )
    parser.add_argument(
        "--no-qgis",
        action="store_true",
        help="Skip per-event FlatGeobuf output",
    )
    args = parser.parse_args()

    events = pd.read_csv(args.events)
    records = []
    n = len(events)

    for i, (_, row) in enumerate(events.iterrows(), start=1):
        lon, lat = row["longitude"], row["latitude"]
        print(f"  [{i}/{n}] event {row['event_id']} ({row.get('region', '?')}) ...", end=" ", flush=True)

        try:
            event_records = []
            for L in L_KM_VALUES:
                for w_m in WIDTH_M_VALUES:
                    geom = build_flow_path_corridor(lon, lat, L, w_m)
                    event_records.append({
                        "event_id": row["event_id"],
                        "L_km": L,
                        "width_km": w_m / 1000.0,
                        "method": "flow_corridor",
                        "geometry": geom,
                    })
            records.extend(event_records)
            print("done")

            if not args.no_qgis:
                event_dir = args.events_dir / str(row["event_id"])
                if event_dir.exists():
                    valid_event = [r for r in event_records if r["geometry"] is not None]
                    if valid_event:
                        event_gdf = gpd.GeoDataFrame(valid_event, crs="EPSG:4326")
                        write_fgb(event_gdf, event_dir / "merit_corridors.fgb")
                        b = event_gdf.total_bounds
                        margin = 0.1
                        create_event_project(
                            event_dir, str(row["event_id"]),
                            (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin),
                        )
        except Exception as e:
            print(f"ERROR: {e}")
            for L in L_KM_VALUES:
                for w_m in WIDTH_M_VALUES:
                    records.append({
                        "event_id": row["event_id"],
                        "L_km": L,
                        "width_km": w_m / 1000.0,
                        "method": "flow_corridor",
                        "geometry": None,
                    })

    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    valid = gdf[gdf.geometry.notna()]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    valid.to_file(args.output, driver="GeoJSON")
    print(f"Built {len(valid)}/{len(records)} flow corridors -> {args.output}")


if __name__ == "__main__":
    main()
