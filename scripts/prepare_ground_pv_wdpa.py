# SPDX-License-Identifier: MIT
"""
WDPA input of the ground-PV exclusions (``build_ground_pv_masks``), run by hand once:

    python scripts/prepare_ground_pv_wdpa.py <WDPA source> [...] \
        [--out data/ground_pv/wdpa_designated.gpkg]

A source is a WDPA file (any OGR format, e.g. ``WDPA_Nov2026_Public.gdb``) or a
directory searched for country extracts ``**/*-polygons.shp`` (Protected Planet country
downloads ``WDPA_WDOECM_<release>_Public_<ISO3>_shp.zip``, unpacked; e.g.
``workflow_onwind_eu/data/wdpa``). Kept: polygons with status Designated, Inscribed or
Established, not marine, protected areas only (no OECMs); every designation type
(national, Natura 2000, international). Written in EPSG:3035 with ``ISO3``,
``DESIG_ENG``, ``IUCN_CAT``. WDPA terms: no redistribution (``data/`` is not
tracked); cite UNEP-WCMC and IUCN, Protected Planet, with the release month.
"""

import argparse
import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from scripts._ground_pv import filter_wdpa  # noqa: E402

COLUMNS = ["ISO3", "DESIG_ENG", "IUCN_CAT"]


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    p.add_argument("sources", nargs="+", type=Path)
    p.add_argument("--out", type=Path, default=Path("data/ground_pv/wdpa_designated.gpkg"))
    a = p.parse_args()

    files = []
    for src in a.sources:
        files += sorted(src.glob("**/*-polygons.shp")) if src.is_dir() else [src]
    if not files:
        raise SystemExit(f"no WDPA polygons in {a.sources}")
    parts = []
    for f in files:
        g = filter_wdpa(gpd.read_file(f)).to_crs(3035)
        g = g[[c for c in COLUMNS if c in g] + ["geometry"]]
        print(f"{f}: {len(g)} polygons kept")
        parts.append(g)
    wdpa = gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=3035)
    # repaired geometries may be collections: keep their polygon parts only
    wdpa["geometry"] = wdpa.geometry.make_valid()
    wdpa = wdpa.explode(index_parts=False)
    wdpa = wdpa[wdpa.geom_type.isin(["Polygon", "MultiPolygon"])]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    wdpa.to_file(a.out, driver="GPKG")
    print(f"{a.out}: {len(wdpa)} polygons, countries "
          f"{sorted(wdpa['ISO3'].dropna().unique()) if 'ISO3' in wdpa else '?'}")


if __name__ == "__main__":
    main()
