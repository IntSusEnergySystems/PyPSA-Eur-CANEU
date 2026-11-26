# SPDX-License-Identifier: MIT
"""Dwelling points from national registers, for the dwelling distance of the national
variant (sources.dwelling_points in config.yaml). Output: resources/dwellings/<key>.parquet,
columns x, y (EPSG:3035), one row per distinct position (rounded to 1 m).

  nl  <lvbag-extract-nl.zip>   Kadaster BAG extract: verblijfsobjecten whose current
                               record (no eindGeldigheid) has gebruiksdoel woonfunctie and
                               status "in gebruik" (incl. niet ingemeten / verbouwing);
                               point geometry (EPSG:28992). Parallel over the XML files.
  vlg <GRAR.zip>               Digitaal Vlaanderen GRAR: every address with status
                               InGebruik (no use class in the register: every address, as
                               the ICAR address points of the Walloon workflow).
  wal <icar_adpt_csv.zip>      SPW ICAR address points (CC BY 4.0): every address with
                               coordinates, validated or not (ADR_VALIDE O / N), as the
                               ICAR layer pypsa-wal's workflow_onwind_wal uses (1.52 M
                               distinct positions).
  osm <file.geojsonseq> <key>  OpenStreetMap objects with addr:housenumber (osmium export,
                               points and polygons; polygon centroids).
  osm_bld <bld.geojsonseq> <addr.geojsonseq> <key>
                               OSM building footprints (with building tag) and address
                               nodes joined to the footprint containing them, for a
                               dwelling layer by building type (Denmark, 2026-11-26).
  osm_select <key>             dwelling points from <key>_addr.parquet (address on a
                               house-sized footprint of a residential or untagged type,
                               --min-m2 / --max-m2) -> <key>.parquet
  filter <key> <ISO2>          drop the points within --radius m (default 30) of an existing
                               wind turbine (data/wind_turbines/<ISO2>.csv): address
                               registers give turbines their own address (Denmark: 60 % of the
                               turbines have an address point within 30 m, median 8 m;
                               NL, Flanders, LU: 0-1 %).

Usage: prepare_dwellings.py <kind> <input> [key] [--out resources/dwellings] [--procs N]"""
import argparse
import io
import json
import re
import zipfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
NL_STATUS = {"Verblijfsobject in gebruik", "Verblijfsobject in gebruik (niet ingemeten)",
             "Verbouwing verblijfsobject"}
OBJ = re.compile(rb"<Objecten:Verblijfsobject>(.*?)</Objecten:Verblijfsobject>", re.S)
POS = re.compile(rb"<Objecten:punt>.*?<gml:pos>([-0-9.]+) ([-0-9.]+)", re.S)
USE = re.compile(rb"<Objecten:gebruiksdoel>([^<]+)</Objecten:gebruiksdoel>")
STA = re.compile(rb"<Objecten:status>([^<]+)</Objecten:status>")


def save(x, y, crs, key, out):
    x, y = Transformer.from_crs(crs, 3035, always_xy=True).transform(np.asarray(x, float), np.asarray(y, float))
    d = pd.DataFrame({"x": np.round(x), "y": np.round(y)}).drop_duplicates()
    out.mkdir(parents=True, exist_ok=True)
    d.to_parquet(out / f"{key}.parquet", index=False)
    print(f"{key}: {len(d)} distinct dwelling positions -> {out / f'{key}.parquet'}")


def nl(path, out, procs):
    with zipfile.ZipFile(path) as zo:
        inner = next(n for n in zo.namelist() if "VBO" in n and n.endswith(".zip"))
        # inner zip of the VBO files, extracted once (workers read their members from it)
        tmp = out / "_vbo.zip"
        out.mkdir(parents=True, exist_ok=True)
        with zo.open(inner) as src, open(tmp, "wb") as dst:
            while chunk := src.read(1 << 24):
                dst.write(chunk)
    with zipfile.ZipFile(tmp) as zi:
        members = [n for n in zi.namelist() if n.endswith(".xml")]
    xs, ys = [], []
    with Pool(procs) as pool:
        for x, y in pool.imap_unordered(nl_file_local, [(str(tmp), m) for m in members], chunksize=4):
            xs += x
            ys += y
    tmp.unlink()
    save(xs, ys, 28992, "NL", out)


def nl_file_local(args):
    tmp, member = args
    with zipfile.ZipFile(tmp) as zi:
        data = zi.read(member)
    xs, ys = [], []
    for m in OBJ.finditer(data):
        o = m.group(1)
        if b"<Historie:eindGeldigheid>" in o:
            continue
        st = STA.search(o)
        if not st or st.group(1).decode() not in NL_STATUS:
            continue
        if not any(u.group(1) == b"woonfunctie" for u in USE.finditer(o)):
            continue
        p = POS.search(o)
        if p:
            xs.append(float(p.group(1)))
            ys.append(float(p.group(2)))
    return xs, ys


def vlg(path, out):
    import pyogrio
    with zipfile.ZipFile(path) as z:
        shp = next(n for n in z.namelist() if n.endswith("Shapefile/Adres.shp"))
    df = pyogrio.read_dataframe(f"/vsizip/{path}/{shp}", columns=["status"])
    df = df[df["status"] == "InGebruik"]
    save(df.geometry.x, df.geometry.y, df.crs, "BE-VLG", out)


def wal(path, out):
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        d = pd.read_csv(z.open(name), sep=";", usecols=["X", "Y"], dtype=str)
    x = pd.to_numeric(d.X.str.replace(",", "."), errors="coerce")
    y = pd.to_numeric(d.Y.str.replace(",", "."), errors="coerce")
    ok = x.notna() & y.notna()
    save(x[ok], y[ok], 31370, "BE-WAL", out)


def osm(path, key, out):
    from shapely.geometry import shape
    xs, ys = [], []
    with open(path, "rb") as f:
        for line in f:
            line = line.lstrip(b"\x1e").strip()
            if not line:
                continue
            g = json.loads(line)["geometry"]
            if g["type"] == "Point":
                x, y = g["coordinates"][:2]
            else:
                c = shape(g).centroid
                x, y = c.x, c.y
            xs.append(x)
            ys.append(y)
    save(xs, ys, 4326, key, out)


def osm_buildings(bld_path, addr_path, key, out):
    """Building footprints and address nodes of an OSM extract (osmium export), for a
    dwelling layer by building type: <key>_bld.parquet (centroid x, y in EPSG:3035,
    building tag, footprint m2, own address yes/no) and <key>_addr.parquet (address
    node x, y, building tag of the footprint that contains it, else "none")."""
    import geopandas as gpd
    import pyogrio
    cols = [c for c in pyogrio.read_info(bld_path)["fields"] if c in ("building", "addr:housenumber")]
    b = pyogrio.read_dataframe(bld_path, columns=cols)
    b = b[b.geometry.geom_type.isin(["Polygon", "MultiPolygon"])].to_crs(3035)
    c = b.geometry.centroid
    bd = pd.DataFrame({"x": c.x.round(), "y": c.y.round(), "building": b["building"].fillna("yes"),
                       "area_m2": b.area.round(), "has_addr": b.get("addr:housenumber", pd.Series(index=b.index)).notna()})
    out.mkdir(parents=True, exist_ok=True)
    bd.to_parquet(out / f"{key}_bld.parquet", index=False)
    print(f"{key}: {len(bd)} building footprints")
    print(bd.groupby("building").agg(n=("x", "size"), addr=("has_addr", "sum"),
                                     med_m2=("area_m2", "median")).sort_values("n", ascending=False).head(30).to_string())
    a = pyogrio.read_dataframe(addr_path, columns=[])
    a = a[a.geometry.geom_type == "Point"].to_crs(3035)
    b["area_m2"] = b.area.round()
    j = gpd.sjoin(a, b[["building", "area_m2", "geometry"]], how="left", predicate="within")
    j = j[~j.index.duplicated()]
    ad = pd.DataFrame({"x": j.geometry.x.round(), "y": j.geometry.y.round(),
                       "building": j["building"].fillna("none"), "area_m2": j["area_m2"]})
    ad.to_parquet(out / f"{key}_addr.parquet", index=False)
    print(f"{key}: {len(ad)} address nodes; by building type of the footprint:")
    print(ad["building"].value_counts().head(30).to_string())


# building tags that are not dwellings (OSM wiki "Key:building"; Danish extract 2026-11)
NON_RESIDENTIAL = {"industrial", "farm_auxiliary", "slurry_tank", "shed", "garage", "garages", "barn",
                   "silo", "greenhouse", "commercial", "retail", "warehouse", "church", "school",
                   "office", "service", "carport", "roof", "hut", "construction", "kindergarten",
                   "university", "hospital", "supermarket", "hotel", "bunker", "stable", "cowshed",
                   "transformer_tower", "power", "sports_centre", "chapel", "public", "civic"}


def osm_select(key, out, min_m2, max_m2):
    """Dwelling points from <key>_addr.parquet: address nodes on a building footprint
    (addresses on open ground are plots, turbine sites, technical installations), not of a
    non-residential building type, footprint between min_m2 and max_m2 (house-sized:
    excludes sheds and barns / agricultural halls; the latter are untagged in 81 % of the
    Danish footprints). Calibration on the Danish 4 x height rule: see config.yaml."""
    a = pd.read_parquet(out / f"{key}_addr.parquet")
    m = (a.building != "none") & ~a.building.isin(NON_RESIDENTIAL) & a.area_m2.between(min_m2, max_m2)
    d = a.loc[m, ["x", "y"]].drop_duplicates()
    d.to_parquet(out / f"{key}.parquet", index=False)
    print(f"{key}: {len(d)} dwelling positions of {len(a)} address nodes ({min_m2:.0f}-{max_m2:.0f} m2 footprints)")


def drop_near_turbines(key, iso, radius, out):
    from scipy.spatial import cKDTree
    d = pd.read_parquet(out / f"{key}.parquet")
    t = pd.read_csv(ROOT / "data" / "wind_turbines" / f"{iso}.csv")
    x, y = Transformer.from_crs(4326, 3035, always_xy=True).transform(t["::lon"].to_numpy(), t["::lat"].to_numpy())
    near = cKDTree(np.c_[x, y]).query(d[["x", "y"]].to_numpy(), distance_upper_bound=radius)[0] <= radius
    d[~near].to_parquet(out / f"{key}.parquet", index=False)
    print(f"{key}: {int(near.sum())} points within {radius:.0f} m of a turbine dropped, {int((~near).sum())} kept")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["nl", "vlg", "wal", "osm", "osm_bld", "osm_select", "filter"])
    ap.add_argument("input")
    ap.add_argument("key", nargs="?")
    ap.add_argument("key2", nargs="?")
    ap.add_argument("--out", default=str(ROOT / "resources" / "dwellings"))
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--radius", type=float, default=30.0)
    ap.add_argument("--min-m2", type=float, default=40.0)
    ap.add_argument("--max-m2", type=float, default=500.0)
    a = ap.parse_args()
    out = Path(a.out)
    if a.kind == "nl":
        nl(a.input, out, a.procs)
    elif a.kind == "vlg":
        vlg(a.input, out)
    elif a.kind == "wal":
        wal(a.input, out)
    elif a.kind == "osm_select":
        osm_select(a.input, out, a.min_m2, a.max_m2)
    elif a.kind == "osm_bld":
        osm_buildings(a.input, a.key, a.key2, out)
    elif a.kind == "osm":
        osm(a.input, a.key, out)
    else:
        drop_near_turbines(a.input, a.key, a.radius, out)


if __name__ == "__main__":
    main()
