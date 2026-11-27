# SPDX-License-Identifier: MIT
"""Calibration of the GHSL dwelling proxy (settlements.dwelling_min_m2) on existing
turbines. sample_turbines.py records, at each turbine, the largest residential built-up
surface (GHSL total - non-residential, m2 per 100 m cell of the region grid, economic
zones excluded) within 500 m. A dwelling threshold T places the turbine within 500 m of
a dwelling when that maximum is >= T. Where the law forbids turbines within 500 m of
habitations (FR, Code de l'environnement L.515-44), the share should be close to 0.
Prints that share per jurisdiction, large turbines (height >= 100 m or rotor >= 80 m).
Usage: dwelling_threshold.py <samples dir>"""
import glob
import sys

import pandas as pd

T = [375, 500, 750, 1000, 1250, 1500, 2000, 2500, 3000]
s = pd.concat([pd.read_csv(f) for f in glob.glob(f"{sys.argv[1]}/*.csv")
               if not f.endswith("BE3.csv") and open(f).read(30).startswith("id")])
s = s.drop_duplicates(["country", "id"])
s = s[(s.height >= 100) | (s["rotor:diameter"] >= 80)]
rows = [{"j": j, "n": len(g), **{f"T{t}": 100 * (g.max_resid_500m >= t).mean() for t in T}}
        for j, g in list(s.groupby("jurisdiction")) + [("ALL", s)]]
pd.set_option("display.width", 250)
print("% of large turbines within 500 m of a cell with >= T m2 residential built-up")
print(pd.DataFrame(rows).set_index("j").round(0).to_string())
