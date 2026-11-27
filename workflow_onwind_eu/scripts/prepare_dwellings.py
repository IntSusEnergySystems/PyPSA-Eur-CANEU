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
                               OSM building footprints (building tag, m2, own address,
                               address nodes inside), for a dwelling layer by building
                               type (Denmark 2026-11-26, every country 2026-11-26).
  osm_select <key>             dwelling points from <key>_bld.parquet (house-sized footprint,
                               --min-m2 / --max-m2, not a non-residential type; --mode addr:
                               with an address, addr_res: or a residential tag, all) -> <key>.parquet
  osm_check <key> <ISO2>       share of the large existing turbines near a dwelling, per mode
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


def read_pg(path, batch):
    """Chunks (geometry array EPSG:4326, tags Series of JSON text) of an osmium export in
    PostgreSQL COPY format (-f pg: hex WKB, then the tags kept by the export config)."""
    import csv
    import shapely
    for t in pd.read_csv(path, sep="\t", header=None, quoting=csv.QUOTE_NONE, dtype=str,
                         chunksize=batch, na_filter=False):
        yield shapely.from_wkb(t[0].to_numpy()), (t[t.columns[-1]] if t.shape[1] > 1 else None)


def osm_buildings(bld_path, addr_path, key, out, batch=1_000_000):
    """Building footprints and address nodes of an OSM extract (osmium export -f pg,
    tags building and addr:housenumber only), for a dwelling layer by building type:
    <key>_bld.parquet, one row per footprint: centroid x, y (EPSG:3035), building tag,
    footprint m2, own address (addr:housenumber on the footprint), n_addr = address nodes
    inside it. Read in chunks without GDAL (its GeoJSONSeq reader kept every OSM tag in
    memory: > 15 GB for Bulgaria, 2026-11-26)."""
    import shapely
    tr = Transformer.from_crs(4326, 3035, always_xy=True)
    proj = lambda g: shapely.transform(g, lambda c: np.c_[tr.transform(c[:, 0], c[:, 1])])
    apts = np.concatenate([proj(g[shapely.get_type_id(g) == 0]) for g, _ in read_pg(addr_path, batch)])
    atree = shapely.STRtree(apts)
    print(f"{key}: {len(apts)} address nodes")
    parts, n_in = [], 0
    for g, tags in read_pg(bld_path, batch):
        poly = np.isin(shapely.get_type_id(g), [3, 6])
        g, tags = proj(g[poly]), tags[poly]
        c = shapely.centroid(g)
        # address nodes inside each footprint
        ib, ia = atree.query(g, predicate="contains")
        n_in += len(np.unique(ia))
        parts.append(pd.DataFrame({
            "x": np.round(shapely.get_x(c)), "y": np.round(shapely.get_y(c)),
            "building": tags.str.extract(r'"building"\s*:\s*"([^"]*)"')[0].fillna("yes").to_numpy(),
            "area_m2": np.round(shapely.area(g)).astype("float32"),
            "has_addr": tags.str.contains('"addr:housenumber"', regex=False).to_numpy(),
            "n_addr": np.bincount(ib, minlength=len(g)).astype("int32")}))
        parts[-1]["building"] = parts[-1]["building"].astype("category")
    bd = pd.concat(parts, ignore_index=True)
    bd["building"] = bd["building"].astype("category")
    out.mkdir(parents=True, exist_ok=True)
    bd.to_parquet(out / f"{key}_bld.parquet", index=False)
    print(f"{key}: {len(bd)} building footprints, {n_in} address nodes on a footprint "
          f"({100 * n_in / max(len(apts), 1):.0f} %), footprints with an address "
          f"{100 * ((bd.n_addr > 0) | bd.has_addr).mean():.0f} %")
    print(bd.groupby("building", observed=True).agg(
        n=("x", "size"), addr=("has_addr", "sum"), addr_nodes=("n_addr", "sum"),
        med_m2=("area_m2", "median")).sort_values("n", ascending=False).head(25).to_string())


# building tags that are not dwellings (OSM wiki "Key:building"; Danish extract 2026-11)
NON_RESIDENTIAL = {"industrial", "farm_auxiliary", "slurry_tank", "shed", "garage", "garages", "barn",
                   "silo", "greenhouse", "commercial", "retail", "warehouse", "church", "school",
                   "office", "service", "carport", "roof", "hut", "construction", "kindergarten",
                   "university", "hospital", "supermarket", "hotel", "bunker", "stable", "cowshed",
                   "transformer_tower", "power", "sports_centre", "chapel", "public", "civic"}


# building tags of dwellings (OSM wiki "Key:building", accommodation)
RESIDENTIAL = {"house", "detached", "residential", "apartments", "semidetached_house", "terrace",
               "bungalow", "farm", "dormitory", "cabin", "semi"}
MODES = ("addr", "addr_res", "all")


def osm_dwellings(b, mode, min_m2, max_m2):
    """Mask of the footprints taken as dwellings. Always: house-sized (min_m2 - max_m2:
    excludes sheds, garages and agricultural halls) and not of a non-residential type.
    mode addr: with an address (on the footprint or an address node inside it; Denmark
    2026-11-26); addr_res: addr, or a residential building tag; all: every such footprint
    (untagged ones included)."""
    m = ~b.building.isin(NON_RESIDENTIAL) & b.area_m2.between(min_m2, max_m2)
    addr = b.has_addr | (b.n_addr > 0)
    if mode == "addr":
        return m & addr
    if mode == "addr_res":
        return m & (addr | b.building.isin(RESIDENTIAL))
    return m


def osm_select(key, out, min_m2, max_m2, mode="addr"):
    """Dwelling points (footprint centroids) from <key>_bld.parquet, see osm_dwellings.
    Calibration on the existing turbines: osm_check and config.yaml."""
    b = pd.read_parquet(out / f"{key}_bld.parquet")
    d = b.loc[osm_dwellings(b, mode, min_m2, max_m2), ["x", "y"]].drop_duplicates()
    d.to_parquet(out / f"{key}.parquet", index=False)
    print(f"{key}: {len(d)} dwelling positions of {len(b)} footprints (mode {mode}, "
          f"{min_m2:.0f}-{max_m2:.0f} m2)")


def large_turbines(iso):
    """x, y (EPSG:3035) of the large OSM turbines of a country (height >= 100 m or rotor
    >= 80 m, as scripts/sample_turbines.py)."""
    t = pd.read_csv(ROOT / "data" / "wind_turbines" / f"{iso}.csv", dtype=str)
    num = lambda s: pd.to_numeric(s.str.extract(r"([0-9]+(?:\.[0-9]+)?)")[0], errors="coerce")
    big = (num(t["height"]) >= 100) | (num(t["rotor:diameter"]) >= 80)
    t = t[big.fillna(False)]
    return np.c_[Transformer.from_crs(4326, 3035, always_xy=True).transform(
        t["::lon"].astype(float).to_numpy(), t["::lat"].astype(float).to_numpy())]


def osm_check(key, iso, out, min_m2, max_m2, dists):
    """Calibration table: per mode, number of dwellings, and share of the large existing
    turbines with >= 1 / >= 2 dwellings within each distance (where the law sets a
    minimum distance to dwellings the share should be small; the owner's house is often
    exempt, hence >= 2)."""
    from scipy.spatial import cKDTree
    b = pd.read_parquet(out / f"{key}_bld.parquet")
    xy = large_turbines(iso)
    rows = []
    for mode in MODES:
        p = b.loc[osm_dwellings(b, mode, min_m2, max_m2), ["x", "y"]].drop_duplicates().to_numpy()
        d, _ = cKDTree(p).query(xy, k=2) if len(p) > 1 else (np.full((len(xy), 2), np.inf), None)
        r = {"key": key, "mode": mode, "dwellings": len(p), "turbines": len(xy),
             "median_m": float(np.median(d[:, 0])) if len(xy) else np.nan}
        for D in dists:
            r[f"{D:.0f}m_1"] = 100 * float((d[:, 0] <= D).mean()) if len(xy) else np.nan
            r[f"{D:.0f}m_2"] = 100 * float((d[:, 1] <= D).mean()) if len(xy) else np.nan
        rows.append(r)
    t = pd.DataFrame(rows)
    out.joinpath("checks").mkdir(exist_ok=True)
    t.to_csv(out / "checks" / f"{key}.csv", index=False)
    print(t.round(1).to_string(index=False))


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
    ap.add_argument("kind", choices=["nl", "vlg", "wal", "osm", "osm_bld", "osm_select", "osm_check", "filter"])
    ap.add_argument("input")
    ap.add_argument("key", nargs="?")
    ap.add_argument("key2", nargs="?")
    ap.add_argument("--out", default=str(ROOT / "resources" / "dwellings"))
    ap.add_argument("--procs", type=int, default=4)
    ap.add_argument("--radius", type=float, default=30.0)
    ap.add_argument("--min-m2", type=float, default=40.0)
    ap.add_argument("--max-m2", type=float, default=500.0)
    ap.add_argument("--mode", choices=MODES, default="addr")
    ap.add_argument("--dists", type=float, nargs="+", default=[300, 400, 500, 700, 1000])
    a = ap.parse_args()
    out = Path(a.out)
    if a.kind == "nl":
        nl(a.input, out, a.procs)
    elif a.kind == "vlg":
        vlg(a.input, out)
    elif a.kind == "wal":
        wal(a.input, out)
    elif a.kind == "osm_select":
        osm_select(a.input, out, a.min_m2, a.max_m2, a.mode)
    elif a.kind == "osm_check":
        osm_check(a.input, a.key, out, a.min_m2, a.max_m2, a.dists)
    elif a.kind == "osm_bld":
        osm_buildings(a.input, a.key, a.key2, out)
    elif a.kind == "osm":
        osm(a.input, a.key, out)
    else:
        drop_near_turbines(a.input, a.key, a.radius, out)


if __name__ == "__main__":
    main()
