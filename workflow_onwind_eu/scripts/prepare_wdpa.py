# SPDX-License-Identifier: MIT
"""
Nationally designated protected areas (the CDDA content) from WDPA/WD-OECM
(UNEP-WCMC and IUCN, Protected Planet, November 2026), stand-in for the EEA
CDDA whose server was unreachable on 2026-11-23.

Kept: polygons with DESIG_TYPE == "National" (Natura 2000 sites are "Regional" and
come from PyPSA-Eur's Natura raster; international designations are left out as
in CDDA), STATUS designated/inscribed/established, not marine (REALM != Marine).
Written to resources/wdpa_national.gpkg (EPSG:3035) with IUCN_CAT, DESIG_ENG, ISO3.
WDPA terms: no redistribution; cite UNEP-WCMC and IUCN (2026), Protected Planet,
November 2026.

Usage: python -I prepare_wdpa.py [ISO3 ...] [--append]   (from workflow_onwind_eu/)
"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

# optional arguments: ISO3 codes to process, and --append (add them to the existing gpkg)
append = "--append" in sys.argv
isos = [a for a in sys.argv[1:] if not a.startswith("--")] or ["*"]
parts = []
for shp in sorted(p for i in isos for p in Path("data/wdpa").glob(f"{i}/unzipped/part_*/*-polygons.shp")):
    g = gpd.read_file(shp, columns=["ISO3", "DESIG_ENG", "DESIG_TYPE", "IUCN_CAT", "STATUS", "REALM", "SITE_TYPE"])
    parts.append(g)
    print(shp.parent.parent.parent.name, shp.parent.name, len(g))
g = pd.concat(parts, ignore_index=True)
print(g.groupby(["DESIG_TYPE", "SITE_TYPE", "STATUS"]).size())
keep = (g["DESIG_TYPE"] == "National") & g["STATUS"].isin(["Designated", "Inscribed", "Established"]) \
    & (g["REALM"] != "Marine")
g = gpd.GeoDataFrame(g[keep], crs=parts[0].crs).to_crs(3035)
g["geometry"] = g.geometry.make_valid()
out = Path("resources/wdpa_national.gpkg")
if not append:
    out.unlink(missing_ok=True)
g[["ISO3", "DESIG_ENG", "IUCN_CAT", "geometry"]].to_file(out, driver="GPKG", mode="a" if append else "w")
print(g.groupby(["ISO3", "IUCN_CAT"]).size().unstack(fill_value=0).to_string())
g["km2"] = g.area / 1e6
print(g.groupby(["ISO3", "IUCN_CAT"])["km2"].sum().unstack(fill_value=0).round(0).to_string())
