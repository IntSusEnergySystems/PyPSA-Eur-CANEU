# SPDX-License-Identifier: MIT
"""
NUTS2 regions of the study countries (dissolved from PyPSA-Eur's nuts3_shapes,
NUTS 2021 / GB ITL 2021), plus the Walloon Region (NUTS1 BE3) as the
calibration region "BE3".

Usage: python -I build_regions.py --nuts3 <nuts3_shapes.geojson> --config ../config.yaml
"""

import argparse
from pathlib import Path

import geopandas as gpd
import yaml

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--nuts3", required=True)
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    n3 = gpd.read_file(a.nuts3)
    n3 = n3[n3["country"].isin(cfg["countries"])].to_crs(3035)
    n3["level2"] = n3["level2"].fillna(n3["index"].str[:4])
    n2 = n3.dissolve(by="level2", aggfunc={"country": "first"}).reset_index()
    n2 = n2.rename(columns={"level2": "region"})[["region", "country", "geometry"]]
    wal = n3[n3["level1"] == "BE3"].dissolve(aggfunc={"country": "first"})
    wal["region"] = "BE3"
    regions = gpd.GeoDataFrame(
        gpd.pd.concat([n2, wal[["region", "country", "geometry"]]], ignore_index=True), crs=3035)
    regions["area_km2"] = (regions.area / 1e6).round(1)
    out = ROOT / "resources" / "regions.gpkg"
    out.parent.mkdir(exist_ok=True)
    regions.to_file(out, driver="GPKG")
    print(regions.groupby("country").agg(n=("region", "size"), area=("area_km2", "sum")))
    print(regions[regions.region == "BE3"][["region", "area_km2"]])
