# GLOF Exposure Calculation

Hydrologically-informed population exposure for Glacial Lake Outburst Floods (GLOFs).

This repository computes, for each GLOF event, the population living **downstream**
of the outburst origin within a flood **corridor** — a fixed-length flow path
buffered to a fixed width — and compares it against the naïve 50 km circular
buffer used in earlier meta-analyses. It supports a sensitivity analysis over the
flow-path length *L*, the corridor half-width *w*, and the flow-direction data
source.

## Scope

This is the **exposure-calculation** component only. It replaces an arbitrary
circular buffer with a corridor that follows the actual downstream flow path,
addressing the reviewer concern that a circle around the source is not a
hydrologically meaningful exposure unit.

Two corridor variants are produced and compared; they use the **same algorithm**
and differ only in the flow-direction raster:

| | source | resolution | coverage |
|---|---|---|---|
| **H** | HydroSHEDS v1 DIR | 3 arc-sec (~90 m) | land, up to 60°N |
| **M** | MERIT-Hydro flow direction | 3 arc-sec (~90 m) | global |

Because HydroSHEDS v1 3s stops at 60°N, the four Iceland events (~64°N) have an
**M** corridor only.

## Configuration

The pipeline behavior is controlled by `config.yaml` in the project root. This file
centralizes all constants, including:
- **Sensitivity grid** — target lengths *L* and widths *w*.
- **Data paths** — locations for the events table, gridded inputs, and results.
- **Routing parameters** — max steps and spatial margins.

Edit `config.yaml` to change these parameters without modifying the code.

## Repository structure

```
glof_exposure_clean/
  README.md
  LICENSE                    # MIT
  pyproject.toml             # project metadata + dependencies (uv)
  uv.lock                    # pinned dependency lockfile (uv)
  config.yaml                # centralized pipeline configuration
  glofs_exposure/            # importable library
    config.py                # configuration loader
    flow_routing.py          # D8 flow-path trace + per-event UTM round-cap buffer  (THE corridor method)
    population_extraction.py  # GPWv4 zonal population sums + 50 km circular baseline
    sensitivity_analysis.py   # mortality-incidence + region × method × (L,w) pivot
    qgis_export.py           # per-event QGIS project + FlatGeobuf writers (visualization)
    basemap.py               # XYZ tile fetch/mosaic (OpenTopoMap) with on-disk cache
    preview.py               # per-event static PNG map (visualization)
  scripts/                   # ordered CLI entry points
    01_prepare_events.py      # per-event QGIS folders from events.csv (visualization)
    02_build_corridors.py     # D8 corridors, --source {hydrosheds|merit}
    03_population_extraction.py
    04_sensitivity_analysis.py
    05_compare_original.py    # % change vs the 50 km circular baseline
    06_render_previews.py     # per-event PNG previews -> results/previews/ (visualization)
    download_data.py          # fetch HydroSHEDS DIR 3s tiles
  tests/                     # pytest suite (synthetic fixtures, no heavy data needed)
  data/                      # origin.xlsx + events.csv (tracked) + gridded inputs (git-ignored; see data/README.md)
    origin.xlsx              #   tracked source of truth; events.csv is derived from it
    events.csv               #   pipeline input (the single table every script runs on)
  results/                   # canonical outputs (all currently tracked; see Outputs section)
    corridors.geojson        #   H (HydroSHEDS-D8) corridor polygons, all L×w
    flow_corridors.geojson   #   M (MERIT-Hydro-D8) corridor polygons, all L×w
    all_population.csv        #   exposed population + PTAR per event × method × L × w
    full_results.csv         #   per-event exposure + mortality incidence
    sensitivity_table.csv     #   median mortality-incidence pivot
    comparison.csv           #   % change vs the 50 km circular baseline
    events/                  #   per-event QGIS project + FlatGeobuf layers + clipped population.tif
    previews/                #   per-event PNG maps (glof_NNN.png)
  population_exposure_table.md  # H-vs-M exposure summary table (generated ad hoc, not by the pipeline)
```

> The importable package is named `glofs_exposure` (with an *s*); the repository
> folder is `glof_exposure_clean`.

## Corridor delineation method

For each event with a validated origin coordinate `(lon, lat)`:

1. **Trace.** Starting at the origin cell of the D8 flow-direction raster, step
   cell-to-cell down the flow pointer (ESRI D8 encoding: 1=E, 2=SE, 4=S, …, 128=NE),
   accumulating the true geodesic distance between cell centres. The trace stops
   when the accumulated length first reaches the target *L*, at which point the
   **final step is truncated so the path is exactly *L* km long**; or earlier if
   it reaches a river mouth / ocean / inland sink. The path **starts exactly at
   the origin** and follows the routed grid path across terrain — no snapping to a
   mapped channel.
2. **Buffer.** The traced centreline is buffered by the half-width *w* in a
   **per-event UTM CRS** with a **round cap**. UTM gives a metrically correct
   ground width (unlike a Web-Mercator buffer, which shrinks by cos(latitude) and
   under-counts, worst near the poles). The round cap gives clean, natural
   corridor ends — a half-disc of radius *w* past each endpoint.

This D8 raster trace is our own implementation. Note that the `delineator`
package (used only to locate MERIT basins and fetch MERIT flow-direction tiles)
provides *upstream* watershed delineation, not downstream tracing.

**Sensitivity grid** — six corridor configurations per event:

| *L* (km) | *w* (km) |
|:---:|:---:|
| 50 | 1, 2 |
| 75 | 1, 2 |
| 100 | 1, 2 |

## Population extraction and mortality incidence

Population is the zonal sum of **GPWv4 v4.11 Population Count (2020, 30 arc-sec)**
within each corridor polygon (and within the 50 km circular baseline, buffered in
EPSG:3857 to reproduce the original approach faithfully). PTAR (person-time at risk,
person-years) equals the exposed count for a one-year exposure window.

Mortality incidence is deaths per 1,000 person-years:

```
I = (deaths / PTAR) × 1000
```

The sensitivity table reports the **median** incidence per region × method × (L, w).

## Data requirements

Only `data/events.csv` is tracked. The gridded inputs are large and fetched
separately (see [`data/README.md`](data/README.md)):

- **HydroSHEDS DIR 3s** (H): `uv run python scripts/download_data.py`
- **MERIT-Hydro flowdir** (M): auto-downloaded by `delineator` on first use
- **GPWv4** population raster: manual download from NASA SEDAC

## Installation

Uses [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync
```

## Running the pipeline

Most scripts default their paths from `config.yaml`, so the bare commands below
work as-is; pass explicit paths to override.

```bash
# 1. Per-event QGIS folders (optional — map inspection only)
uv run python scripts/01_prepare_events.py

# 2. Corridors — run once per flow-direction source
uv run python scripts/02_build_corridors.py --source hydrosheds data/events.csv results/corridors.geojson
uv run python scripts/02_build_corridors.py --source merit      data/events.csv results/flow_corridors.geojson

# 3. Population exposure for both corridor sets + the 50 km baseline, into one CSV
uv run python scripts/03_population_extraction.py \
    --corridors results/corridors.geojson results/flow_corridors.geojson --baseline

# 4. Sensitivity table
uv run python scripts/04_sensitivity_analysis.py

# 5. Compare against the 50 km circular baseline
uv run python scripts/05_compare_original.py

# 6. Per-event PNG previews (optional — quick visual review; needs internet for tiles)
uv run python scripts/06_render_previews.py
```

### Previews

`scripts/06_render_previews.py` writes one `results/previews/glof_NNN.png` per event —
a quick flip-through companion to the `.qgs` projects. Each map layers, over an
OpenTopoMap terrain basemap: the GPWv4 population **clipped to the corridor envelope**
(so exposed cells stand out while the terrain stays visible), the corridor **outlines
only** (colour = *L*, solid = MERIT-Hydro, dashed = HydroSHEDS, at the 2 km buffer), and
the GLOF origin, with a legend and colour bar. Tiles are cached under `data/tile_cache/`,
so re-runs are fast. Use `--events 1 2 3` to render a subset and `--no-basemap` offline.

`GLOF_HYDROSHEDS_DIR` overrides the default HydroSHEDS tile location
(`data/hydrosheds_dir/`) if the grids live elsewhere.

## Outputs (`results/`)

| file | contents |
|---|---|
| `corridors.geojson` | H (HydroSHEDS-D8) corridor polygons, all L×w |
| `flow_corridors.geojson` | M (MERIT-Hydro-D8) corridor polygons, all L×w |
| `all_population.csv` | exposed population + PTAR per event × method × L × w (H, M, baseline) |
| `full_results.csv` | per-event exposure + mortality incidence, all methods |
| `sensitivity_table.csv` | median mortality incidence, region × method × (L, w) |
| `comparison.csv` | % change vs the 50 km circular baseline |
| `events/glof_NNN/` | per-event QGIS project (`.qgs`), FlatGeobuf corridor/origin layers, clipped `population.tif` |
| `previews/glof_NNN.png` | per-event PNG map (from `06_render_previews.py`) |

The per-event `results/events/` folders and `results/previews/` PNGs are
regenerated by scripts 01/02/06. They are **currently committed to git** (they
are not covered by `.gitignore`), so treat them as versioned artifacts unless you
choose to ignore them.

### The `method` column

`all_population.csv`, `full_results.csv`, `comparison.csv`, and `sensitivity_table.csv`
all carry a `method` column with three possible values:

| value | meaning |
|---|---|
| `corridor (HydroSHEDS v1)` | flow-path corridor traced on **H** (HydroSHEDS v1 DIR) |
| `corridor (MERIT-Hydro)` | flow-path corridor traced on **M** (MERIT-Hydro flow direction) |
| `circular (50 km)` | the original 50 km circular baseline (not DEM-derived — a plain buffer around the origin point) |

The two `corridor (...)` values are the **same delineation algorithm**; they differ
only in which flow-direction raster drives the trace, so comparing them isolates
the DEM/flow-direction source. `full_results.csv` also carries the event's
`country` and `region` columns (from `data/events.csv`).

## Tests

```bash
uv run pytest
```

The suite uses synthetic in-memory rasters, so it runs offline without the heavy
datasets.

## Data sources & citation

- **MERIT-Hydro** — Yamazaki, D. et al. (2019). *A high-accuracy map of global
  terrain elevations and flow directions.* Geophysical Research Letters, 46,
  5844–5853.
- **HydroSHEDS** — Lehner, B., Grill, G. (2013). *Global river hydrography and
  network routing.* Hydrological Processes, 27(15), 2171–2186.
- **GPWv4** — CIESIN, Columbia University (2018). *Gridded Population of the
  World, Version 4 (GPWv4): Population Count, Revision 11.* NASA SEDAC.
- Supporting libraries: `delineator`, `rasterio`, `rasterstats`, `geopandas`,
  `shapely`, `pyproj`.

## License

MIT — see [LICENSE](LICENSE).
