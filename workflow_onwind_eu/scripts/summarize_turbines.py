# SPDX-License-Identifier: MIT
"""Percentiles of the layers sampled at existing turbines (sample_turbines.py), per
jurisdiction. Usage: summarize_turbines.py <dir> [large]"""
import glob
import sys

import pandas as pd

d = pd.concat([pd.read_csv(f) for f in glob.glob(f"{sys.argv[1]}/*.csv")
               if not f.endswith("BE3.csv") and open(f).read(30).startswith("id")])
d = d.drop_duplicates(["country", "id"])
if len(sys.argv) > 2:  # large turbines only
    d = d[(d.height >= 100) | (d["rotor:diameter"] >= 80)]
q = lambda s, p: s.quantile(p)  # noqa: E731
rows = []
for j, g in list(d.groupby("jurisdiction")) + [(c + "*", g) for c, g in d.groupby("country")]:
    con = g[g.clc == 24]
    rows.append({"j": j, "n": len(g),
                 "slope90": q(g.slope_pct, .9), "slope95": q(g.slope_pct, .95), "slope99": q(g.slope_pct, .99),
                 "dw10": q(g.d_dwelling_m, .1), "dw25": q(g.d_dwelling_m, .25), "dw50": q(g.d_dwelling_m, .5),
                 "hab10": q(g.d_habitat_m, .1), "hab25": q(g.d_habitat_m, .25),
                 "cf1": q(g.cf_gwa, .01), "cf5": q(g.cf_gwa, .05),
                 "conif%": 100 * len(con) / len(g), 
                 "road_conif50": q(con.d_mainroad_m, .5) if len(con) else None,
                 "road_conif75": q(con.d_mainroad_m, .75) if len(con) else None,
                 "flood%": 100 * g.flood.mean(), "natura%": 100 * g.natura.mean()})
pd.set_option("display.width", 250)
print(pd.DataFrame(rows).set_index("j").round(2).to_string())
