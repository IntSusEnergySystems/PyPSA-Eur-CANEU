# SPDX-License-Identifier: MIT
"""
Onshore-wind potential of one region with the pypsa-wal (workflow_onwind_wal)
method on European datasets.

Steps, all on one EPSG:3035 grid at ``res`` metres covering the region's bounding
box plus ``margin_m`` (so that settlements, roads and corridors across the
border are seen):

1. land cover (CORINE) under the variant's zoning rule;
2. setbacks: residential zones (GHSL clusters, 500 + H/2), dwellings (GHSL cells
   with residential built-up surface, 400 m), roads, railways, HV lines;
3. nature (Natura 2000 + nationally designated areas, CDDA), landscape (CDDA
   IUCN category V), flood risk (JRC RP100), slope (GLO-90), airports, weather
   radars;
4. machines and parks placed on the surviving cells with pypsa-wal's
   ``placement_lib.place_parks`` (5 D, parks of >= 4 then smaller groups,
   130 deg open horizon within 4 km of every village);
5. Walloon residual allowance for the families without geometry.

Distances are exact Euclidean distance transforms between cell centres, the way
the Walloon workflow treats its dwelling setback. Also computed, for reference:
PyPSA-Eur's default eligibility (CORINE codes, 1 km from codes 1-6, Natura) on
the same grid.

Usage: python -I region_potential.py --config ../config.yaml --region <id>
       [--variant walloon|generic] [--override key=value ...] --out <dir>
"""

import argparse
import json
import logging
import math
import sys
import time
from pathlib import Path

import rasterio  # before geopandas (GDAL/PROJ init order)
import geopandas as gpd
import numpy as np
import pandas as pd
import yaml
from rasterio.enums import Resampling
from rasterio.features import rasterize
from rasterio.merge import merge
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds
from rasterio.windows import from_bounds
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).parent))
from placement_lib import Horizon, check_layout, min_group, place_parks, seed_scores  # noqa: E402

logger = logging.getLogger("region_potential")
logging.getLogger("rasterio").setLevel(logging.WARNING)
ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- grid


class Grid:
    def __init__(self, geom, res, margin):
        minx, miny, maxx, maxy = geom.bounds
        minx = math.floor((minx - margin) / res) * res
        miny = math.floor((miny - margin) / res) * res
        maxx = math.ceil((maxx + margin) / res) * res
        maxy = math.ceil((maxy + margin) / res) * res
        self.res = res
        self.bounds = (minx, miny, maxx, maxy)
        self.shape = (int(round((maxy - miny) / res)), int(round((maxx - minx) / res)))
        self.transform = from_origin(minx, maxy, res, res)
        self.crs = "EPSG:3035"

    def xy(self, rows, cols):
        t = self.transform
        return t.c + (cols + 0.5) * t.a, t.f + (rows + 0.5) * t.e

    def burn(self, geoms, all_touched=False):
        geoms = [g for g in geoms if g is not None and not g.is_empty]
        if not geoms:
            return np.zeros(self.shape, dtype=bool)
        return rasterize(
            ((g, 1) for g in geoms), out_shape=self.shape, transform=self.transform,
            fill=0, all_touched=all_touched, dtype="uint8",
        ).astype(bool)

    def dist(self, mask):
        """Distance (m) from every cell centre to the nearest True cell centre."""
        if not mask.any():
            return np.full(self.shape, np.inf, dtype=np.float32)
        return ndimage.distance_transform_edt(~mask, sampling=self.res).astype(np.float32)

    def warp(self, path, resampling=Resampling.nearest, dtype="float32", nodata_fill=0,
             src_crs=None):
        """Read the part of a raster covering the grid and reproject it onto the grid.

        ``src_crs`` overrides a broken CRS in the file (PyPSA-Eur's CORINE raster,
        which atlite also reads with crs=3035)."""
        out = np.full(self.shape, nodata_fill, dtype=dtype)
        with rasterio.open(path) as src:
            scrs = src_crs or src.crs
            b = transform_bounds(self.crs, scrs, *self.bounds, densify_pts=21)
            pad = 4 * max(abs(src.transform.a), abs(src.transform.e))
            win = from_bounds(b[0] - pad, b[1] - pad, b[2] + pad, b[3] + pad, src.transform)
            win = win.round_offsets().round_lengths().intersection(
                rasterio.windows.Window(0, 0, src.width, src.height))
            data = src.read(1, window=win)
            reproject(
                data, out, src_transform=src.window_transform(win), src_crs=scrs,
                src_nodata=src.nodata, dst_transform=self.transform, dst_crs=self.crs,
                dst_nodata=nodata_fill, resampling=resampling,
            )
        return out


def disk(radius_cells):
    r = int(math.ceil(radius_cells))
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= radius_cells * radius_cells


# ------------------------------------------------------------------------ readers


def read_vector(path, grid, layer=None, where=None, columns=None):
    """Features of a vector file intersecting the grid, in EPSG:3035."""
    import pyogrio

    info = pyogrio.read_info(path, layer=layer)
    src_crs = info["crs"] or "EPSG:4326"
    bbox = transform_bounds(grid.crs, src_crs, *grid.bounds, densify_pts=21)
    gdf = gpd.read_file(path, layer=layer, bbox=bbox, where=where, columns=columns)
    if gdf.crs is None:
        gdf = gdf.set_crs(src_crs)
    return gdf.to_crs(grid.crs)


def glo90_slope_pct(grid, tiles_dir, return_dem=False):
    """Slope (%) on the grid from Copernicus GLO-90 (bilinear to the grid, then gradient);
    with ``return_dem``, (slope, elevation m)."""
    w, s, e, n = transform_bounds(grid.crs, "EPSG:4326", *grid.bounds, densify_pts=21)
    files = []
    for lat in range(math.floor(s) - 1, math.ceil(n) + 1):
        for lon in range(math.floor(w) - 1, math.ceil(e) + 1):
            ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
            name = f"Copernicus_DSM_COG_30_{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00_DEM.tif"
            if (Path(tiles_dir) / name).exists():
                files.append(Path(tiles_dir) / name)
    if not files:
        logger.warning("no GLO-90 tile for the grid: slope and elevation set to 0")
        z = np.zeros(grid.shape, dtype=np.float32)
        return (z, z) if return_dem else z
    srcs = [rasterio.open(f) for f in files]
    try:
        mosaic, mtrans = merge(srcs, bounds=(w - 0.05, s - 0.05, e + 0.05, n + 0.05))
        crs = srcs[0].crs
    finally:
        for s_ in srcs:
            s_.close()
    dem = np.full(grid.shape, np.nan, dtype=np.float32)
    reproject(mosaic[0].astype(np.float32), dem, src_transform=mtrans, src_crs=crs,
              dst_transform=grid.transform, dst_crs=grid.crs, dst_nodata=np.nan,
              resampling=Resampling.bilinear)
    dem = np.where(np.isfinite(dem), dem, 0.0)
    gy, gx = np.gradient(dem, grid.res)
    slope = (100.0 * np.hypot(gx, gy)).astype(np.float32)
    return (slope, dem.astype(np.float32)) if return_dem else slope


def circles(points_xy, radius):
    from shapely.geometry import Point
    return [Point(x, y).buffer(radius, 32) for x, y in points_xy]


# ------------------------------------------------------------------------- layers


def build_layers(cfg, region_geom, grid, variant=None, country=None):
    """Variant-independent layers; ``set_variant`` adds land cover and landscape."""
    src = cfg["sources"]
    sb = cfg["setbacks"]
    cc = cfg["corine"]
    st = cfg["settlements"]
    L = {"_country": country}
    t0 = time.time()

    inside = grid.burn([region_geom])
    L["inside"] = inside

    clc = grid.warp(ROOT / src["corine"], Resampling.nearest, dtype="int16", src_crs="EPSG:3035")
    natura = grid.warp(ROOT / src["natura"], Resampling.nearest, dtype="uint8") > 0
    L["natura"] = natura
    if any(v.get("natura_buffer_m") for v in cfg["variants"].values()):
        L["_d_natura"] = grid.dist(natura)

    # PyPSA-Eur default eligibility (S0), for reference.
    s0 = np.isin(clc, [12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28,
                       29, 31, 32])
    s0 &= grid.dist(np.isin(clc, [1, 2, 3, 4, 5, 6])) > 1000
    s0 &= ~natura
    L["s0"] = s0

    # Settlements (GHSL residential built-up surface, m2 per cell).
    tot = grid.warp(ROOT / src["ghsl_total"], Resampling.average, nodata_fill=0)
    nres = grid.warp(ROOT / src["ghsl_nres"], Resampling.average, nodata_fill=0)
    resid = np.clip(tot - nres, 0, None)
    econ = np.isin(clc, cc["economic"])
    L["_resid"], L["_econ"], L["_clc"] = resid, econ, clc
    # dwelling distance per threshold: settlements.dwelling_min_m2, or a variant's own
    thresholds = {st["dwelling_min_m2"]} | {v["dwelling_min_m2"] for v in cfg["variants"].values()
                                             if "dwelling_min_m2" in v}
    L["_d_dwelling_by_t"] = {t: grid.dist((resid >= t) & ~econ) for t in thresholds}
    # dwelling points from national registers (sources.dwelling_points, per jurisdiction):
    # inside a register's jurisdiction its points replace the GHSL proxy; outside (across
    # borders within the margin) the GHSL proxy stays. Variant key dwelling_registers.
    reg_t = {v.get("dwelling_min_m2", st["dwelling_min_m2"]) for v in cfg["variants"].values()
             if v.get("dwelling_registers")}
    if reg_t:
        cover, pts = register_layers(cfg, grid)
        L["_reg_cover"], L["_reg_points"] = cover, pts
        for t in reg_t:
            # register points in economic zones (CORINE industry, extraction, dumps) are
            # business addresses, not dwellings: excluded as in the GHSL proxy
            L["_d_dwelling_by_t"][("reg", t)] = grid.dist(((resid >= t) & ~econ & ~cover) | (pts & ~econ))
    core = resid >= st["habitat_min_m2"]
    rc = st["habitat_closing_m"] / grid.res
    habitat = ndimage.binary_closing(core, structure=disk(rc)) if rc >= 1 else core
    habitat = ndimage.binary_fill_holes(habitat)
    L["habitat_zone"] = habitat
    L["_d_habitat"] = grid.dist(habitat)
    # settlement distance per minimum cluster size (variant key settlement_min_ha):
    # smaller clusters keep only the dwelling distance
    lab_h, _ = ndimage.label(habitat)
    ha = np.bincount(lab_h.ravel()) * grid.res ** 2 / 1e4
    L["_d_habitat_by_ha"] = {0: L["_d_habitat"]}
    for x in {v["settlement_min_ha"] for v in cfg["variants"].values() if v.get("settlement_min_ha")}:
        L["_d_habitat_by_ha"][x] = grid.dist((ha >= x)[lab_h] & (lab_h > 0))
    L["_d_dwelling"] = L["_d_dwelling_by_t"][st["dwelling_min_m2"]]

    lab, n = ndimage.label(habitat)
    sizes = np.bincount(lab.ravel()) * grid.res ** 2 / 1e4
    big = np.nonzero(sizes >= st["village_min_ha"])[0]
    big = big[big > 0]
    if len(big):
        cy = ndimage.mean(np.indices(grid.shape)[0], lab, big)
        cx = ndimage.mean(np.indices(grid.shape)[1], lab, big)
        vx, vy = grid.xy(np.asarray(cy), np.asarray(cx))
        L["villages"] = np.c_[vx, vy]
    else:
        L["villages"] = np.zeros((0, 2))
    logger.info("settlements: %d habitat clusters, %d villages >= %s ha (%.0f s)",
                n, len(L["villages"]), st["village_min_ha"], time.time() - t0)

    # Transport and power lines.
    osm = ROOT / src["osm_lines"]
    roads, pic_roads, rail, rail_hs, ww, lines = (
        read_vector(osm, grid, layer=k)
        for k in ["roads", "pic_roads", "railways", "railways_hs", "waterways", "hv_lines"])
    # Exact setbacks from the line geometry (cell centre within the buffer), as
    # atlite burns buffered geometries; a distance transform from burnt cells would
    # add up to ~70 m on each side, a lot next to setbacks of 50-225 m.
    L["infrastructure_setback"] = (
        grid.burn(roads[roads["highway"].str.replace("_link", "").isin(sb["road_classes"])]
                  .geometry.buffer(sb["road_m"], 8))
        | grid.burn(rail.geometry.buffer(sb["railway_m"], 8))
        | grid.burn(rail_hs.geometry.buffer(sb["railway_high_speed_m"], 8))
        | grid.burn(lines.geometry.buffer(sb["hv_line_m"], 8))
    )
    pic = grid.burn(list(pic_roads.geometry) + list(rail.geometry) + list(ww.geometry),
                    all_touched=True)
    logger.info("lines: %d roads (%d PIC), %d railways, %d waterways, %d HV lines (%.0f s)",
                len(roads), len(pic_roads), len(rail), len(ww), len(lines), time.time() - t0)

    L["_dist_pic"] = grid.dist(pic)
    L["_dist_mainroad"] = grid.dist(grid.burn(
        roads[roads["highway"].str.replace("_link", "").isin(sb["road_classes"])].geometry,
        all_touched=True))
    L["_dist_econ"] = grid.dist(econ)

    # Protected areas.
    pr = src["protected"]
    if pr["path"]:
        pa = read_vector(ROOT / pr["path"], grid, columns=["ISO3", "IUCN_CAT", "DESIG_ENG"])
        # landscape_designations: "designation" (every country) or "ISO3:designation"
        land = pa["IUCN_CAT"].isin(pr["landscape_iucn"]) | pa["DESIG_ENG"].isin(pr["landscape_designations"]) \
            | (pa["ISO3"] + ":" + pa["DESIG_ENG"]).isin(pr["landscape_designations"])
        L["_pa_nature"] = grid.burn(pa.geometry[~land])
        L["_landscape"] = grid.burn(pa.geometry[land])
    else:
        logger.warning("no national protected areas: nature = Natura 2000 only, no landscape layer")
        L["_pa_nature"] = np.zeros(grid.shape, bool)
        L["_landscape"] = np.zeros(grid.shape, bool)

    # Military and defence areas (resources/military.gpkg, scripts/prepare_military.py:
    # OpenStreetMap military areas and national defence datasets); variant key military
    mp = src.get("military")
    if mp and (ROOT / mp).exists():
        L["_military"] = grid.burn(read_vector(ROOT / mp, grid, columns=[]).geometry)
    else:
        L["_military"] = np.zeros(grid.shape, bool)

    # Risk, slope, aviation, radar.
    L["_flood"] = grid.warp(ROOT / src["flood_rp100"], Resampling.nearest, nodata_fill=0) > 0
    L["risk"] = L["_flood"]
    L["_slope_pct"], L["_elev"] = glo90_slope_pct(grid, ROOT / src["glo90_dir"], return_dem=True)
    # Wind resource: Global Wind Atlas 3 capacity factor (IEC class III, gross), the
    # file of the region's country; NaN (other countries, sea) never screens.
    iso3 = cfg["iso3"][L["_country"]]
    L["_cf"] = grid.warp(ROOT / src["gwa"].format(iso3=iso3), Resampling.bilinear,
                         nodata_fill=np.nan)

    ap = pd.read_csv(ROOT / src["airports"], usecols=["type", "latitude_deg", "longitude_deg"])
    ap = ap[ap["type"].isin(cfg["aviation"]["airport_types"])]
    ap = gpd.GeoDataFrame(geometry=gpd.points_from_xy(ap.longitude_deg, ap.latitude_deg), crs=4326)
    ap = ap.to_crs(grid.crs).cx[grid.bounds[0] - 2e4:grid.bounds[2] + 2e4,
                                grid.bounds[1] - 2e4:grid.bounds[3] + 2e4]
    L["_airports_xy"] = np.c_[ap.geometry.x, ap.geometry.y]
    L["aviation"] = grid.burn(circles(np.c_[ap.geometry.x, ap.geometry.y], cfg["aviation"]["radius_m"]))
    L["_aviation_by_r"] = {cfg["aviation"]["radius_m"]: L["aviation"]}
    for rad in {v["airport_radius_m"] for v in cfg["variants"].values() if v.get("airport_radius_m")}:
        L["_aviation_by_r"][rad] = grid.burn(circles(L["_airports_xy"], rad))
    # existing wind turbines (OpenStreetMap, data/wind_turbines/<ISO2>.csv), any size
    f = ROOT / "data" / "wind_turbines" / f"{L['_country']}.csv"
    if f.exists():
        wt = pd.read_csv(f, usecols=["::lat", "::lon"])
        wt = gpd.GeoDataFrame(geometry=gpd.points_from_xy(wt["::lon"], wt["::lat"]), crs=4326)
        wt = wt.to_crs(grid.crs).cx[grid.bounds[0]:grid.bounds[2], grid.bounds[1]:grid.bounds[3]]
        L["_existing_xy"] = np.c_[wt.geometry.x, wt.geometry.y]
    else:
        L["_existing_xy"] = np.zeros((0, 2))
    L["_existing_by_m"] = {m: grid.burn(circles(L["_existing_xy"], m)) for m in
                           {v["existing_sites_m"] for v in cfg["variants"].values() if v.get("existing_sites_m")}}
    rd = pd.read_csv(ROOT / src["radars"])
    rd = gpd.GeoDataFrame(geometry=gpd.points_from_xy(rd.longitude, rd.latitude), crs=4326).to_crs(grid.crs)
    L["radar"] = grid.burn(circles(np.c_[rd.geometry.x, rd.geometry.y], cfg["radar"]["radius_m"]))
    # radio navigation aids (OurAirports navaids, VOR types): variant key navaid_radius_m
    nv = cfg.get("navaids")
    if nv and (ROOT / src["navaids"]).exists():
        na = pd.read_csv(ROOT / src["navaids"], usecols=["type", "latitude_deg", "longitude_deg"])
        na = na[na["type"].isin(nv["types"])]
        na = gpd.GeoDataFrame(geometry=gpd.points_from_xy(na.longitude_deg, na.latitude_deg), crs=4326)
        na = na.to_crs(grid.crs).cx[grid.bounds[0] - 2e4:grid.bounds[2] + 2e4,
                                    grid.bounds[1] - 2e4:grid.bounds[3] + 2e4]
        L["_navaids_xy"] = np.c_[na.geometry.x, na.geometry.y]
    else:
        L["_navaids_xy"] = np.zeros((0, 2))
    L["_navaid_by_r"] = {rad: grid.burn(circles(L["_navaids_xy"], rad)) for rad in
                         {v["navaid_radius_m"] for v in cfg["variants"].values() if v.get("navaid_radius_m")}}
    logger.info("layers built (%.0f s)", time.time() - t0)
    if variant:
        set_variant(cfg, L, variant)
    return L


def jurisdiction(region):
    """Rule-making level of a NUTS2 region: German or Austrian Land, UK nation, Belgian region,
    Spanish autonomous community with its own rule, else country."""
    c = region[:2]
    if c == "DE":
        return "DE-" + {"1": "BW", "2": "BY", "3": "BE", "4": "BB", "5": "HB", "6": "HH",
                        "7": "HE", "8": "MV", "9": "NI", "A": "NW", "B": "RP", "C": "SL",
                        "D": "SN", "E": "ST", "F": "SH", "G": "TH"}[region[2]]
    if c == "GB":
        return {"L": "GB-WLS", "M": "GB-SCT", "N": "GB-NIR"}.get(region[2], "GB-ENG")
    if c == "BE":
        return {"1": "BE-BRU", "2": "BE-VLG", "3": "BE-WAL"}[region[2]]
    if c == "AT":   # NUTS2 = Laender
        return "AT-" + {"11": "BGL", "12": "NOE", "13": "WIE", "21": "KTN", "22": "STM",
                        "31": "OOE", "32": "SBG", "33": "TIR", "34": "VBG"}[region[2:4]]
    if c == "ES":   # autonomous communities with their own distance
        return {"ES11": "ES-GA", "ES41": "ES-CL"}.get(region[:4], "ES")
    return c


_COVER = {}


def register_layers(cfg, grid):
    """(coverage mask, dwelling-point mask) of the registers whose jurisdiction meets the grid."""
    cover = np.zeros(grid.shape, bool)
    pts = np.zeros(grid.shape, bool)
    regs = cfg["sources"].get("dwelling_points") or {}
    if not regs:
        return cover, pts
    if "regions" not in _COVER:
        r = gpd.read_file(ROOT / "resources" / "regions.gpkg").to_crs(grid.crs)
        r["jur"] = [jurisdiction(x) for x in r["region"]]
        r = r[r["region"] != "BE3"]            # whole-Wallonia calibration region
        # keys: a jurisdiction, or a country (all its jurisdictions: DE, AT, ES)
        j = r.dissolve("jur")[["geometry"]]
        r["iso"] = r["region"].str[:2]
        c = r.dissolve("iso")[["geometry"]]
        _COVER["regions"] = pd.concat([j, c[~c.index.isin(j.index)]])
    shapes = _COVER["regions"]
    x0, y0, x1, y1 = grid.bounds
    for key, spec in regs.items():
        # spec: path (the points replace the GHSL proxy in the jurisdiction), or
        # {path, ghsl: union} (points added to the GHSL proxy: thin OSM coverage)
        path, union = (spec["path"], spec.get("ghsl") == "union") if isinstance(spec, dict) else (spec, False)
        if key not in shapes.index or not (ROOT / path).exists():
            continue
        g = shapes.loc[key, "geometry"]
        gb = g.bounds
        if gb[2] < x0 or gb[0] > x1 or gb[3] < y0 or gb[1] > y1:
            continue
        c = grid.burn([g])
        if not c.any():
            continue
        d = pd.read_parquet(ROOT / path)
        d = d[(d.x >= x0) & (d.x <= x1) & (d.y >= y0) & (d.y <= y1)]
        tr = grid.transform
        rr = ((d.y.to_numpy() - tr.f) / tr.e).astype(int)
        cc = ((d.x.to_numpy() - tr.c) / tr.a).astype(int)
        ok = (rr >= 0) & (rr < grid.shape[0]) & (cc >= 0) & (cc < grid.shape[1])
        m = np.zeros(grid.shape, bool)
        m[rr[ok], cc[ok]] = True
        if not union:
            cover |= c
        pts |= m & c
        logger.info("dwelling register %s: %d points on the grid", key, int(ok.sum()))
    return cover, pts


FOREST_CODES = {"none": [], "conifer": [24], "all": [23, 24, 25]}


def set_variant(cfg, L, variant, region=None):
    """Land cover, setbacks, nature and landscape under the variant's rules.

    Variants with ``rules: national`` take the settlement / dwelling distances, the
    admitted forest types and the Natura 2000 / landscape treatment of the region's
    jurisdiction from ``national_rules``; the others the Walloon values."""
    cc = cfg["corine"]
    v = cfg["variants"][variant]
    clc = L["_clc"]
    sb = cfg["setbacks"]
    if v.get("rules") == "national":
        r = cfg["national_rules"][jurisdiction(region)]
        if v.get("forest"):   # sensitivity: one forest rule for every jurisdiction
            r = {**r, "forest": v["forest"]}
        # ladder steps (variant key rule_overrides): the same rule in every jurisdiction,
        # e.g. {forest: all, natura: allow, landscape: allow, zoning: null}
        r = {**r, **(v.get("rule_overrides") or {})}
        settlement_m, dwelling_m = r["settlement_m"], r["dwelling_m"]
        forest = FOREST_CODES[r["forest"]]
        natura, landscape = r["natura"] == "exclude", r["landscape"] == "exclude"
        L["_rule"] = {"jurisdiction": jurisdiction(region), **{k: r[k] for k in
                      ["settlement_m", "dwelling_m", "forest", "natura", "landscape"]}}
        if r.get("zoning"):   # the jurisdiction's own zoning law (Wallonia: CoDT corridors)
            v = {**v, **{k: cfg["variants"][r["zoning"]][k]
                         for k in ["agri_corridor_m", "conifer_corridor_m", "natural_open"]}}
            L["_rule"]["zoning"] = r["zoning"]
    else:
        settlement_m, dwelling_m = sb["habitat_zone_m"], sb["dwelling_m"]
        forest, natura, landscape = [], True, v["landscape"]
        L["_rule"] = None
    L["slope"] = L["_slope_pct"] >= v.get("slope_pct_glo90", cfg["slope"]["threshold_pct_glo90"])
    L["altitude"] = (L["_elev"] > v["elevation_max_m"]) if v.get("elevation_max_m") \
        else np.zeros_like(L["slope"])
    # flood: false -> flood-risk areas (JRC RP100) admitted (variant national)
    L["risk"] = L["_flood"] if v.get("flood", True) else np.zeros_like(L["_flood"])
    L["low_wind"] = (L["_cf"] < cfg["wind_screen"]["cf_min"]) if v.get("wind_screen") \
        else np.zeros_like(L["slope"])
    L["habitat_setback"] = L["_d_habitat_by_ha"][v.get("settlement_min_ha") or 0] <= settlement_m
    L["aviation"] = L["_aviation_by_r"][v.get("airport_radius_m", cfg["aviation"]["radius_m"])]
    L["navaid"] = L["_navaid_by_r"][v["navaid_radius_m"]] if v.get("navaid_radius_m") \
        else np.zeros_like(L["inside"])
    L["military"] = L["_military"] if v.get("military") else np.zeros_like(L["inside"])
    # existing wind-farm sites (repowering): eligible whatever the rules, variant key
    # existing_sites_m = radius around each existing turbine
    em = v.get("existing_sites_m")
    L["existing_site"] = L["_existing_by_m"][em] if em else np.zeros_like(L["inside"])
    t_dw = v.get("dwelling_min_m2", cfg["settlements"]["dwelling_min_m2"])
    d_dw = L["_d_dwelling_by_t"][("reg", t_dw) if v.get("dwelling_registers") else t_dw]
    L["dwelling_setback"] = d_dw <= dwelling_m
    ok = np.isin(clc, cc["unconditional"])
    agri = np.isin(clc, cc["agriculture"])
    conif = np.isin(clc, cc["conifer"])
    if v["agri_corridor_m"]:
        agri &= (L["_dist_pic"] <= v["agri_corridor_m"]) | (L["_dist_econ"] <= v["agri_corridor_m"])
    if v["conifer_corridor_m"]:
        conif &= L["_dist_pic"] <= v["conifer_corridor_m"]
    if v.get("rules") == "national" and not r.get("zoning"):
        # the rule decides on the forest types (none / conifer / all); every admitted
        # forest only near a main road (user, 2026-11-26)
        # forest_mainroad_m null: admitted forest without road condition (ladder switch)
        near = (L["_dist_mainroad"] <= v["forest_mainroad_m"]) if v.get("forest_mainroad_m") \
            else np.ones_like(clc, bool)
        conif &= (r["forest"] != "none") & near
        L["_rule"]["forest_mainroad_m"] = v["forest_mainroad_m"]
        forest = [c for c in forest if r["forest"] == "all"]
        ok |= np.isin(clc, forest) & near
        forest = []
    ok |= agri | conif | np.isin(clc, forest)
    if v["natural_open"]:
        nat = list(cc["natural_open"])
        if v.get("transitional_as_forest") and v.get("rules") == "national" and not r.get("zoning"):
            # transitional woodland-shrub (CLC 29: clear-cuts, regrowth, forest edges) under
            # the forest rule: admitted where some forest is, near a main road (user, 2026-11-26)
            nat.remove(29)
            ok |= (clc == 29) & (r["forest"] != "none") & near
        ok |= np.isin(clc, nat)
    L["landcover_ok"] = ok
    # ladder keys: pa_nature false -> national nature designations not excluded;
    # natura_buffer_m -> Natura 2000 excluded with a buffer (ENSPRESO 2: 500 m)
    nat = L["natura"]
    if natura and v.get("natura_buffer_m"):
        nat = L["_d_natura"] <= v["natura_buffer_m"] if "_d_natura" in L else nat
    L["nature"] = (L["_pa_nature"] if v.get("pa_nature", True) else np.zeros_like(nat)) | (nat if natura else False)
    L["landscape"] = L["_landscape"] if landscape else np.zeros_like(ok)


LADDER = [
    ("S1_landcover", ["landcover_ok"]),
    ("S2_setbacks", ["habitat_setback", "dwelling_setback", "infrastructure_setback"]),
    ("S3_nature", ["nature"]),
    ("S4_landscape", ["landscape"]),
    ("S5_risk", ["risk"]),
    ("S6_servitudes", ["aviation", "navaid", "military", "slope", "radar", "altitude"]),
    ("S7_wind", ["low_wind"]),
]
# S8_existing: existing wind-farm sites added back (variant key existing_sites_m)


def ladder(L, cell_km2):
    elig = L["inside"] & L["landcover_ok"]
    out = {"S1_landcover": float(elig.sum() * cell_km2)}
    for name, keys in LADDER[1:]:
        for k in keys:
            elig = elig & ~L[k]
        out[name] = float(elig.sum() * cell_km2)
    elig = elig | (L["inside"] & L["existing_site"])
    out["S8_existing"] = float(elig.sum() * cell_km2)
    family = {k: float((L[k] & L["inside"]).sum() * cell_km2) for k in
              ["habitat_setback", "dwelling_setback", "infrastructure_setback", "nature",
               "landscape", "risk", "aviation", "navaid", "military", "slope", "radar", "altitude", "low_wind",
               "existing_site"]}
    return elig, out, family


# Reason map (--save-reasons): each cell of the region gets the first rule that excludes it,
# in the ladder's order (the same order as ladder_km2), or "eligible". Land cover is split
# into forest not admitted, farmland outside the zoning corridors (Wallonia) and the rest.
REASONS = {0: "outside the region", 1: "eligible", 2: "existing wind-farm site",
           3: "built-up, water, wetland, rock", 4: "forest not admitted",
           5: "farmland outside the zoning corridors", 6: "distance to settlements",
           7: "distance to dwellings", 8: "distance to roads, railways, power lines",
           9: "nature", 10: "landscape", 11: "flood risk",
           12: "airports, radars, beacons, military", 13: "slope, altitude", 14: "low wind"}
REASON_OF = {"habitat_setback": 6, "dwelling_setback": 7, "infrastructure_setback": 8,
             "nature": 9, "landscape": 10, "risk": 11, "aviation": 12, "navaid": 12,
             "military": 12, "radar": 12, "slope": 13, "altitude": 13, "low_wind": 14}


def reasons(cfg, L, elig):
    """uint8 code per cell (REASONS), first-excluding rule in ladder order."""
    code = np.zeros(L["inside"].shape, dtype=np.uint8)
    left = L["inside"].copy()
    clc = L["_clc"]
    lc_out = left & ~L["landcover_ok"]
    code[lc_out] = 3
    code[lc_out & np.isin(clc, FOREST_CODES["all"] + [29])] = 4
    code[lc_out & np.isin(clc, cfg["corine"]["agriculture"])] = 5
    left &= L["landcover_ok"]
    for _, keys in LADDER[1:]:
        for k in keys:
            hit = left & L[k]
            code[hit] = REASON_OF[k]
            left &= ~hit
    code[left] = 1
    code[elig & ~left] = 2   # existing sites added back (S8_existing)
    return code


def place(cfg, grid, elig, villages, existing=None, overrides=None, horizon=True):
    """Turbine layout on the eligible cells. With ``existing`` (existing wind-farm
    sites), a first pass repowers those sites, exempt from the open-horizon rule (the
    parks already stand); their machines then occupy the villages' horizon, and the
    second pass places new parks on the other cells under the rule."""
    p = {**cfg["placement"], **(overrides or {})}
    t = cfg["turbine"]
    if not horizon:   # ladder: no open-horizon rule
        villages = np.zeros((0, 2))
    D = float(t["rotor_diameter_m"])
    rows, cols = np.nonzero(elig)
    if len(rows) == 0:
        return {"n_turbines": 0, "n_parks": 0, "check_ok": True}
    xs, ys = grid.xy(rows, cols)
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    hz = Horizon(villages, D, p["horizon_radius_m"], p["min_free_azimuth_deg"])
    spacing = p["spacing_rotor_diameters"] * D
    kw = dict(link=p["link_m"], n_min=p["min_turbines"], small_groups=p["small_groups"])
    ex = existing[rows, cols] if existing is not None else np.zeros(len(xs), bool)
    idx1 = pid1 = np.zeros(0, np.int64)
    if ex.any():
        sel1 = np.nonzero(ex)[0]
        sc1 = seed_scores(existing & elig, rows[sel1], cols[sel1], grid.res, float(p["seed_radius_m"]))
        i1, pid1, _ = place_parks(xs[sel1], ys[sel1], sc1, spacing, horizon=None, **kw)
        idx1 = sel1[i1]
        if hz.tree is not None:
            for x, y in zip(xs[idx1], ys[idx1]):
                for v in hz.tree.query_ball_point([x, y], hz.radius):
                    hz.arcs[v].extend(hz.arc(v, x, y))
    sel2 = np.nonzero(~ex)[0]
    elig2 = elig & ~existing if existing is not None else elig
    sc2 = seed_scores(elig2, rows[sel2], cols[sel2], grid.res, float(p["seed_radius_m"]))
    i2, pid2, refused = place_parks(xs[sel2], ys[sel2], sc2, spacing, horizon=hz,
                                    preplaced=(xs[idx1], ys[idx1], np.zeros(len(idx1), bool)), **kw)
    idx = np.r_[idx1, sel2[i2]].astype(np.int64)
    pid = np.r_[pid1, pid2 + (int(pid1.max()) + 1 if len(pid1) else 0)].astype(np.int64)
    exempt = np.r_[np.ones(len(idx1), bool), np.zeros(len(i2), bool)]
    chk = check_layout(xs[idx], ys[idx], pid, spacing,
                       n_min=min_group(p["min_turbines"], p["small_groups"]),
                       villages=villages, rotor_diameter=D, radius=p["horizon_radius_m"],
                       min_free_deg=p["min_free_azimuth_deg"], horizon_exempt=exempt)
    if not chk["ok"]:
        raise RuntimeError(f"layout breaks its own rules: {chk}")
    return {"n_turbines": int(len(idx)), "n_existing_sites": int(len(idx1)),
            "n_parks": int(len(np.unique(pid))) if len(pid) else 0,
            "refused_by_horizon": int(refused), "check_ok": chk["ok"],
            "villages_saturated_by_existing": chk.get("villages_below_threshold_exempt", 0),
            "xy": np.c_[xs[idx], ys[idx]]}


def set_override(cfg, item):
    key, value = item.split("=", 1)
    d = cfg
    parts = key.split(".")
    for k in parts[:-1]:
        d = d[k]
    d[parts[-1]] = yaml.safe_load(value)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "config.yaml"))
    ap.add_argument("--regions", default=str(ROOT / "resources" / "regions.gpkg"))
    ap.add_argument("--region", required=True)
    ap.add_argument("--variant", nargs="+", default=["walloon", "generic", "generic_nolandscape", "national"])
    ap.add_argument("--override", nargs="*", default=[])
    ap.add_argument("--out", required=True)
    ap.add_argument("--save-raster", action="store_true")
    ap.add_argument("--save-reasons", action="store_true",
                    help="write <region>_reasons.tif: one band per variant, the first rule "
                         "that excludes each cell (codes in REASONS)")
    ap.add_argument("--no-placement", action="store_true")
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(out / f"{a.region}.log", "w"),
                                  logging.StreamHandler()])
    cfg = yaml.safe_load(open(a.config))
    for item in a.override:
        set_override(cfg, item)

    regions = gpd.read_file(a.regions).set_index("region").to_crs(3035)
    geom = regions.loc[a.region, "geometry"]
    grid = Grid(geom, cfg["res"], cfg["margin_m"])
    cell_km2 = grid.res ** 2 / 1e6
    logger.info("region %s: %.0f km2, grid %s", a.region, geom.area / 1e6, grid.shape)

    result = {"region": a.region, "country": regions.loc[a.region, "country"],
              "area_km2": round(geom.area / 1e6, 1), "overrides": a.override, "variants": {}}
    p_nom = cfg["turbine"]["p_nom_mw"]
    L = build_layers(cfg, geom, grid, country=result["country"])
    reason_bands = []
    for variant in a.variant:
        t0 = time.time()
        set_variant(cfg, L, variant, a.region)
        vv = cfg["variants"][variant]
        ra = {**cfg["residual_allowance"], **(vv.get("residual_allowance") or {})}
        allow = (1 - ra["ornithology"]) * (1 - ra["partial_constraints"])
        result["s0_pypsa_eur_km2"] = round(float((L["s0"] & L["inside"]).sum() * cell_km2), 1)
        elig, lad, fam = ladder(L, cell_km2)
        r = {"ladder_km2": {k: round(v, 1) for k, v in lad.items()},
             "family_km2": {k: round(v, 1) for k, v in fam.items()},
             "n_villages": int(len(L["villages"])), "rule": L["_rule"]}
        if a.save_reasons:
            code = reasons(cfg, L, elig)
            # the map must add up to the ladder: eligible cells = S8_existing, and each
            # step's exclusions = the drop of ladder_km2 at that step
            n_ok = int(np.isin(code, (1, 2)).sum())
            if abs(n_ok * cell_km2 - lad["S8_existing"]) > 0.05:
                raise RuntimeError(f"reasons: {n_ok * cell_km2} km2 eligible vs ladder {lad['S8_existing']}")
            reason_bands.append((variant, code))
        area = lad["S8_existing"]
        r["area_x_density_mw"] = {k: round(area * d, 0) for k, d in cfg["densities_mw_km2"].items()}
        if not a.no_placement:
            pl = place(cfg, grid, elig, L["villages"],
                       existing=L["existing_site"] if L["existing_site"].any() else None,
                       overrides=vv.get("placement"), horizon=vv.get("horizon", True))
            xy = pl.pop("xy", None)
            r["placement"] = pl
            r["gross_mw"] = round(pl["n_turbines"] * p_nom, 0)
            r["net_mw"] = round(pl["n_turbines"] * p_nom * allow, 0)
            if xy is not None and len(xy):
                pd.DataFrame(xy, columns=["x", "y"]).to_csv(out / f"{a.region}_{variant}_turbines.csv",
                                                            index=False, float_format="%.0f")
        if a.save_raster:
            with rasterio.open(out / f"{a.region}_{variant}_eligible.tif", "w", driver="GTiff",
                               height=grid.shape[0], width=grid.shape[1], count=1, dtype="uint8",
                               crs=grid.crs, transform=grid.transform, compress="deflate") as dst:
                dst.write(elig.astype(np.uint8), 1)
        r["seconds"] = round(time.time() - t0)
        result["variants"][variant] = r
        logger.info("%s %s: %s", a.region, variant, json.dumps(r))
    if reason_bands:
        with rasterio.open(out / f"{a.region}_reasons.tif", "w", driver="GTiff",
                           height=grid.shape[0], width=grid.shape[1], count=len(reason_bands),
                           dtype="uint8", nodata=0, crs=grid.crs, transform=grid.transform,
                           compress="deflate", predictor=2, tiled=True) as dst:
            for i, (variant, code) in enumerate(reason_bands, 1):
                dst.write(code, i)
                dst.set_band_description(i, variant)
            dst.update_tags(reasons=json.dumps(REASONS))
    (out / f"{a.region}.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
