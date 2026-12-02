# SPDX-License-Identifier: MIT
"""
Growth of the cross-border NTCs per border, from ENTSO-E's own reference grids
(``interconnection_limits``, context for its ``factor``).

    python scripts/interconnection_ntc_growth.py [--borders-from compose_network_<h>.log]

- 2025 and 2030 / 2035 / 2040 / 2050: TYNDP 2026 scenarios reference grid
  (``data/interconnection_ntc/tyndp2026_ReferenceGrid_Electricity.xlsx``): the "2025TY"
  direct / indirect NTC columns (the same on every sheet) and "Summary Direction 1 / 2"
  of each year's sheet (2025 grid + reference-grid projects of that year).
- plan for 2025 made in 2020: TYNDP 2020 scenario datafile, sheet ``Line``, reference
  grid, National Trends, 2025, export / import capacity
  (``data/interconnection_ntc/tyndp2020_TYNDP-2020-Scenario-Datafile.xlsx``): the
  delivery ratio = NTC 2025 (TYNDP 2026) / plan 2025 (TYNDP 2020).

Zones → countries as ``update_interconnection_ntc.py`` (UKNI → IE); rows inside a country
dropped; per border the larger of the two summed directions (as ``direction: max``).
No ENTSO-E file reached has 2020 NTCs (README in ``data/interconnection_ntc/``).
"""

import argparse
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "interconnection_ntc"


def country(zone: str) -> str:
    zone = zone.strip()
    return "IE" if zone == "UKNI" else {"UK": "GB"}.get(zone[:2], zone[:2])


def per_border(df: pd.DataFrame, col1: str, col2: str) -> pd.Series:
    zones = df["Border"].astype(str).str.split("-", expand=True)
    c0, c1 = zones[0].map(country), zones[1].map(country)
    rows = []
    for a, b, u, v in zip(c0, c1, df[col1].abs(), df[col2].abs()):
        if a == b:
            continue
        rows.append((a, b, u, v) if a < b else (b, a, v, u))
    t = pd.DataFrame(rows, columns=["c0", "c1", "d1", "d2"]).groupby(["c0", "c1"]).sum()
    s = t.max(axis=1)
    s.index = [f"{a}-{b}" for a, b in s.index]
    return s


def table() -> pd.DataFrame:
    x = pd.ExcelFile(DATA / "tyndp2026_ReferenceGrid_Electricity.xlsx")
    s30 = x.parse("Year_2030")
    direct = next(c for c in s30.columns if "Direct NTC" in str(c))
    indirect = next(c for c in s30.columns if "Indirect NTC" in str(c))
    out = {"2025": per_border(s30, direct, indirect)}
    for y in (2030, 2035, 2040, 2050):
        out[str(y)] = per_border(x.parse(f"Year_{y}"), "Summary Direction 1",
                                 "Summary Direction 2")
    line = pd.read_excel(DATA / "tyndp2020_TYNDP-2020-Scenario-Datafile.xlsx",
                         sheet_name="Line")
    line = line[(line["Case"] == "Reference Grid") & (line["Year"] == 2025)
                & (line["Scenario"] == "National Trends")
                & line["Parameter"].isin(["Export Capacity", "Import Capacity"])]
    line = line[line["Climate Year"] == line["Climate Year"].iloc[0]]
    plan = line.pivot_table(index="Node/Line", columns="Parameter", values="Value",
                            aggfunc="first").reset_index().rename(
        columns={"Node/Line": "Border"})
    out["plan2025_tyndp2020"] = per_border(plan, "Export Capacity", "Import Capacity")
    t = pd.DataFrame(out)
    t["growth_25_30"] = (t["2030"] / t["2025"]) ** (1 / 5) - 1
    t["growth_30_40"] = (t["2040"] / t["2030"]) ** (1 / 10) - 1
    t["x2040_2030"] = t["2040"] / t["2030"]
    t["x2050_2030"] = t["2050"] / t["2030"]
    t["delivery_2025"] = t["2025"] / t["plan2025_tyndp2020"]
    return t


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--borders-from", help="compose_network log: keep its borders")
    args = parser.parse_args()
    t = table()
    if args.borders_from:
        text = Path(args.borders_from).read_text()
        t = t[t.index.isin(re.findall(r"^([A-Z]{2}-[A-Z]{2}) ", text, re.M))]
    pd.set_option("display.width", 200, "display.max_rows", 200)
    print(t.round(3).to_string())
    tot = t[["2025", "2030", "2035", "2040", "2050", "plan2025_tyndp2020"]].sum()
    print(f"\nall borders [MW]: {tot.round(0).to_dict()}")
    print(f"growth per year: 2025-30 {(tot['2030'] / tot['2025']) ** 0.2 - 1:.3f}, "
          f"2030-40 {(tot['2040'] / tot['2030']) ** 0.1 - 1:.3f}, "
          f"2040-50 {(tot['2050'] / tot['2040']) ** 0.1 - 1:.3f}; "
          f"delivery of the 2025 plan {tot['2025'] / tot['plan2025_tyndp2020']:.2f}")
    print(f"borders without growth 2025-30: {(t['growth_25_30'] == 0).mean():.0%}")
