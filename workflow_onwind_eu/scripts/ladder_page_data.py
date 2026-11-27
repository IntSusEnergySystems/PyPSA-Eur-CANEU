# SPDX-License-Identifier: MIT
"""Data of the interactive ladder page (docs/onwind_ladder/): net GW per country for each
step of the restriction ladder (variants ladA..ladF of config.yaml), with and without the
forest road condition, from <results>/summary/countries.csv (summarize_results.py).

Usage: ladder_page_data.py --results results/ladder_v13 --out <dir>   (writes ladder.json)"""
import argparse
import json
from pathlib import Path

import pandas as pd

STEPS = [
    {"id": "A", "short": "Technical", "title": "Technical limits only",
     "adds": ["Open land and every forest type", "Distances to settlements, dwellings and infrastructure (national values)",
              "Airports, weather radars, VOR beacons, military areas", "Slope up to 15 %, altitude up to 1 500 m, capacity factor at least 0.20",
              "No nature or landscape exclusion, no open-horizon rule, parks of any size"],
     "basis": "Physical and safety limits: the upper bound of what could be built."},
    {"id": "B", "short": "+ Nature law", "title": "Nature conservation law",
     "adds": ["Natura 2000 sites excluded", "National nature reserves and other nature designations excluded",
              "10 % allowance for bird-sensitive zones that are not mapped"],
     "basis": "EU Habitats and Birds Directives; national designations (WDPA)."},
    {"id": "C", "short": "+ Forest and landscape law", "title": "Forest, landscape and zoning law",
     "adds": ["Forest only where the jurisdiction admits it (Germany per Land; conifers elsewhere; all forest in FI, SE, LV)",
              "Landscape protection areas excluded where the jurisdiction excludes them (DE, PL, HU, UK, NO, parts of AT, Wallonia)",
              "Walloon zoning corridors", "15 % allowance for partial constraints without public maps"],
     "basis": "National and regional rules, checked 2026-11-27."},
    {"id": "D", "short": "+ Open horizon", "title": "Open horizon around villages (reference)",
     "adds": ["Every village keeps 130 degrees free of turbines within 4 km", "Parks of four turbines or more placed first"],
     "basis": "Walloon reference framework 2024. This step is the national variant v13 used as the model cap."},
    {"id": "E", "short": "+ No forest", "title": "No turbines in forest",
     "adds": ["No forest and no transitional woodland-shrub anywhere"],
     "basis": "Biodiversity and social acceptance; both ENSPRESO editions exclude forest."},
    {"id": "F", "short": "+ Wider protection", "title": "Wider landscape and nature protection",
     "adds": ["Landscape protection areas excluded in every country", "500 m buffer around Natura 2000 sites"],
     "basis": "ENSPRESO 2 (JRC, 2026) uses a 500 m Natura 2000 buffer."},
]
FOOTER = [
    "Method: pypsa-wal's Walloon onshore-wind workflow transposed to European data (CORINE 2006, GHSL 2020, OpenStreetMap "
    "buildings and military areas, national address registers in NL and BE, WDPA, Natura 2000, GLO-90, Global Wind Atlas 3, "
    "OurAirports, OPERA). Turbine: 4 MW, rotor 150 m, hub 110 m, spaced 5 rotor diameters apart. Net capacity counts the "
    "allowances of each step.",
    "Distances to settlements and dwellings: statute, binding plan or official guidance of each jurisdiction where found, "
    "else the distance at which a park meets the national night noise limit (ISO 9613-2), else 740 m to settlements and "
    "500 m to isolated dwellings. Research of 2026-11-27; several values rest on secondary sources.",
    "Forest switch: with it on, admitted forest counts only within 3 km of a motorway, trunk or primary road. "
    "ENSPRESO reference: JRC109698 (2018), scenario 'Reference - Large turbines'; for CH and NO the model uses other references.",
    "Model results for scenario analysis, not a planning map. Not mapped: Finnish, Estonian and German defence zones, "
    "reindeer herding areas, Italy's suitable-area lists.",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    t = pd.read_csv(Path(a.results) / "summary" / "countries.csv")
    var = {"A_road": "ladA_road", "A_free": "ladA_free", "B_road": "ladB_road", "B_free": "ladB_free",
           "C_road": "ladC_road", "C_free": "ladC_free", "D_road": "ladD_road", "D_free": "ladD_free",
           "E": "ladE", "F": "ladF"}
    values = {k: t[t.variant == v].set_index("country").net_gw.round(2).to_dict() for k, v in var.items()}
    e1 = t.drop_duplicates("country").set_index("country")["enspreso1_ref_gw"].dropna().round(1)
    countries = sorted(values["D_road"])
    out = {"steps": STEPS, "values": values, "enspreso1": e1.to_dict(),
           "enspreso1_total": round(float(e1.reindex(countries).sum()), 0), "footer": FOOTER}
    Path(a.out).mkdir(parents=True, exist_ok=True)
    (Path(a.out) / "ladder.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    for k in var:
        print(k, round(sum(values[k].values())))


if __name__ == "__main__":
    main()
