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
  osm <file.geojsonseq> <key>  OpenStreetMap objects with addr:housenumber (osmium export,
                               points and polygons; polygon centroids).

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["nl", "vlg", "osm"])
    ap.add_argument("input")
    ap.add_argument("key", nargs="?")
    ap.add_argument("--out", default=str(ROOT / "resources" / "dwellings"))
    ap.add_argument("--procs", type=int, default=4)
    a = ap.parse_args()
    out = Path(a.out)
    if a.kind == "nl":
        nl(a.input, out, a.procs)
    elif a.kind == "vlg":
        vlg(a.input, out)
    else:
        osm(a.input, a.key, out)


if __name__ == "__main__":
    main()
