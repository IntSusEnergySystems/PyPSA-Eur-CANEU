# SPDX-License-Identifier: MIT
"""
Collect the per-region results and compare them with ENSPRESO onshore
(JRC109698, sheet "Wind Potential EU28 Full", potential capacity, all CF classes)
per NUTS2 and per country, and with the cap file used by the PatEx config
(data/onshore_wind_potential.csv).

Usage: python -I compare.py --results <dir> --enspreso <xlsx> --caps <csv> --out <dir>
"""

import argparse
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
ISO = {"Belgium": "BE", "Germany": "DE", "Denmark": "DK", "France": "FR", "Ireland": "IE",
       "Luxembourg": "LU", "Netherlands": "NL", "United Kingdom": "GB"}
SCEN = {"EU-Wide high restrictions": "enspreso_high", "Reference - Large turbines": "enspreso_ref",
        "EU-Wide low restrictions": "enspreso_low"}


def collect(results):
    rows = []
    for f in sorted(Path(results).glob("*.json")):
        r = json.loads(f.read_text())
        base = {"region": r["region"], "country": r["country"], "area_km2": r["area_km2"],
                "s0_pypsa_eur_km2": r.get("s0_pypsa_eur_km2")}
        for v, d in r["variants"].items():
            row = dict(base, variant=v, eligible_km2=list(d["ladder_km2"].values())[-1],
                       gross_gw=d.get("gross_mw", float("nan")) / 1e3,
                       net_gw=d.get("net_mw", float("nan")) / 1e3,
                       area_x5_gw=d["area_x_density_mw"]["enspreso"] / 1e3,
                       n_turbines=d.get("placement", {}).get("n_turbines"))
            row.update({f"ladder_{k}": x for k, x in d["ladder_km2"].items()})
            rows.append(row)
    return pd.DataFrame(rows)


def enspreso(path):
    d = pd.read_excel(path, sheet_name="Wind Potential EU28 Full")
    d = d[(d["Onshore Offshore"] == "Onshore") & (d["Measure"] == "Potential capacity")]
    d = d.assign(country=d["Country"].map(ISO), scen=d["Scenario"].map(SCEN))
    d = d.dropna(subset=["country"])
    return d.pivot_table(index=["country", "NUTS2 Region"], columns="scen", values="Value",
                         aggfunc="sum").reset_index().rename(columns={"NUTS2 Region": "region"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--enspreso", required=True)
    ap.add_argument("--caps", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    res = collect(a.results)
    res.to_csv(out / "regions_long.csv", index=False)
    wide = res.pivot_table(index=["country", "region", "area_km2", "s0_pypsa_eur_km2"],
                           columns="variant", values=["eligible_km2", "gross_gw", "net_gw", "area_x5_gw"])
    wide.columns = [f"{v}_{c}" for c, v in wide.columns]
    wide = wide.reset_index()
    wide["pypsa_eur_s0_gw"] = wide["s0_pypsa_eur_km2"] * 3 / 1e3
    ens = enspreso(a.enspreso)
    nuts = wide[wide.region != "BE3"].merge(ens.drop(columns="country"), on="region", how="left")
    nuts.to_csv(out / "nuts2_comparison.csv", index=False, float_format="%.3f")

    cols = [c for c in nuts.columns if c.endswith(("_gw", "_km2")) or c.startswith("enspreso")]
    ctry = nuts.groupby("country")[cols].sum(min_count=1)
    caps = pd.read_csv(a.caps).set_index("country")["cap_gw"]
    ctry["model_cap_gw"] = caps.reindex(ctry.index)
    ens_c = ens.groupby("country")[["enspreso_high", "enspreso_ref", "enspreso_low"]].sum()
    for c in ens_c:
        ctry[c] = ens_c[c].reindex(ctry.index)   # country totals also for unmatched NUTS2 codes
    ctry.loc["NWE9"] = ctry.sum(min_count=1)
    ctry.to_csv(out / "country_comparison.csv", float_format="%.2f")

    wal = wide[wide.region == "BE3"]
    ens_wal = ens[ens.region.str.startswith("BE3")][["enspreso_high", "enspreso_ref", "enspreso_low"]].sum()
    (out / "wallonia.json").write_text(json.dumps(
        {"this_method": wal.to_dict("records"), "enspreso_be3": ens_wal.round(3).to_dict()}, indent=1))
    show = ["walloon_net_gw", "generic_net_gw", "walloon_area_x5_gw", "generic_area_x5_gw",
            "pypsa_eur_s0_gw", "enspreso_ref", "enspreso_high", "enspreso_low", "model_cap_gw"]
    print(ctry[[c for c in show if c in ctry]].round(1).to_string())
    print(json.dumps(json.loads((out / "wallonia.json").read_text()), indent=1))
