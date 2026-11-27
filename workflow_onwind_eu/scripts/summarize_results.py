# SPDX-License-Identifier: MIT
"""Structured summary of a run of region_potential.py (one JSON per NUTS2 region), for
maps and for the cap file (scripts/update_onshore_wind_potential.py --onwind-eu).

Writes <results>/summary/:
  regions.csv     one row per region and variant: rule (jurisdiction, distances, forest,
                  Natura, landscape), area, eligible land after each ladder step (km2),
                  area of each exclusion family (km2), turbines, parks, gross / net MW
  countries.csv   one row per country and variant: area, eligible km2 and %, turbines,
                  gross / net GW; with the ENSPRESO 1 reference (JRC109698), the
                  ENSPRESO 2 reference / high-500 m (JRC144438) where given
  summary.gpkg    layer "regions": the region polygons (EPSG:3035) with the main columns
                  of regions.csv per variant (wide: <column>_<variant>); layer
                  "turbines_<variant>": the placed turbine positions
  README.txt      run, variants, columns, sources

The whole-Wallonia calibration region BE3 is left out of the country totals.

Usage: summarize_results.py --results results/eu_v12 [--variants national national_noforest]
       [--enspreso1 <ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX>] [--enspreso2 <wind_onshore_NUTS.gpkg>]
       [--no-turbines]"""
import argparse
import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
E1_ISO = {"Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY",
          "Czech Republic": "CZ", "Denmark": "DK", "Estonia": "EE", "Finland": "FI",
          "France": "FR", "Germany": "DE", "Greece": "GR", "Hungary": "HU", "Ireland": "IE",
          "Italy": "IT", "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT",
          "Netherlands": "NL", "Poland": "PL", "Portugal": "PT", "Romania": "RO",
          "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
          "United Kingdom": "GB"}


def region_rows(results, variants):
    rows = []
    for f in sorted(Path(results).glob("*.json")):
        r = json.loads(f.read_text())
        for v, d in r["variants"].items():
            if variants and v not in variants:
                continue
            row = {"region": r["region"], "country": r["country"], "variant": v,
                   "area_km2": r["area_km2"], **{f"rule_{k}": x for k, x in (d.get("rule") or {}).items()},
                   **{f"ladder_{k}_km2": x for k, x in d["ladder_km2"].items()},
                   **{f"excl_{k}_km2": x for k, x in d["family_km2"].items()},
                   "n_turbines": d["placement"]["n_turbines"], "n_parks": d["placement"]["n_parks"],
                   "gross_mw": d["gross_mw"], "net_mw": d["net_mw"]}
            row["eligible_km2"] = d["ladder_km2"]["S7_wind"]
            rows.append(row)
    return pd.DataFrame(rows)


def enspreso1(xlsx):
    d = pd.read_excel(xlsx, sheet_name="Wind Potential EU28 Full")
    d = d[(d["Onshore Offshore"] == "Onshore") & (d["Measure"] == "Potential capacity")
          & (d["Scenario"] == "Reference - Large turbines")]
    return d.groupby("Country")["Value"].sum().rename(index=E1_ISO).rename("enspreso1_ref_gw")


def enspreso2(gpkg):
    g = gpd.read_file(gpkg, ignore_geometry=True)
    g = g[g["LEVL_CODE"] == 0]
    s = g.set_index("NUTS_ID")
    s.index = s.index.str.replace("EL", "GR").str.replace("UK", "GB")
    out = pd.DataFrame({"enspreso2_ref_gw": s["ref_MW"] / 1e3})
    if "high_MW" in s:
        out["enspreso2_high500_gw"] = s["high_MW"] / 1e3
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--variants", nargs="+")
    ap.add_argument("--enspreso1")
    ap.add_argument("--enspreso2")
    ap.add_argument("--no-turbines", action="store_true")
    a = ap.parse_args()
    res = Path(a.results)
    out = res / "summary"
    out.mkdir(exist_ok=True)
    reg = region_rows(res, a.variants)
    reg.to_csv(out / "regions.csv", index=False)

    tot = reg[reg.region != "BE3"].groupby(["country", "variant"]).agg(
        area_km2=("area_km2", "sum"), eligible_km2=("eligible_km2", "sum"),
        n_turbines=("n_turbines", "sum"), gross_mw=("gross_mw", "sum"), net_mw=("net_mw", "sum"))
    tot["eligible_pct"] = 100 * tot.eligible_km2 / tot.area_km2
    tot["gross_gw"], tot["net_gw"] = tot.pop("gross_mw") / 1e3, tot.pop("net_mw") / 1e3
    tot = tot.reset_index()
    refs = []
    if a.enspreso1:
        refs.append(enspreso1(a.enspreso1))
    if a.enspreso2:
        refs.append(enspreso2(a.enspreso2))
    for ref in refs:
        tot = tot.merge(ref, left_on="country", right_index=True, how="left")
    tot.round(3).to_csv(out / "countries.csv", index=False)

    geo = gpd.read_file(ROOT / "resources" / "regions.gpkg")[["region", "geometry"]]
    main_cols = ["eligible_km2", "n_turbines", "net_mw"]
    wide = reg.pivot_table(index="region", columns="variant", values=main_cols)
    wide.columns = [f"{c}_{v}" for c, v in wide.columns]
    first = reg.drop_duplicates("region").set_index("region")
    keep = ["country", "area_km2"] + [c for c in first if c.startswith("rule_")]
    g = geo.merge(first[keep], left_on="region", right_index=True).merge(
        wide, left_on="region", right_index=True)
    for v in reg.variant.unique():
        g[f"net_mw_per_km2_{v}"] = g[f"net_mw_{v}"] / g["area_km2"]
    gp = out / "summary.gpkg"
    gp.unlink(missing_ok=True)
    g.to_file(gp, layer="regions", driver="GPKG")
    if not a.no_turbines:
        for v in reg.variant.unique():
            parts = []
            for f in sorted(res.glob(f"*_{v}_turbines.csv")):
                r = f.name[: -len(f"_{v}_turbines.csv")]
                if r == "BE3":
                    continue
                t = pd.read_csv(f)
                t["region"] = r
                parts.append(t)
            if parts:
                t = pd.concat(parts, ignore_index=True)
                gpd.GeoDataFrame(t[["region"]], geometry=gpd.points_from_xy(t.x, t.y), crs=3035) \
                    .to_file(gp, layer=f"turbines_{v}", driver="GPKG")
    (out / "README.txt").write_text(
        f"Summary of {res} (scripts/summarize_results.py, {date.today()}).\n"
        f"Variants: {', '.join(reg.variant.unique())} (config.yaml variants; rules per region in rule_*).\n"
        "regions.csv: per region and variant; ladder_S1..S7_km2 = eligible land after each step "
        "(S1 land cover, S2 setbacks, S3 nature, S4 landscape, S5 risk, S6 servitudes incl. "
        "military, S7 wind); excl_*_km2 = area of each exclusion family inside the region; "
        "net_mw = turbines x 4 MW x 0.9 x 0.85.\n"
        "countries.csv: country totals (BE3, the whole-Wallonia calibration region, left out); "
        "enspreso1_ref_gw = JRC109698 'Reference - Large turbines' (sum of NUTS2 and CF classes); "
        "enspreso2_* = JRC144438 (2026) NUTS0 reference / high 500 m.\n"
        "summary.gpkg (EPSG:3035): layer regions (polygons, wide columns <name>_<variant>), "
        "layers turbines_<variant> (placed turbine positions).\n")
    print(tot[["country", "variant", "eligible_pct", "net_gw"]].pivot(
        index="country", columns="variant", values="net_gw").round(1).to_string())
    print(f"-> {out}")


if __name__ == "__main__":
    main()
