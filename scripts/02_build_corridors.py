"""CLI: build D8 flow-path corridors from GLOF events (HydroSHEDS or MERIT-Hydro).

Traces the downstream flow path directly on a D8 flow-direction raster from each
event origin, stopping at exactly L km (or a river mouth / ocean), then buffers
by a fixed width in a per-event UTM CRS with a round cap. The algorithm is
identical for both sources; ``--source`` only selects the flow-direction product,
so the H-vs-M comparison isolates the DEM/flow-direction source:

  * ``hydrosheds`` -> HydroSHEDS v1 DIR 3s, method label "corridor (HydroSHEDS v1)".
    Coverage stops at 60 deg N, so events above it (Iceland) yield no corridor.
  * ``merit``      -> MERIT-Hydro flow direction (global), method label "corridor (MERIT-Hydro)".

Produces a GeoJSON of corridor polygons for every (L_km, width_km) in config.yaml
(default L in {50, 75, 100} km, width in {1, 2} km).
"""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd

from glofs_exposure.config import CFG, get_path
from glofs_exposure.flow_routing import build_flow_path_corridor
from glofs_exposure.qgis_export import create_event_project, write_fgb

L_KM_VALUES = CFG.get("sensitivity", {}).get("L_km", [50.0, 75.0, 100.0])
WIDTH_M_VALUES = [w * 1000.0 for w in CFG.get("sensitivity", {}).get("width_km", [1.0, 2.0])]

# Per-source method label and per-event FlatGeobuf filename.
SOURCE_META = {
    "hydrosheds": {"method": "corridor (HydroSHEDS v1)", "fgb": "hydro_corridors.fgb"},
    "merit": {"method": "corridor (MERIT-Hydro)", "fgb": "merit_corridors.fgb"},
}


def main():
    parser = argparse.ArgumentParser(description="Build D8 flow-path corridors from GLOF events")
    parser.add_argument(
        "--source",
        choices=sorted(SOURCE_META),
        default="merit",
        help="Flow-direction product (default: merit)",
    )
    parser.add_argument(
        "events",
        type=Path,
        nargs="?",
        default=get_path("events"),
        help=f"Cleaned events CSV (default: {get_path('events')})",
    )
    parser.add_argument("output", type=Path, help="Output GeoJSON of corridor polygons")
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=get_path("events_dir"),
        help=f"Root dir for per-event FlatGeobuf files for QGIS (default: {get_path('events_dir')})",
    )
    parser.add_argument(
        "--no-qgis",
        action="store_true",
        help="Skip per-event FlatGeobuf output",
    )
    args = parser.parse_args()

    method = SOURCE_META[args.source]["method"]
    fgb_name = SOURCE_META[args.source]["fgb"]

    events = pd.read_csv(args.events)
    records = []
    skipped = 0
    n = len(events)

    for i, (_, row) in enumerate(events.iterrows(), start=1):
        lon, lat = row["longitude"], row["latitude"]
        print(f"  [{i}/{n}] event {row['event_id']} ({row.get('region', '?')}) ...", end=" ", flush=True)

        try:
            event_records = []
            for L in L_KM_VALUES:
                for w_m in WIDTH_M_VALUES:
                    geom = build_flow_path_corridor(lon, lat, L, w_m, source=args.source)
                    event_records.append({
                        "event_id": row["event_id"],
                        "L_km": L,
                        "width_km": w_m / 1000.0,
                        "method": method,
                        "geometry": geom,
                    })

            valid_event = [r for r in event_records if r["geometry"] is not None]
            if not valid_event:
                skipped += 1
                print(f"no {args.source} coverage (skipped)")
                continue

            records.extend(event_records)
            print("done")

            if not args.no_qgis:
                event_dir = args.events_dir / str(row["event_id"])
                if event_dir.exists():
                    event_gdf = gpd.GeoDataFrame(valid_event, crs="EPSG:4326")
                    write_fgb(event_gdf, event_dir / fgb_name)
                    b = event_gdf.total_bounds
                    margin = CFG.get("routing", {}).get("qgis_margin", 0.1)
                    create_event_project(
                        event_dir, str(row["event_id"]),
                        (b[0] - margin, b[1] - margin, b[2] + margin, b[3] + margin),
                    )
        except Exception as e:
            print(f"ERROR: {e}")

    gdf = gpd.GeoDataFrame(records, crs="EPSG:4326")
    valid = gdf[gdf.geometry.notna()]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    valid.to_file(args.output, driver="GeoJSON")
    print(f"Built {len(valid)} {method} corridors ({skipped} events without coverage) -> {args.output}")


if __name__ == "__main__":
    main()
