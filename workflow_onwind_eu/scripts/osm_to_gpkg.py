# SPDX-License-Identifier: MIT
"""
Merge the filtered OSM GeoJSON sequences (resources/osm/*.geojsonseq) into
resources/osm_lines.gpkg (EPSG:3035), one layer per class:

roads      highway motorway..secondary (+ links); setback 1.5 x D/2
pic_roads  the road part of the Walloon PIC (CoDT R.II.21-1) as pypsa-wal's
           retrieve_osm_infrastructure.py defines it: motorways, one-way trunks, and
           one-way primary/secondary with maxspeed >= 70 (dual carriageways)
railways   railway=rail, excluding usage=tourism and service sidings/yards; 50 m
railways_hs  the same with highspeed=yes; 190 m
waterways  navigable: canals, and rivers tagged with a CEMT class or ship/boat=yes
hv_lines   power=line (transmission and sub-transmission)

Usage: python -I osm_to_gpkg.py   (from workflow_onwind_eu/)
"""

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
from shapely.geometry import shape

KEEP = ["highway", "railway", "waterway", "power", "oneway", "maxspeed", "usage", "service",
        "CEMT", "ship", "boat", "voltage", "highspeed"]


def speed(v):
    try:
        return float(str(v).split(";")[0].replace("km/h", "").strip())
    except ValueError:
        return float("nan")


rows, geoms = [], []
for f in sorted(Path("resources/osm").glob("*.geojsonseq")):
    with open(f) as fh:
        for line in fh:
            line = line.strip().lstrip("\x1e")
            if not line:
                continue
            feat = json.loads(line)
            p = feat.get("properties", {})
            rows.append({k: p.get(k) for k in KEEP})
            geoms.append(shape(feat["geometry"]))
    print(f.name, len(rows))

g = gpd.GeoDataFrame(pd.DataFrame(rows), geometry=geoms, crs=4326).to_crs(3035)
hw = g["highway"].fillna("")
oneway = g["oneway"] == "yes"
dual = oneway & (g["maxspeed"].map(speed) >= 70)
rail = (g["railway"] == "rail") & (g["usage"] != "tourism") & ~g["service"].isin(
    ["siding", "yard", "spur", "crossover"])
layers = {
    "roads": g[hw.str.match(r"^(motorway|trunk|primary|secondary)(_link)?$")],
    "pic_roads": g[(hw == "motorway") | ((hw == "trunk") & oneway)
                   | (hw.isin(["primary", "secondary"]) & dual)],
    "railways": g[rail],
    "railways_hs": g[rail & (g["highspeed"] == "yes")],
    "waterways": g[(g["waterway"] == "canal")
                   | ((g["waterway"] == "river")
                      & (g["CEMT"].notna() | g["ship"].eq("yes") | g["boat"].eq("yes")))],
    "hv_lines": g[g["power"] == "line"],
}
out = Path("resources/osm_lines.gpkg")
out.unlink(missing_ok=True)
for name, df in layers.items():
    df[["highway", "railway", "waterway", "power", "voltage", "geometry"]].to_file(
        out, layer=name, driver="GPKG")
    print(name, len(df), round(df.length.sum() / 1e3), "km")
