# SPDX-License-Identifier: MIT
"""
Sample the exclusion layers of region_potential.py at the existing onshore turbines
(OpenStreetMap, data/wind_turbines/<ISO2>.csv) of one region: GLO-90 slope, distance
to the nearest dwelling cell and residential zone, CORINE class, distance to a main
communication infrastructure (PIC), flood, nature, landscape, airports, radars.
Used to set the slope limit, the setback distances and the conifer corridor from
where turbines actually stand.
Usage: sample_turbines.py --region DEA1 --out results/turbines
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import region_potential as rp  # noqa: E402  (rasterio before geopandas inside)
import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
from scipy import ndimage  # noqa: E402
import pandas as pd  # noqa: E402
import yaml  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(rp.ROOT / "config.yaml"))
    ap.add_argument("--regions", default=str(rp.ROOT / "resources" / "regions.gpkg"))
    ap.add_argument("--region", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    regions = gpd.read_file(a.regions).set_index("region").to_crs(3035)
    geom, iso = regions.loc[a.region, "geometry"], regions.loc[a.region, "country"]
    t = pd.read_csv(rp.ROOT / "data" / "wind_turbines" / f"{iso}.csv")
    t = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t["::lon"], t["::lat"]), crs=4326).to_crs(3035)
    t = t[t.within(geom)]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    if t.empty:
        pd.DataFrame().to_csv(out / f"{a.region}.csv")
        return
    grid = rp.Grid(geom, cfg["res"], cfg["margin_m"])
    L = rp.build_layers(cfg, geom, grid, country=iso)
    tr = grid.transform
    r = ((t.geometry.y - tr.f) / tr.e).astype(int).clip(0, grid.shape[0] - 1).to_numpy()
    c = ((t.geometry.x - tr.c) / tr.a).astype(int).clip(0, grid.shape[1] - 1).to_numpy()
    s = pd.DataFrame({"id": t["::id"].to_numpy(), "region": a.region, "country": iso,
                      "jurisdiction": rp.jurisdiction(a.region)})
    for k, name in [("_slope_pct", "slope_pct"), ("_d_dwelling", "d_dwelling_m"),
                    ("_d_habitat", "d_habitat_m"), ("_clc", "clc"), ("_dist_pic", "d_pic_m"), ("_dist_mainroad", "d_mainroad_m"),
                    ("risk", "flood"), ("_pa_nature", "nature_pa"), ("natura", "natura"),
                    ("_landscape", "landscape"), ("aviation", "aviation"), ("radar", "radar"), ("_cf", "cf_gwa"),
                    ("_military", "military")]:
        s[name] = np.asarray(L[k])[r, c]
    # largest residential built-up surface (m2 per cell, economic zones excluded, as the
    # dwelling proxy) within 500 m: calibration of settlements.dwelling_min_m2
    # (scripts/dwelling_threshold.py)
    rad = int(round(500 / grid.res))
    resid = np.where(L["_econ"], 0, L["_resid"])
    # calibration of the settlement cluster size and of the airport radius
    lab, n = ndimage.label(L["habitat_zone"])
    ha = np.bincount(lab.ravel()) * grid.res ** 2 / 1e4
    for x in [1, 2, 3, 5, 10, 20]:
        big = (ha >= x)[lab] & (lab > 0)
        s[f"d_settl_{x}ha_m"] = grid.dist(big)[r, c]
    from scipy.spatial import cKDTree
    axy = L["_airports_xy"]
    s["d_airport_m"] = cKDTree(axy).query(np.c_[t.geometry.x, t.geometry.y])[0] if len(axy) else np.inf
    nxy = L["_navaids_xy"]
    s["d_navaid_m"] = cKDTree(nxy).query(np.c_[t.geometry.x, t.geometry.y])[0] if len(nxy) else np.inf
    tn = cfg["variants"]["national"].get("dwelling_min_m2")
    if ("reg", tn) in L["_d_dwelling_by_t"]:
        s["d_dwelling_reg_m"] = L["_d_dwelling_by_t"][("reg", tn)][r, c]
        s["reg_cover"] = L["_reg_cover"][r, c]
    if tn:
        s["d_dwelling_nat_m"] = L["_d_dwelling_by_t"][tn][r, c]
    s["max_resid_500m"] = ndimage.maximum_filter(resid, footprint=rp.disk(rad))[r, c]
    for k in ["height", "rotor:diameter"]:
        if k in t:
            s[k] = pd.to_numeric(t[k], errors="coerce").to_numpy()
    s.to_csv(out / f"{a.region}.csv", index=False)


if __name__ == "__main__":
    main()
