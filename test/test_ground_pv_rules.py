# SPDX-License-Identifier: MIT
"""Ground-PV land rules in atlite (``scripts/_ground_pv.py``, ``build_ground_pv_masks``)."""

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import xarray as xr
from shapely.geometry import box

from scripts._ground_pv import (
    DEFAULT_SHARE,
    FARM_DENSITY,
    OTHER_DENSITY,
    OTHER_SHARE,
    farmland_shares,
    filter_wdpa,
    ground_pv_availability,
)


def _matrix(values):
    values = np.asarray(values, dtype=float)
    return xr.DataArray(values, dims=["bus", "y", "x"],
                        coords={"bus": ["BE0", "DE0"], "y": [0.0], "x": [0.0, 1.0]})


def test_availability_gives_the_potential_per_cell():
    """capacity_per_sqkm x availability = farmland x share x 100 + brownfield x 8 MW/km²."""
    farm = _matrix([[[0.5, 0.0]], [[1.0, 0.2]]])
    brown = _matrix([[[0.1, 1.0]], [[0.0, 0.0]]])
    shares = pd.Series({"BE0": 0.005, "DE0": 0.0083})
    a = ground_pv_availability(farm, brown, shares, capacity_per_sqkm=5.1)
    mw = (a * 5.1).values
    assert mw[0, 0, 0] == pytest.approx(0.5 * 0.005 * FARM_DENSITY
                                        + 0.1 * OTHER_SHARE * OTHER_DENSITY)
    assert mw[0, 0, 1] == pytest.approx(OTHER_SHARE * OTHER_DENSITY)  # 8 MW/km²
    assert mw[1, 0, 1] == pytest.approx(0.2 * 0.0083 * FARM_DENSITY)
    assert a.values.max() > 1  # brownfield at 8 MW/km² over 5.1: allowed


def test_availability_needs_a_share_for_every_region():
    farm = brown = _matrix(np.zeros((2, 1, 2)))
    with pytest.raises(ValueError):
        ground_pv_availability(farm, brown, pd.Series({"BE0": 0.005}), 5.1)


def test_farmland_shares_default_for_missing_countries():
    potential = pd.DataFrame({"country": ["BE", "DE"], "farmland_share": [0.005, 0.0083]})
    country = pd.Series({"BE0": "BE", "DE1": "DE", "AL0": "AL"})
    shares = farmland_shares(country, potential)
    assert shares.to_dict() == {"BE0": 0.005, "DE1": 0.0083, "AL0": DEFAULT_SHARE}


def test_filter_wdpa_keeps_designated_terrestrial_protected_areas():
    g = gpd.GeoDataFrame(
        {
            "STATUS": ["Designated", "Proposed", "Designated", "Designated", "Designated"],
            "REALM": ["Terrestrial", "Terrestrial", "Marine", "Coastal", "Terrestrial"],
            "PA_DEF": ["1", "1", "1", "1", "0"],  # 0: OECM
            "IUCN_CAT": ["V", "II", "II", "II", "II"],
            "DESIG_ENG": ["Landscape area"] + ["x"] * 4,
        },
        geometry=[box(0, 0, 1, 1)] * 5, crs=3035,
    )
    assert filter_wdpa(g).index.tolist() == [0, 3]
    assert filter_wdpa(g, landscape=False).index.tolist() == [3]


def test_wdpa_raster_cell_centres(tmp_path):
    rasterio = pytest.importorskip("rasterio")
    from scripts.build_ground_pv_masks import RES, write_wdpa_raster

    shapes = gpd.GeoSeries([box(4e6, 3e6, 4e6 + 2000, 3e6 + 1000)], crs=3035)
    # covers x in [4e6, 4e6 + 1000): 10 columns of cell centres; 49 m wide: none
    wdpa = gpd.GeoSeries([box(4e6, 3e6, 4e6 + 1000, 3e6 + 1000),
                          box(4e6 + 1500, 3e6, 4e6 + 1549, 3e6 + 1000)], crs=3035)
    path = tmp_path / "wdpa.tif"
    share = write_wdpa_raster(wdpa, shapes, str(path))
    with rasterio.open(path) as r:
        data = r.read(1)
        assert r.res == (RES, RES)
    assert data.shape == (10, 20)
    assert data[:, :10].all() and not data[:, 10:].any()
    assert share == pytest.approx(0.5)
