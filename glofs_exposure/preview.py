"""Render a static PNG preview per GLOF event — a quick-review companion to the .qgs project.

One map per event: an OpenTopoMap basemap kept fully visible, the GPWv4 population
clipped to the flow-path corridor envelope (so *exposed* cells stand out while the
terrain shows through everywhere else), the corridor outlines drawn as contours only
(colour = flow-path length L, line style = flow-direction product), and the GLOF origin.

Everything is plotted in Web Mercator (EPSG:3857) so the raster XYZ basemap tiles align
without reprojection. The renderer reads whatever layers already exist in an event folder,
so it works for Iceland events that have only the MERIT corridors (no HydroSHEDS above
60°N) and for uninhabited corridors that contain no population.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.mask import mask as rio_mask
from rasterio.transform import array_bounds
from rasterio.warp import Resampling, calculate_default_transform, reproject

import matplotlib

matplotlib.use("Agg")  # headless: no display needed
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patheffects as pe  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from glofs_exposure import basemap as bm  # noqa: E402

_MERC = "EPSG:3857"

# Flow-path length L (km) -> outline colour. Ordered blue -> amber -> crimson.
_L_COLORS = {50.0: "#1f6fe0", 75.0: "#ff9500", 100.0: "#d1002a"}

# Buffer width (km) shown as the corridor outline. Both widths trace the same path;
# the wider envelope is the maximal spatial footprint, so it alone keeps the map legible.
_PREVIEW_WIDTH_KM = 2.0

# (display name, per-event FlatGeobuf, matplotlib line style). MERIT is global;
# HydroSHEDS stops at 60°N so Iceland events carry only the MERIT file.
_METHODS = [
    ("MERIT-Hydro", "merit_corridors_pop.fgb", "-"),
    ("HydroSHEDS", "hydro_corridors_pop.fgb", "--"),
]

_WHITE_HALO = [pe.withStroke(linewidth=3.4, foreground="white", alpha=0.85)]

# Padding around the corridor envelope, as a fraction of its span, before fetching tiles.
_VIEW_PAD = 0.06


def _load_methods(event_dir: Path) -> list[tuple[str, gpd.GeoDataFrame, str]]:
    """Return (name, corridors_in_merc, linestyle) for each corridor file present."""
    out = []
    for name, fname, ls in _METHODS:
        path = event_dir / fname
        if path.exists():
            gdf = gpd.read_file(path)
            if not gdf.empty:
                out.append((name, gdf.to_crs(_MERC), ls))
    return out


def _corridor_envelope_lonlat(event_dir: Path, methods):
    """Union (in lon/lat) of the widest corridor across methods — for clipping the raster."""
    from shapely import union_all

    geoms = []
    for name, fname, _ in _METHODS:
        path = event_dir / fname
        if not path.exists():
            continue
        g = gpd.read_file(path)  # native OGC:CRS84 (lon/lat)
        g = g[g["width_km"] == _PREVIEW_WIDTH_KM]
        if not g.empty:
            geoms.append(g.geometry.union_all())
    geoms = [g for g in geoms if g is not None and not g.is_empty]
    return union_all(geoms) if geoms else None


def _population_in_merc(pop_raster: Path, clip_geom):
    """Clip the population raster to clip_geom and reproject to Web Mercator.

    Returns (array_with_nan, extent_merc) or None if the corridor holds no people.
    """
    if clip_geom is None:
        return None
    with rasterio.open(pop_raster) as src:
        masked, transform = rio_mask(src, [clip_geom], crop=True, nodata=np.nan, filled=True)
        src_crs = src.crs
    pop = masked[0].astype("float32")
    pop = np.where(pop > 0, pop, np.nan)
    if not np.isfinite(pop).any():
        return None  # uninhabited corridor (e.g. event 17, Karakoram)

    h, w = pop.shape
    left, bottom, right, top = array_bounds(h, w, transform)
    dst_transform, dw, dh = calculate_default_transform(
        src_crs, _MERC, w, h, left, bottom, right, top
    )
    dst = np.full((dh, dw), np.nan, dtype="float32")
    reproject(
        pop, dst,
        src_transform=transform, src_crs=src_crs,
        dst_transform=dst_transform, dst_crs=_MERC,
        src_nodata=np.nan, dst_nodata=np.nan,
        resampling=Resampling.nearest,
    )
    l, b, r, t = array_bounds(dh, dw, dst_transform)
    return dst, (l, r, b, t)


def render_event_preview(
    event_dir: Path,
    out_path: Path,
    *,
    dpi: int = 110,
    basemap: bool = True,
    cache_dir: Path | None = None,
) -> bool:
    """Render event_dir into a single PNG at out_path.

    Returns True on success, False if the event dir lacks the layers needed to draw a map.
    """
    event_dir = Path(event_dir)
    origin_path = event_dir / "origin.fgb"
    if not origin_path.exists():
        warnings.warn(f"{event_dir.name}: no origin.fgb — skipping preview")
        return False

    methods = _load_methods(event_dir)
    if not methods:
        warnings.warn(f"{event_dir.name}: no corridor layers — skipping preview")
        return False

    origin_ll = gpd.read_file(origin_path)
    origin = origin_ll.to_crs(_MERC)

    # View window = corridor envelope (all methods, widest buffer) + padding.
    view = gpd.GeoSeries(
        [g[g["width_km"] == _PREVIEW_WIDTH_KM].geometry.union_all() for _, g, _ in methods],
        crs=_MERC,
    ).total_bounds
    xmin, ymin, xmax, ymax = view
    padx, pady = (xmax - xmin) * _VIEW_PAD, (ymax - ymin) * _VIEW_PAD
    pad = max(padx, pady, 1000.0)
    xmin, xmax, ymin, ymax = xmin - pad, xmax + pad, ymin - pad, ymax + pad

    fig, ax = plt.subplots(figsize=(9, 9))
    attribution = None

    # Basemap (bottom). Fetched in lon/lat bounds, drawn in Web Mercator.
    if basemap:
        west, south = bm.merc_x_to_lon(xmin), bm.merc_y_to_lat(ymin)
        east, north = bm.merc_x_to_lon(xmax), bm.merc_y_to_lat(ymax)
        try:
            fetched = bm.fetch_basemap(west, south, east, north, cache_dir=cache_dir)
        except Exception as exc:  # noqa: BLE001 — never let the basemap abort a render
            fetched = None
            warnings.warn(f"{event_dir.name}: basemap failed ({exc})")
        if fetched is not None:
            img, extent, attribution = fetched
            ax.imshow(img, extent=extent, origin="upper", zorder=1, interpolation="bilinear")

    # Population (clipped to corridor envelope) above the basemap.
    mappable = None
    pop_raster = event_dir / "population.tif"
    if pop_raster.exists():
        pop = _population_in_merc(pop_raster, _corridor_envelope_lonlat(event_dir, methods))
        if pop is not None:
            arr, extent = pop
            vmax = float(np.nanmax(arr))
            vmin = max(0.1, float(np.nanmin(arr)))
            if vmax <= vmin:
                vmax = vmin * 10.0
            mappable = ax.imshow(
                arr, extent=extent, origin="upper", cmap="viridis",
                norm=LogNorm(vmin=vmin, vmax=vmax), alpha=0.9, zorder=4,
            )

    # Corridor outlines: colour by L, line style by flow-direction product, contour only.
    for _name, gdf, ls in methods:
        for _, row in gdf[gdf["width_km"] == _PREVIEW_WIDTH_KM].iterrows():
            color = _L_COLORS.get(float(row["L_km"]), "0.2")
            for part in getattr(row.geometry, "geoms", [row.geometry]):
                ax.plot(
                    *part.exterior.xy, color=color, linestyle=ls, linewidth=2.2,
                    zorder=5, path_effects=_WHITE_HALO,
                )

    # GLOF origin marker.
    ax.scatter(
        origin.geometry.x, origin.geometry.y, marker="*", s=340, c="#ffe000",
        edgecolor="black", linewidth=1.3, zorder=6, path_effects=_WHITE_HALO,
    )

    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_aspect("equal")  # EPSG:3857 is conformal — metres both axes
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{bm.merc_x_to_lon(v):.2f}°"))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{bm.merc_y_to_lat(v):.2f}°"))
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.tick_params(labelsize=8)

    if mappable is not None:
        cbar = fig.colorbar(mappable, ax=ax, shrink=0.6, pad=0.02)
        cbar.set_label("Population count / cell (GPWv4, exposed)")

    _add_legend(ax, methods)
    _add_title(ax, origin_ll.iloc[0])
    if attribution:
        ax.text(
            0.005, 0.005, attribution, transform=ax.transAxes, fontsize=6,
            va="bottom", ha="left", color="0.15",
            bbox=dict(facecolor="white", alpha=0.6, edgecolor="none", pad=1.0), zorder=8,
        )

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return True


def _add_legend(ax, methods) -> None:
    handles = [Line2D([0], [0], color=c, lw=2.6) for c in _L_COLORS.values()]
    labels = [f"L = {int(k)} km" for k in _L_COLORS]
    handles += [Line2D([0], [0], color="0.3", lw=2.0, ls=ls) for _, _, ls in methods]
    labels += [name for name, _, _ in methods]
    handles.append(
        Line2D([0], [0], marker="*", color="none", markerfacecolor="#ffe000",
               markeredgecolor="black", markersize=15)
    )
    labels.append("GLOF origin")
    leg = ax.legend(
        handles, labels, loc="upper right", fontsize=8, framealpha=0.92,
        title=f"Flow-path corridor ({int(_PREVIEW_WIDTH_KM)} km buffer)",
    )
    leg.get_title().set_fontsize(8)
    leg.set_zorder(10)


def _add_title(ax, row) -> None:
    head = f"GLOF #{int(row['event_id']):03d}"
    place = []
    for key in ("country", "year", "region"):
        val = row.get(key)
        if val is not None and str(val).strip() and str(val).lower() != "nan":
            place.append(str(int(val)) if key == "year" else str(val))
    deaths = row.get("deaths")
    tail = ""
    if deaths is not None and str(deaths).lower() != "nan":
        tail = f" · {int(deaths)} deaths"
    title = head + (f" — {' '.join(place)}" if place else "") + tail
    ax.set_title(title, fontsize=12, fontweight="bold")
