# SPDX-License-Identifier: MIT
"""Military and defence areas excluded from onshore wind (sources.military in config.yaml)
-> resources/military.gpkg (EPSG:3035; columns source, kind), plus a check table: share
of the large existing turbines of each country inside each source / kind
(resources/military_check.csv).

  OpenStreetMap  resources/military/<key>.geojsonseq (scripts/cluster/osm_dwellings_job.sh:
                 landuse=military / military=* polygons of each Geofabrik extract); kept:
                 landuse=military, or military in config military.osm_kinds. Member ways
                 of military relations come without either tag and are dropped (the
                 relation itself is kept).
  Sweden         Forsvarsmakten "Riksintressen och paverkansomraden 2026" (shapefiles in
                 data/military/SE/unzipped/shp): the layers in config military.se_layers.

Usage: prepare_military.py [--check-only]"""
import argparse
import glob
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely
import yaml
from pyproj import Transformer
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]


def osm_areas(kinds):
    tr = Transformer.from_crs(4326, 3035, always_xy=True)
    rows, geoms = [], []
    for f in sorted(glob.glob(str(ROOT / "resources" / "military" / "*.geojsonseq"))):
        key = Path(f).name.split(".")[0]
        for line in open(f, "rb"):
            line = line.lstrip(b"\x1e").strip()
            if not line:
                continue
            j = json.loads(line)
            p = j["properties"]
            if p.get("landuse") != "military" and not p.get("military"):
                continue   # member way of a military relation (the relation is kept)
            kind = p.get("military") or "military"   # "military": landuse=military alone
            if kind not in kinds:
                continue   # e.g. bunker, abandoned
            geoms.append(shape(j["geometry"]))
            rows.append({"source": "OSM", "kind": kind, "extract": key})
    g = gpd.GeoDataFrame(rows, geometry=geoms, crs=4326)
    g["geometry"] = shapely.transform(g.geometry.values, lambda c: np.c_[tr.transform(c[:, 0], c[:, 1])])
    g = g.set_crs(3035, allow_override=True)
    # neighbouring Geofabrik extracts overlap at the borders: drop exact duplicates
    g = g[~g.geometry.to_wkb().duplicated()]
    return g


def se_areas(layers):
    out = []
    for name in layers:
        g = gpd.read_file(ROOT / "data" / "military" / "SE" / "unzipped" / "shp" / f"{name}.shp").to_crs(3035)
        out.append(gpd.GeoDataFrame({"source": "SE-FM2026", "kind": name, "extract": "SE"},
                                    index=range(len(g)), geometry=g.geometry.values, crs=3035))
    return pd.concat(out, ignore_index=True)


def check(m):
    """Share of the large existing turbines (height >= 100 m or rotor >= 80 m) inside."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    from prepare_dwellings import large_turbines
    rows = []
    for f in sorted(glob.glob(str(ROOT / "data" / "wind_turbines" / "*.csv"))):
        iso = Path(f).stem
        xy = large_turbines(iso)
        if not len(xy):
            continue
        pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(xy[:, 0], xy[:, 1]), crs=3035)
        j = gpd.sjoin(pts, m[["source", "kind", "geometry"]], predicate="within")
        r = {"iso": iso, "turbines": len(xy), "any%": 100 * j.index.nunique() / len(xy)}
        for (s, k), gg in j.groupby(["source", "kind"]):
            r[f"{s}:{k}"] = 100 * gg.index.nunique() / len(xy)
        rows.append(r)
    t = pd.DataFrame(rows).fillna(0).set_index("iso")
    t = t.loc[:, (t.sum() > 0) | t.columns.isin(["turbines", "any%"])]
    t.round(2).to_csv(ROOT / "resources" / "military_check.csv")
    print(t.round(1).to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))["military"]
    path = ROOT / "resources" / "military.gpkg"
    if not a.check_only:
        m = pd.concat([osm_areas(set(cfg["osm_kinds"])), se_areas(cfg["se_layers"])], ignore_index=True)
        m["geometry"] = m.geometry.make_valid()
        m = m[m.geometry.geom_type.isin(["Polygon", "MultiPolygon", "GeometryCollection"])]
        m.to_file(path, layer="areas", driver="GPKG")
        a_km2 = m.groupby(["source", "kind"]).geometry.apply(lambda s: s.area.sum() / 1e6)
        print(f"{len(m)} areas -> {path}\n{a_km2.round(0).to_string()}")
    check(gpd.read_file(path, layer="areas"))


if __name__ == "__main__":
    main()
