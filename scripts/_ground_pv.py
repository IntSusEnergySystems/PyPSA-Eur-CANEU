# SPDX-License-Identifier: MIT
"""
Ground-mounted PV land rules (docs/energy.md, "Ground-mounted PV potential"), shared by
``determine_availability_matrix.py`` (per-node potentials of ``solar`` and
``solar-hsat`` when ``patex.enable``), ``build_ground_pv_masks.py`` and
``update_ground_pv_potential.py`` (national totals, cross-check).

Potential of a piece of land [MW] =

- farmland (CORINE 12-20 outside Natura 2000, WDPA and HNV farmland): area x national
  share (``farmland_share`` of ``data/ground_pv_potential.csv``) x ``FARM_DENSITY``;
- brownfield and corridors (CORINE 3, 4, 7-9 outside Natura 2000 and WDPA, slope <=
  ``MAX_SLOPE``): area x ``OTHER_SHARE`` x ``OTHER_DENSITY``.
"""

import logging

import numpy as np
import pandas as pd
import xarray as xr

logger = logging.getLogger(__name__)

FARMLAND_ALL = list(range(12, 23))  # CORINE agricultural areas
FARMLAND = list(range(12, 21))  # without 21 (natural vegetation) and 22 (agro-forestry)
FARM_DENSITY = 100.0  # MW/km² of fenced site (1 ha/MW, UBA, new German plants)
DEFAULT_SHARE = 0.01  # countries without a rule in ``FARMLAND_RULES``
#: Brownfield and transport corridors: CORINE 3 industrial or commercial units, 4 road
#: and rail networks and associated land, 7 mineral extraction, 8 dump sites,
#: 9 construction sites; 10 % of the land at 80 MW/km² (Tröndle et al. 2019).
BROWNFIELD_CORRIDORS = [3, 4, 7, 8, 9]
OTHER_SHARE = 0.10
OTHER_DENSITY = 80.0  # MW/km²
MAX_SLOPE = 10.0  # degrees
WDPA_STATUS = ["Designated", "Inscribed", "Established"]


def filter_wdpa(wdpa, landscape: bool = True):
    """Designated, non-marine protected areas (polygons; WDPA, not OECMs).
    ``landscape=False`` drops landscape designations (IUCN V: landscape protection
    areas, regional nature parks, UK national parks and AONBs; biosphere-reserve
    transition areas): lived-in farmland protected for scenery, not biodiversity."""
    wdpa = wdpa[wdpa.geom_type.isin(["Polygon", "MultiPolygon"])]
    if "STATUS" in wdpa:
        wdpa = wdpa[wdpa["STATUS"].isin(WDPA_STATUS)]
    if "REALM" in wdpa:  # WDPA since 2025
        wdpa = wdpa[wdpa["REALM"] != "Marine"]
    elif "MARINE" in wdpa:  # older releases: 0 terrestrial, 1 coastal, 2 marine
        wdpa = wdpa[wdpa["MARINE"].astype(str) != "2"]
    if "PA_DEF" in wdpa:  # country extracts hold WD-OECM sites too (PA_DEF 0)
        wdpa = wdpa[wdpa["PA_DEF"].astype(str) == "1"]
    if not landscape:
        desig = wdpa.get("DESIG_ENG", pd.Series("", index=wdpa.index)).astype(str)
        wdpa = wdpa[(wdpa.get("IUCN_CAT") != "V")
                    & ~desig.str.contains("transition", case=False)]
    return wdpa


def slope_degrees(z: np.ndarray, transform) -> np.ndarray:
    """Slope [degrees] of a lon/lat elevation grid (sea clipped at 0 m): central
    differences, x spacing scaled by cos(latitude)."""
    z = np.clip(z.astype("float64"), 0, None)
    lat = transform.f + transform.e * (np.arange(z.shape[0]) + 0.5)
    dy = 111320.0 * abs(transform.e)
    dx = 111320.0 * transform.a * np.cos(np.radians(lat))[:, None]
    gy, gx = np.gradient(z)
    return np.degrees(np.arctan(np.hypot(gx / dx, gy / dy))).astype("float32")


def farmland_shares(
    region_country: pd.Series, potential: pd.DataFrame
) -> pd.Series:
    """Farmland share per region from ``farmland_share`` of the national potential
    table; countries missing from it get ``DEFAULT_SHARE`` (logged)."""
    shares = potential.set_index("country")["farmland_share"].astype(float)
    missing = sorted(set(region_country) - set(shares.index))
    if missing:
        logger.warning(
            f"ground PV: no farmland share for {missing}, default {DEFAULT_SHARE:.1%}"
        )
    return region_country.map(shares).fillna(DEFAULT_SHARE)


def ground_pv_availability(
    farm: xr.DataArray, brown: xr.DataArray, shares: pd.Series,
    capacity_per_sqkm: float,
) -> xr.DataArray:
    """Availability (bus, y, x) such that ``capacity_per_sqkm`` x availability x cell
    area is the ground-PV potential of the cell: eligible farmland share ``farm`` x
    national share x ``FARM_DENSITY`` + eligible brownfield share ``brown`` x
    ``OTHER_SHARE`` x ``OTHER_DENSITY``, divided by ``capacity_per_sqkm`` (that of
    ``solar``: ``solar-hsat`` takes the same land and its own density). Can exceed 1
    (brownfield at 8 MW/km² > 5.1)."""
    share = xr.DataArray(shares.reindex(farm.indexes["bus"]).values, dims="bus",
                         coords={"bus": farm.indexes["bus"]})
    if share.isnull().any():
        raise ValueError("ground PV: regions without a farmland share")
    mw_per_sqkm = farm * share * FARM_DENSITY + brown * OTHER_SHARE * OTHER_DENSITY
    return mw_per_sqkm / capacity_per_sqkm
