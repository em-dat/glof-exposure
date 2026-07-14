"""Download the HydroSHEDS v1 DIR 3 arc-second flow-direction grids.

Fetches the continental tiles needed for the HydroSHEDS ("H") corridor method and
unzips them into ``data/hydrosheds_dir/``. The MERIT-Hydro ("M") flow-direction
tiles are fetched automatically by the ``delineator`` package on first use, and
GPWv4 must be downloaded separately (see ``data/README.md``).

Continents (default eu, sa, as) cover the Alps, Andes and High-Mountain-Asia
events. HydroSHEDS v1 3s stops at 60 deg N, so Iceland events have no H corridor.

Usage:
    uv run python scripts/download_data.py                 # eu, sa, as
    uv run python scripts/download_data.py --continents eu af na
"""

import argparse
import urllib.request
import zipfile
from pathlib import Path

from glofs_exposure.config import get_path

_BASE = "https://data.hydrosheds.org/file/hydrosheds-v1-dir"
_DEFAULT = ["eu", "sa", "as"]
_ALL = ["af", "as", "au", "eu", "na", "sa", "ar"]


def _download(url: str, dest: Path) -> None:
    print(f"  downloading {url}")
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req) as resp, open(dest, "wb") as f:
        total = int(resp.headers.get("Content-Length", 0))
        read = 0
        while chunk := resp.read(1 << 20):
            f.write(chunk)
            read += len(chunk)
            if total:
                print(f"    {read / 1e6:6.0f} / {total / 1e6:.0f} MB", end="\r", flush=True)
    print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Download HydroSHEDS v1 DIR 3s grids")
    parser.add_argument("--continents", nargs="+", default=_DEFAULT, choices=_ALL,
                        help=f"Continental codes to fetch (default: {' '.join(_DEFAULT)})")
    parser.add_argument("--out", type=Path, default=get_path("hydrosheds_dir"),
                        help=f"Destination directory (default: {get_path('hydrosheds_dir')})")
    parser.add_argument("--keep-zip", action="store_true", help="Keep the .zip after unzipping")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    for c in args.continents:
        tif = args.out / f"{c}_dir_3s.tif"
        if tif.exists():
            print(f"{c}: already present ({tif.name})")
            continue
        zip_path = args.out / f"{c}_dir_3s.zip"
        _download(f"{_BASE}/{c}_dir_3s.zip", zip_path)
        print(f"  unzipping {zip_path.name}")
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(args.out)
        if not args.keep_zip:
            zip_path.unlink()
        print(f"{c}: done")

    print(f"\nHydroSHEDS DIR grids ready in {args.out}")


if __name__ == "__main__":
    main()
