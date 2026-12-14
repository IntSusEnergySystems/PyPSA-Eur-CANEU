# SPDX-License-Identifier: MIT
"""Country files of the ladder page (ladder_page/countries/<CC>_<variant>.png, <CC>.json): the
"why is this land excluded" map, the land funnel and the regions of each country, for the
country view of the page.

Inputs: a results folder of region_potential.py run with --save-reasons on the ladder
variants (<region>_reasons.tif, <region>.json, <region>_<variant>_turbines.csv), the
regions, the existing turbines (data/wind_turbines/<CC>.csv, OpenStreetMap) and the NUTS
2021 names.

<CC>_<variant>.png: one map per ladder variant (VARIANTS), W x H pixels on a grid of ``px`` metres (EPSG:3035, a multiple of the 100 m run grid, chosen
so the longer side has at most MAX_PX pixels). Per display pixel: R = the most frequent
exclusion reason among the excluded 100 m cells (REASONS of region_potential.py; 1 when
every cell is eligible, 0 outside the country), G = eligible share of the country's cells
x 255, B = number of placed turbines (capped at 255).

Usage: country_maps.py --results results/ladder_v13r --out ladder_page/countries
"""
import argparse
import json
from pathlib import Path

import rasterio  # before geopandas (GDAL/PROJ init order)
import geopandas as gpd
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ["ladA_road", "ladA_free", "ladB_road", "ladB_free", "ladC_road", "ladC_free",
            "ladD_road", "ladD_free", "ladE", "ladF"]
MAX_PX = 1400
RES = 100
NUTS_NAMES = ROOT.parent / "data/eu_nuts2021/archive/2021-01-01/ref-nuts-2021-01m.geojson/NUTS_AT_2021.csv"
NUTS_PREFIX = {"GB": "UK", "GR": "EL"}   # NUTS 2021 codes of the regions' GB / GR


def region_name(names, region):
    code = NUTS_PREFIX.get(region[:2], region[:2]) + region[2:]
    return names.get(code, region)


def country(cc, regions, results, out, names):
    reg = regions[regions.country == cc]
    x0, y0, x1, y1 = reg.total_bounds
    px = max(RES, int(np.ceil(max(x1 - x0, y1 - y0) / MAX_PX / RES)) * RES)
    x0, y1 = np.floor(x0 / px) * px, np.ceil(y1 / px) * px
    W, H = int(np.ceil((x1 - x0) / px)), int(np.ceil((y1 - y0) / px))
    img = np.zeros((len(VARIANTS) * H, W, 3), np.uint8)
    reason_km2 = {}
    for k, variant in enumerate(VARIANTS):
        counts = np.zeros((H * W, 16), np.int64)
        for r in reg.region:
            with rasterio.open(results / f"{r}_reasons.tif") as src:
                band = list(src.descriptions).index(variant) + 1
                code = src.read(band)
                t = src.transform
            rows, cols = np.nonzero(code)
            gx = ((t.c + (cols + 0.5) * RES - x0) // px).astype(np.int64)
            gy = ((y1 - (t.f - (rows + 0.5) * RES)) // px).astype(np.int64)
            ok = (gx >= 0) & (gx < W) & (gy >= 0) & (gy < H)
            idx = (gy[ok] * W + gx[ok]) * 16 + code[rows[ok], cols[ok]]
            counts += np.bincount(idx, minlength=H * W * 16).reshape(H * W, 16)
        reason_km2[variant] = {int(c): round(float(n) * RES ** 2 / 1e6, 1)
                               for c, n in enumerate(counts.sum(0)) if n and c}
        n_in = counts[:, 1:].sum(1)
        n_ok = counts[:, 1] + counts[:, 2]
        excl = counts.copy()
        excl[:, :3] = 0
        dom = np.where(excl.sum(1) > 0, excl.argmax(1), np.where(n_in > 0, 1, 0))
        share = np.where(n_in > 0, np.round(255 * n_ok / np.maximum(n_in, 1)), 0)
        tur = np.zeros(H * W, np.int64)
        for r in reg.region:
            f = results / f"{r}_{variant}_turbines.csv"
            if f.exists() and f.stat().st_size > 4:
                xy = pd.read_csv(f).to_numpy()
                gx = ((xy[:, 0] - x0) // px).astype(np.int64)
                gy = ((y1 - xy[:, 1]) // px).astype(np.int64)
                ok = (gx >= 0) & (gx < W) & (gy >= 0) & (gy < H)
                tur += np.bincount(gy[ok] * W + gx[ok], minlength=H * W)
        block = np.stack([dom, share, np.minimum(tur, 255)], axis=1).reshape(H, W, 3)
        img[k * H:(k + 1) * H] = block.astype(np.uint8)
    for k, variant in enumerate(VARIANTS):
        Image.fromarray(img[k * H:(k + 1) * H], "RGB").save(out / f"{cc}_{variant}.png", optimize=True)

    # regions: per variant figures of region_potential.py, outlines in pixel space
    rows = []
    for r, geom, area in zip(reg.region, reg.geometry, reg.area_km2):
        d = json.loads((results / f"{r}.json").read_text())
        g = geom.simplify(px / 2)
        g = gpd.GeoSeries([g]).affine_transform([1 / px, 0, 0, -1 / px, -x0 / px, y1 / px]).iloc[0]
        polys = [g] if g.geom_type == "Polygon" else list(g.geoms)
        rows.append({
            "id": r, "name": region_name(names, r), "area_km2": area,
            "rings": [[[round(x, 1), round(y, 1)] for x, y in p.exterior.coords] for p in polys if p.area > 1],
            "v": {v: {"ladder_km2": d["variants"][v]["ladder_km2"], "rule": d["variants"][v]["rule"],
                      "n_turbines": d["variants"][v]["placement"]["n_turbines"],
                      "n_parks": d["variants"][v]["placement"]["n_parks"],
                      "gross_mw": d["variants"][v]["gross_mw"], "net_mw": d["variants"][v]["net_mw"]}
                  for v in VARIANTS}})

    # existing turbines (OpenStreetMap, any size) inside the country's regions
    existing = []
    f = ROOT / "data" / "wind_turbines" / f"{cc}.csv"
    if f.exists():
        t = pd.read_csv(f)
        pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(t["::lon"], t["::lat"]), crs=4326).to_crs(3035)
        pts = pts[pts.within(reg.union_all())]
        existing = sorted({(int((p.x - x0) // px), int((y1 - p.y) // px)) for p in pts.geometry})
    meta = {"country": cc, "px_m": px, "x0": x0, "y1": y1, "W": W, "H": H, "variants": VARIANTS,
            "area_km2": round(float(reg.area_km2.sum()), 1), "reason_km2": reason_km2,
            "regions": rows, "existing": [c for p in existing for c in p], "n_existing_osm": len(existing)}
    (out / f"{cc}.json").write_text(json.dumps(meta, separators=(",", ":")))
    print(cc, f"px {px} m, {W}x{H},", {v: round(sum(r["v"][v]["net_mw"] for r in rows) / 1e3, 1)
                                       for v in ("ladA_road", "ladD_road", "ladF")}, "GW net")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--countries", nargs="*")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    regions = gpd.read_file(ROOT / "resources" / "regions.gpkg").to_crs(3035)
    regions = regions[regions.region != "BE3"]   # whole-Wallonia calibration region
    names = pd.read_csv(NUTS_NAMES).set_index("NUTS_ID")["NAME_LATN"].to_dict()
    for cc in a.countries or sorted(regions.country.unique()):
        country(cc, regions, Path(a.results), out, names)


if __name__ == "__main__":
    main()
