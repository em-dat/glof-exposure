"""Create per-event folders (origin point + QGIS project) for map inspection.

Reads the cleaned events table (``data/events.csv``) and writes one folder per
event under ``results/events/<event_id>/`` containing the origin point as a
FlatGeobuf and a QGIS project. Later pipeline steps drop their corridor and
population layers into these same folders.

This step is visualization only — pass ``--no-qgis`` to skip it. The events CSV
is already clean (see ``data/README.md`` for its columns); this script does not
transform it.
"""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from glofs_exposure.config import CFG, get_path
from glofs_exposure.qgis_export import create_event_project, write_fgb

_REQUIRED = ["event_id", "latitude", "longitude", "region", "deaths", "year"]


def load_events(src: Path) -> pd.DataFrame:
    """Read the cleaned events CSV and validate the required columns are present."""
    df = pd.read_csv(src)
    missing = set(_REQUIRED) - set(df.columns)
    if missing:
        raise ValueError(f"events CSV missing required columns: {missing}")
    return df


def _create_event_folders(events: pd.DataFrame, events_dir: Path) -> None:
    """Create a per-event folder with an origin FlatGeobuf + QGIS project."""
    for _, row in events.iterrows():
        event_dir = events_dir / str(row["event_id"])
        event_dir.mkdir(parents=True, exist_ok=True)

        # Write event point as FlatGeobuf (avoids SQLite lock issues on Google Drive)
        gdf = gpd.GeoDataFrame(
            [row[["event_id", "country", "year", "region", "deaths",
                  "glof_origin", "impacted_area"]].to_dict()],
            geometry=[Point(row["longitude"], row["latitude"])],
            crs="EPSG:4326",
        )
        write_fgb(gdf, event_dir / "origin.fgb")

        # QGIS project with a margin around the event point
        margin = CFG.get("routing", {}).get("qgis_initial_bbox_margin", 1.0)
        bbox = (
            row["longitude"] - margin,
            row["latitude"] - margin,
            row["longitude"] + margin,
            row["latitude"] + margin,
        )
        create_event_project(event_dir, row["event_id"], bbox)


def main():
    parser = argparse.ArgumentParser(description="Create per-event QGIS folders from the events CSV")
    parser.add_argument(
        "events",
        type=Path,
        nargs="?",
        default=get_path("events"),
        help=f"Cleaned events CSV (default: {get_path('events')})",
    )
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=get_path("events_dir"),
        help=f"Root dir for per-event QGIS projects (default: {get_path('events_dir')})",
    )
    parser.add_argument(
        "--no-qgis",
        action="store_true",
        help="Skip per-event QGIS project creation (nothing to do without it)",
    )
    parser.add_argument(
        "--only-ids",
        type=str,
        default=None,
        help="Comma-separated event_ids to create QGIS folders for (others skipped)",
    )
    args = parser.parse_args()

    df = load_events(args.events)
    print(f"Loaded {len(df)} events from {args.events}")

    if args.no_qgis:
        return

    if args.only_ids is not None:
        ids = set(int(x) for x in args.only_ids.split(","))
        df = df[df["event_id"].isin(ids)]
    _create_event_folders(df, args.events_dir)
    print(f"Created {len(df)} per-event QGIS projects in {args.events_dir}")


if __name__ == "__main__":
    main()
