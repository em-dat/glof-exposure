"""Extract GLOF event coordinates from raw events CSV into a clean pipeline-ready CSV.

Input columns expected (from data/raw/events.csv):
  event_id, lat_source, lon_source, year, region, deaths_missing, ...
Output columns:
  event_id, latitude, longitude, year, region, deaths
"""

import argparse
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from glofs_exposure.qgis_export import create_event_project, write_fgb

_COL_MAP = {
    "lat_source": "latitude",
    "lon_source": "longitude",
    "deaths_missing": "deaths",
}
_KEEP = ["event_id", "country", "year", "region", "deaths", "glof_origin", "impacted_area",
         "latitude", "longitude", "data_xlsx_lat", "data_xlsx_lon"]


def load_events(src: Path) -> pd.DataFrame:
    df = pd.read_csv(src)
    df = df.rename(columns=_COL_MAP)
    missing = set(_KEEP) - set(df.columns)
    if missing:
        raise ValueError(f"Input CSV missing columns after rename: {missing}")
    df = df[_KEEP].dropna(subset=["latitude", "longitude"])
    df["latitude"] = pd.to_numeric(df["latitude"], errors="raise")
    df["longitude"] = pd.to_numeric(df["longitude"], errors="raise")
    df["deaths"] = pd.to_numeric(df["deaths"], errors="coerce").fillna(0)
    return df.reset_index(drop=True)


def _create_event_folders(events: pd.DataFrame, events_dir: Path) -> None:
    """Create per-event GeoPackage + QGIS project for each event."""
    for _, row in events.iterrows():
        event_dir = events_dir / str(row["event_id"])
        event_dir.mkdir(parents=True, exist_ok=True)

        # Write event point as GeoJSON (avoids SQLite lock issues on Google Drive)
        gdf = gpd.GeoDataFrame(
            [row[["event_id", "country", "year", "region", "deaths",
                  "glof_origin", "impacted_area"]].to_dict()],
            geometry=[Point(row["longitude"], row["latitude"])],
            crs="EPSG:4326",
        )
        write_fgb(gdf, event_dir / "origin.fgb")

        # QGIS project with a 1° margin around the event point
        bbox = (
            row["longitude"] - 1.0,
            row["latitude"] - 1.0,
            row["longitude"] + 1.0,
            row["latitude"] + 1.0,
        )
        create_event_project(event_dir, row["event_id"], bbox)


def main():
    parser = argparse.ArgumentParser(description="Prepare GLOF events CSV")
    parser.add_argument(
        "input",
        type=Path,
        nargs="?",
        default=Path("data/raw/events.csv"),
        help="Raw events CSV (default: data/raw/events.csv)",
    )
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        default=Path("data/processed/events.csv"),
        help="Output CSV path (default: data/processed/events.csv)",
    )
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=Path("data/processed/events"),
        help="Root dir for per-event QGIS projects (default: data/processed/events)",
    )
    parser.add_argument(
        "--no-qgis",
        action="store_true",
        help="Skip per-event QGIS project creation",
    )
    parser.add_argument(
        "--only-ids",
        type=str,
        default=None,
        help="Comma-separated event_ids to create QGIS folders for (others skipped)",
    )
    args = parser.parse_args()

    df = load_events(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print(f"Saved {len(df)} events -> {args.output}")

    if not args.no_qgis:
        if args.only_ids is not None:
            ids = set(int(x) for x in args.only_ids.split(","))
            folder_df = df[df["event_id"].isin(ids)]
        else:
            folder_df = df
        _create_event_folders(folder_df, args.events_dir)
        print(f"Created {len(folder_df)} per-event QGIS projects in {args.events_dir}")


if __name__ == "__main__":
    main()
