# SPDX-License-Identifier: MIT
"""Share of existing large turbines (height >= 100 m or rotor >= 80 m) standing on land
the variant ``national`` counts as eligible, per jurisdiction, and the share each
criterion alone excludes. Applies the rules of config.yaml to the layer values sampled
at the turbines (sample_turbines.py). Not checked here: infrastructure setbacks, the
Walloon zoning corridors (BE-WAL), the residual allowance. Existing wind-farm sites
(existing_sites_m) make every existing turbine eligible: the share shown is before them.
Usage: turbines_on_eligible.py <samples dir> [--dwelling-m D] (D overrides every
jurisdiction's dwelling distance, for sensitivity)."""
import argparse
import glob
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
FOREST = {"none": [], "conifer": [24], "all": [23, 24, 25]}

ap = argparse.ArgumentParser()
ap.add_argument("samples")
ap.add_argument("--dwelling-m", type=float)
a = ap.parse_args()
cfg = yaml.safe_load(open(ROOT / "config.yaml"))
v, cc = cfg["variants"]["national"], cfg["corine"]

d = pd.concat([pd.read_csv(f) for f in glob.glob(f"{a.samples}/*.csv")
               if not f.endswith("BE3.csv") and open(f).read(30).startswith("id")])
d = d.drop_duplicates(["country", "id"])
d = d[(d.height >= 100) | (d["rotor:diameter"] >= 80)]
rows = []
for j, g in d.groupby("jurisdiction"):
    r = cfg["national_rules"][j]
    dw = a.dwelling_m if a.dwelling_m is not None else r["dwelling_m"]
    nat = [c for c in cc["natural_open"] if not (v.get("transitional_as_forest") and c == 29)]
    land = g.clc.isin(cc["unconditional"] + cc["agriculture"] + nat)
    near = g.d_mainroad_m <= v["forest_mainroad_m"]
    land |= g.clc.isin(FOREST[r["forest"]]) & near
    if v.get("transitional_as_forest"):
        land |= (g.clc == 29) & (r["forest"] != "none") & near
    fail = {"landcover": ~land,
            "settlement": g.get(f"d_settl_{v['settlement_min_ha']}ha_m", g.d_habitat_m)
                          <= r["settlement_m"] if v.get("settlement_min_ha") else g.d_habitat_m <= r["settlement_m"],
            "dwelling": (g["d_dwelling_reg_m"] if v.get("dwelling_registers") and
                         {j, j[:2]} & set(cfg["sources"].get("dwelling_points") or {}) and "d_dwelling_reg_m" in g
                         else g.get("d_dwelling_nat_m", g.d_dwelling_m)) <= dw,
            "navaid": g.d_navaid_m <= v["navaid_radius_m"] if "navaid_radius_m" in v and "d_navaid_m" in g
                      else pd.Series(False, index=g.index),
            "nature": g.nature_pa | (g.natura & (r["natura"] == "exclude")),
            "landscape": g.landscape & (r["landscape"] == "exclude"),
            "flood": g.flood & v.get("flood", True),
            "aviation": g.d_airport_m <= v["airport_radius_m"] if "airport_radius_m" in v else g.aviation,
            "radar": g.radar,
            "military": g.military.astype(bool) if v.get("military") and "military" in g
                        else pd.Series(False, index=g.index),
            "slope": g.slope_pct >= v["slope_pct_glo90"],
            "wind": g.cf_gwa < cfg["wind_screen"]["cf_min"]}
    anyfail = pd.concat(fail, axis=1).any(axis=1)
    rows.append({"j": j, "n": len(g), "dw_m": dw, "eligible%": 100 * (~anyfail).mean(),
                 **{k + "%": 100 * f.mean() for k, f in fail.items()},
                 "only_dwelling%": 100 * (fail["dwelling"] & ~pd.concat(
                     {k: f for k, f in fail.items() if k != "dwelling"}, axis=1).any(axis=1)).mean()})
pd.set_option("display.width", 250)
print(pd.DataFrame(rows).set_index("j").round(0).to_string())
