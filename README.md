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

## Repository structure

```
glof_exposure_clean/
  glofs_exposure/            # importable library
    flow_routing.py          # D8 flow-path trace + per-event UTM flat-cap buffer  (THE method)
    population_extraction.py  # GPWv4 zonal population sums + 50 km circular baseline
    sensitivity_analysis.py   # mortality-incidence + region × method × (L,w) pivot
    qgis_export.py           # per-event QGIS project + FlatGeobuf writers (visualization)
  scripts/                   # ordered CLI entry points
    01_prepare_events.py      # raw events CSV -> clean events + per-event folders
    02_corridor_hydrosheds.py # H corridors  (source="hydrosheds")
    03_corridor_merit.py      # M corridors  (source="merit")
    04_population_extraction.py
    05_sensitivity_analysis.py
    06_compare_original.py    # % change vs the 50 km circular baseline
    download_data.py          # fetch HydroSHEDS DIR 3s tiles
  tests/                     # pytest suite (synthetic fixtures, no heavy data needed)
  data/
    raw/                     # inputs; only events.csv is tracked (see data/raw/README.md)
    processed/               # pipeline scratch + per-event QGIS projects (git-ignored)
  results/                   # committed canonical outputs (see below)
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
   **per-event UTM CRS** with a **flat cap**. UTM gives a metrically correct
   ground width (unlike a Web-Mercator buffer, which shrinks by cos(latitude) and
   under-counts, worst near the poles); the flat cap keeps the corridor exactly
   *w* wide perpendicular to the flow and exactly *L* long, with no round end-caps
   that would extend it to *L + 2w*.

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
EPSG:3857 to reproduce the original method faithfully). PTAR (person-time at risk,
person-years) equals the exposed count for a one-year exposure window.

Mortality incidence is deaths per 1,000 person-years:

```
I = (deaths / PTAR) × 1000
```

The sensitivity table reports the **median** incidence per region × method × (L, w).

## Data requirements

Only `data/raw/events.csv` is tracked. The gridded inputs are large and fetched
separately (see [`data/raw/README.md`](data/raw/README.md)):

- **HydroSHEDS DIR 3s** (method H): `uv run python scripts/download_data.py`
- **MERIT-Hydro flowdir** (method M): auto-downloaded by `delineator` on first use
- **GPWv4** population raster: manual download from NASA SEDAC

## Installation

Uses [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync
```

## Running the pipeline

```bash
# 1. Clean the events table + create per-event folders
uv run python scripts/01_prepare_events.py data/raw/events.csv data/processed/events.csv

# 2. HydroSHEDS-D8 corridors (H)
uv run python scripts/02_corridor_hydrosheds.py data/processed/events.csv results/corridors.geojson

# 3. MERIT-Hydro-D8 corridors (M)
uv run python scripts/03_corridor_merit.py data/processed/events.csv results/flow_corridors.geojson

# 4. Population exposure for each set
POP=data/raw/gpw-v4-population-count-rev11_2020_30_sec_tif/gpw_v4_population_count_rev11_2020_30_sec.tif
uv run python scripts/04_population_extraction.py "$POP" data/processed/events.csv results/population.csv \
    --corridors results/corridors.geojson --baseline
uv run python scripts/04_population_extraction.py "$POP" data/processed/events.csv results/flow_population.csv \
    --corridors results/flow_corridors.geojson

# 5. Sensitivity table (combine both methods' population CSVs first)
uv run python scripts/05_sensitivity_analysis.py results/all_population.csv data/processed/events.csv results/

# 6. Compare against the 50 km circular baseline
uv run python scripts/06_compare_original.py results/full_results.csv results/comparison.csv
```

`GLOF_HYDROSHEDS_DIR` overrides the default HydroSHEDS tile location
(`data/raw/hydrosheds_dir/`) if the grids live elsewhere.

## Outputs (`results/`)

| file | contents |
|---|---|
| `corridors.geojson` | H (HydroSHEDS-D8) corridor polygons, all L×w |
| `flow_corridors.geojson` | M (MERIT-Hydro-D8) corridor polygons, all L×w |
| `population.csv`, `flow_population.csv` | exposed population + PTAR per event × L × w (H, M) |
| `sensitivity_table.csv` | median mortality incidence, region × method × (L, w) |
| `full_results.csv` | per-event exposure + incidence, all methods |
| `comparison.csv` | % change vs the 50 km circular baseline |
| `population_exposure_table.md` | headline per-event H-vs-M exposure table |

Per-event QGIS projects (`glof_NNN.qgs`) and FlatGeobuf layers are written under
`data/processed/events/` for map inspection (regenerated by the scripts; not
tracked in git).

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
