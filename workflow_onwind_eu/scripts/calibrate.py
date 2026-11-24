# SPDX-License-Identifier: MIT
"""
Calibrate the European proxies on Wallonia (region BE3) against the Walloon
workflow's own results (config wallonia_targets), one family at a time:

dwellings   GHSL residential threshold (m2 per 100 m cell) so that the 400 m
            setback around dwellings inside Wallonia covers the same share of the
            envelope as the ICAR address points (bbox of Wallonia + 650 m: 26.49 %)
habitat     GHSL threshold and closing radius of "residential zones" so that the
            568 m setback (T136 rule, 500 + 136/2) inside Wallonia matches the
            plan-de-secteur habitat-zone setback (10 232 km2)
aviation    radius around OurAirports large/medium airports matching the inner
            DGTA rings (1 267 km2 inside Wallonia)
slope       GLO-90 threshold removing the same share of the S5 land as the 7 %
            threshold on the Walloon 10 m grid (20.6 %)

Prints tables; the chosen values are then written into config.yaml by hand.
Usage: python -I calibrate.py [--stage dwellings habitat aviation slope] [--override ...]
"""

import argparse
import logging
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import ndimage

sys.path.insert(0, str(Path(__file__).parent))
import region_potential as rp  # noqa: E402

import geopandas as gpd  # noqa: E402

ROOT = rp.ROOT

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", nargs="+", default=["dwellings", "habitat", "aviation", "slope"])
    ap.add_argument("--override", nargs="*", default=[])
    ap.add_argument("--variant", default="walloon")
    a = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    cfg = yaml.safe_load(open(ROOT / "config.yaml"))
    for item in a.override:
        rp.set_override(cfg, item)
    tg = cfg["wallonia_targets"]
    regions = gpd.read_file(ROOT / "resources" / "regions.gpkg").set_index("region").to_crs(3035)
    geom = regions.loc["BE3", "geometry"]
    grid = rp.Grid(geom, cfg["res"], cfg["margin_m"] + 2000)
    km2 = grid.res ** 2 / 1e6
    L = rp.build_layers(cfg, geom, grid, a.variant)
    inside = L["inside"]
    resid, econ = L["_resid"], L["_econ"]
    print(f"Wallonia {inside.sum() * km2:.1f} km2 on the grid (target {tg['region_area_km2']})")

    if "dwellings" in a.stage:
        minx, miny, maxx, maxy = geom.bounds
        pad = 400 + 5 * 50
        r0, r1 = (np.array([maxy + pad, miny - pad]) - grid.bounds[3]) / -grid.res
        c0, c1 = (np.array([minx - pad, maxx + pad]) - grid.bounds[0]) / grid.res
        env = (slice(int(r0), int(np.ceil(r1))), slice(int(c0), int(np.ceil(c1))))
        print("\ndwellings: share of envelope covered by the 400 m setback (target 26.49 %)")
        for t in [1, 30, 100, 200, 300, 350, 400, 450, 500, 600, 800]:
            d = (resid >= t) & ~econ & inside
            sh = (grid.dist(d) <= 400)[env].mean()
            print(f"  >= {t:4d} m2: {100 * sh:5.2f} %  ({d.sum()} cells)")

    if "habitat" in a.stage:
        print("\nhabitat zones: 568 m setback inside Wallonia (target 10 232 km2); villages >= 10 ha")
        for t in [300, 500, 750, 1000, 1500, 2000, 3000]:
            for rc in [0, 100, 200, 300]:
                core = resid >= t
                h = ndimage.binary_closing(core, structure=rp.disk(rc / grid.res)) if rc else core
                h = ndimage.binary_fill_holes(h) & inside
                area = ((grid.dist(h) <= 568) & inside).sum() * km2
                lab, n = ndimage.label(h)
                sizes = np.bincount(lab.ravel())[1:] * grid.res ** 2 / 1e4
                print(f"  >= {t:4d} m2, closing {rc:3d} m: setback {area:7.0f} km2, zones "
                      f"{h.sum() * km2:6.0f} km2, villages {int((sizes >= 10).sum()):5d}")

    if "aviation" in a.stage:
        xy = L["_airports_xy"]
        print(f"\naviation: {len(xy)} large/medium airports near the grid (target 1 267 km2)")
        for r in [5000, 7500, 10000, 12500, 15000]:
            m = grid.burn(rp.circles(xy, r)) & inside
            print(f"  radius {r:6d} m: {m.sum() * km2:7.0f} km2")

    if "slope" in a.stage:
        elig = inside & L["landcover_ok"]
        for k in ["habitat_setback", "dwelling_setback", "infrastructure_setback", "nature",
                  "landscape", "risk"]:
            elig &= ~L[k]
        s5 = elig.sum() * km2
        print(f"\nslope: S5 land {s5:.0f} km2 ({a.variant}); share removed (target 20.6 % at 7 % on 10 m)")
        for t in [3, 4, 5, 6, 7, 8, 10]:
            rem = (elig & (L["_slope_pct"] >= t)).sum() * km2
            print(f"  >= {t:2d} %: {100 * rem / s5:5.1f} %  ({rem:.0f} km2)")
