# Data

Only `origin.xlsx` and `events.csv` are tracked in git. The gridded datasets
below are large and must be downloaded separately; they are git-ignored.

## `origin.xlsx` (tracked, source of truth)

The authoritative event catalogue with full provenance: the same fields as
`events.csv` plus `origin_placement`, `area_comment`, `other_limitations`,
`top_source_url_1/2`, and a `status` column tracking per-event review state.
`events.csv` is derived from it — take the nine pipeline columns and coerce
`deaths` to an integer (leading number where a note is appended).

## `events.csv` (tracked, pipeline input)

Cleaned GLOF event catalogue — the single input every script runs on. One row
per event, already in the pipeline's column schema (no further transformation):

| column | meaning |
|---|---|
| `event_id` | integer identifier (matches per-event folders under `results/events/`) |
| `latitude`, `longitude` | validated GLOF origin coordinates (WGS84) |
| `region` | region used for grouping in the sensitivity/comparison tables |
| `deaths` | reported death toll (numerator of mortality incidence) |
| `year` | event year |
| `country`, `glof_origin`, `impacted_area` | metadata shown as QGIS map labels (not used in any calculation) |

## Gridded datasets (download separately)

### HydroSHEDS v1 DIR 3 arc-second — method **H**
Run `uv run python scripts/download_data.py` to fetch the `eu`, `sa`, `as`
continental tiles (~3 GB zipped) into `data/hydrosheds_dir/`. Source:
<https://www.hydrosheds.org/hydrosheds-core-downloads>. Coverage stops at 60°N,
so events above it (Iceland) have no H corridor.

### MERIT-Hydro flow direction — method **M**
Fetched automatically by the `delineator` package on first use (per Pfafstetter
basin, `flowdir{basin}.tif`) and cached under the OS app-data directory. No
manual step required. Source: <http://hydro.iis.u-tokyo.ac.jp/~yamazaki/MERIT_Hydro/>.

### GPWv4 population count — exposure raster
Gridded Population of the World v4.11, "Population Count", 2020, 30 arc-second.
Download the GeoTIFF from
<https://sedac.ciesin.columbia.edu/data/set/gpw-v4-population-count-rev11>
(NASA SEDAC / Earthdata login) and place it at:

```
data/gpw-v4-population-count-rev11_2020_30_sec_tif/gpw_v4_population_count_rev11_2020_30_sec.tif
```
