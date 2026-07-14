"""Fetch and mosaic XYZ raster tiles (e.g. OpenTopoMap) into a Web-Mercator image.

Written against the stdlib (urllib) rather than contextily: contextily's default
user-agent gets throttled by OpenTopoMap and its retry back-off then stalls each
call for tens of seconds. Fetching directly with a polite User-Agent plus a small
on-disk cache keeps a 44-event batch fast and repeatable.
"""

from __future__ import annotations

import math
import time
import urllib.request
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image

# Half the Web-Mercator (EPSG:3857) world extent, in metres.
MERC_MAX = 20037508.342789244
_TILE_PX = 256
_USER_AGENT = "glof-exposure-preview/1.0 (research; contact damien.delforge@adscian.be)"

# name -> (URL template, attribution). {s} subdomain is resolved to "a".
PROVIDERS = {
    "OpenTopoMap": (
        "https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
        "© OpenTopoMap (CC-BY-SA) · © OpenStreetMap contributors",
    ),
}


def lonlat_to_merc(lon: float, lat: float) -> tuple[float, float]:
    x = lon * MERC_MAX / 180.0
    lat = max(min(lat, 85.06), -85.06)
    y = math.log(math.tan((90.0 + lat) * math.pi / 360.0)) / (math.pi / 180.0)
    return x, y * MERC_MAX / 180.0


def merc_x_to_lon(x: float) -> float:
    return x / MERC_MAX * 180.0


def merc_y_to_lat(y: float) -> float:
    return math.degrees(2.0 * math.atan(math.exp(y / MERC_MAX * math.pi)) - math.pi / 2.0)


def _deg2num(lon: float, lat: float, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    xt = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(max(min(lat, 85.06), -85.06))
    yt = (1.0 - math.asinh(math.tan(lat_r)) / math.pi) / 2.0 * n
    return xt, yt


def _num_to_merc_x(x: float, z: int) -> float:
    return -MERC_MAX + x * (2.0 * MERC_MAX / 2.0 ** z)


def _num_to_merc_y(y: float, z: int) -> float:
    return MERC_MAX - y * (2.0 * MERC_MAX / 2.0 ** z)


def pick_zoom(west: float, south: float, east: float, north: float, max_tiles: int = 5) -> int:
    """Largest zoom whose longer side spans <= max_tiles tiles (clamped to 4..15)."""
    for z in range(15, 3, -1):
        x0, _ = _deg2num(west, north, z)
        x1, _ = _deg2num(east, north, z)
        _, y0 = _deg2num(west, north, z)
        _, y1 = _deg2num(west, south, z)
        if max(abs(x1 - x0), abs(y1 - y0)) <= max_tiles:
            return z
    return 4


def _fetch_tile(url: str, cache_path: Path | None, retries: int = 3) -> Image.Image | None:
    if cache_path and cache_path.exists():
        try:
            return Image.open(cache_path).convert("RGB")
        except Exception:  # noqa: BLE001 — corrupt cache entry, refetch
            pass
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            data = urllib.request.urlopen(req, timeout=10).read()
            if cache_path:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                cache_path.write_bytes(data)
            return Image.open(BytesIO(data)).convert("RGB")
        except Exception:  # noqa: BLE001 — transient network / throttle
            if attempt < retries - 1:
                time.sleep(0.6 * (attempt + 1))
    return None


def fetch_basemap(
    west: float, south: float, east: float, north: float,
    *, provider: str = "OpenTopoMap", zoom: int | None = None,
    cache_dir: Path | None = None,
) -> tuple[np.ndarray, tuple[float, float, float, float], str] | None:
    """Return (RGB uint8 image, extent_merc=(xmin,xmax,ymin,ymax), attribution).

    extent is in EPSG:3857 metres, ready for ``ax.imshow(..., extent=...)`` on a
    Web-Mercator axis. Returns None if not a single tile could be retrieved.
    """
    url_template, attribution = PROVIDERS[provider]
    if zoom is None:
        zoom = pick_zoom(west, south, east, north)

    x0 = int(math.floor(_deg2num(west, north, zoom)[0]))
    x1 = int(math.floor(_deg2num(east, north, zoom)[0]))
    y0 = int(math.floor(_deg2num(west, north, zoom)[1]))
    y1 = int(math.floor(_deg2num(west, south, zoom)[1]))
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))

    ncols, nrows = x1 - x0 + 1, y1 - y0 + 1
    mosaic = Image.new("RGB", (ncols * _TILE_PX, nrows * _TILE_PX), (233, 233, 227))
    got = 0
    for xi in range(x0, x1 + 1):
        for yi in range(y0, y1 + 1):
            url = url_template.format(s="a", z=zoom, x=xi, y=yi)
            cache_path = cache_dir / provider / str(zoom) / str(xi) / f"{yi}.png" if cache_dir else None
            tile = _fetch_tile(url, cache_path)
            if tile is not None:
                mosaic.paste(tile, ((xi - x0) * _TILE_PX, (yi - y0) * _TILE_PX))
                got += 1
    if got == 0:
        return None

    extent = (
        _num_to_merc_x(x0, zoom), _num_to_merc_x(x1 + 1, zoom),
        _num_to_merc_y(y1 + 1, zoom), _num_to_merc_y(y0, zoom),
    )
    return np.asarray(mosaic), extent, attribution
