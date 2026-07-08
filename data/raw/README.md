# Raw data

Only `events.csv` (the pipeline input) is tracked in git. The gridded datasets
below are large and must be downloaded separately; they are git-ignored.

## `events.csv` (tracked)

GLOF event catalogue used as the pipeline input to `scripts/01_prepare_events.py`.
Key columns:

| column | meaning |
|---|---|
| `event_id` | integer identifier (matches `data_v2` IDs and per-event folders) |
| `country`, `year`, `region` | event metadata |
| `deaths_missing` | reported death toll (→ `deaths`) |
| `lat_source`, `lon_source` | validated GLOF origin coordinates (→ `latitude`, `longitude`) |
| `glof_origin`, `impacted_area` | free-text provenance notes |
| `data_xlsx_lat`, `data_xlsx_lon` | previous database coordinates (for the `d origin` provenance column) |

## Gridded datasets (download separately)

### HydroSHEDS v1 DIR 3 arc-second — method **H**
Run `uv run python scripts/download_data.py` to fetch the `eu`, `sa`, `as`
continental tiles (~3 GB zipped) into `data/raw/hydrosheds_dir/`. Source:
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
data/raw/gpw-v4-population-count-rev11_2020_30_sec_tif/gpw_v4_population_count_rev11_2020_30_sec.tif
```
