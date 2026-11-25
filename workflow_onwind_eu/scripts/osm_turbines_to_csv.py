# SPDX-License-Identifier: MIT
"""Geofabrik wind-generator extract (osm_turbines_job.sh, GeoJSON sequence) -> the
Overpass CSV layout of data/wind_turbines/<ISO2>.csv.
Usage: osm_turbines_to_csv.py <in.geojsonseq> <out.csv>"""
import json
import sys

import pandas as pd

rows = []
for line in open(sys.argv[1]):
    f = json.loads(line.lstrip("\x1e"))
    p = f["properties"]
    if p.get("power") != "generator":
        continue
    lon, lat = f["geometry"]["coordinates"]
    # osmium exports no OSM id: a synthetic one
    rows.append({"::id": p.get("@id", f.get("id")) or f"x{len(rows)}", "::lat": lat, "::lon": lon,
                 "height": p.get("height"), "rotor:diameter": p.get("rotor:diameter"),
                 "generator:output:electricity": p.get("generator:output:electricity")})
pd.DataFrame(rows).to_csv(sys.argv[2], index=False)
print(len(rows))
