"""Shared fixtures for GLOF exposure tests."""

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds


@pytest.fixture
def mock_pop_raster(tmp_path):
    """5×5 population raster with value 100 in every cell."""
    pop = np.full((5, 5), 100.0, dtype=np.float32)
    path = tmp_path / "pop.tif"
    transform = from_bounds(west=0, south=0, east=0.05, north=0.05, width=5, height=5)
    with rasterio.open(
        path, "w", driver="GTiff", height=5, width=5, count=1,
        dtype=np.float32, crs="EPSG:4326", transform=transform, nodata=-9999,
    ) as dst:
        dst.write(pop, 1)
    return path
