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
     "intro": "What could be built if only physics, safety and the legal distances to people counted. This is the upper bound of the ladder.",
     "adds": ["Land cover: farmland, grassland, heath, scrub, sparse vegetation and every forest type (broad-leaved, coniferous, mixed). Excluded: built-up land, water, wetlands, peat bogs, bare rock and glaciers.",
              "Distances to settlements and to isolated dwellings at each jurisdiction's legal or official value (for example 500 m in France, 740 m in Denmark, 1 000 m in Bavaria, 1 250 m in Finland), measured from mapped houses (official address registers in NL and BE, OpenStreetMap buildings elsewhere).",
              "Distances to infrastructure: 112.5 m from main roads, 50 m from railways (190 m from high-speed lines), 225 m from high-voltage lines.",
              "Safety and servitudes: 6 km around large and medium airports, 5 km around weather radars, 3 km around VOR navigation beacons, military areas (OpenStreetMap; Swedish armed forces' stop areas).",
              "Terrain and resource: slope up to 15 %, altitude up to 1 500 m, capacity factor of at least 0.20 (Global Wind Atlas).",
              "Placement: 4 MW turbines at least 750 m apart (5 rotor diameters), single turbines allowed, no visual rule, no allowance for unmapped constraints."],
     "basis": "Physical and safety limits plus the distances to people, which stay fixed in every step."},
    {"id": "B", "short": "+ Nature law", "title": "Nature conservation law",
     "intro": "Adds the protected areas that the law closes to wind farms or that permits almost never cross.",
     "adds": ["Natura 2000 sites (Habitats and Birds Directives) excluded in every country.",
              "National nature designations excluded: nature reserves, national parks, wetlands of importance and similar sites listed in the World Database on Protected Areas (landscape designations are handled in step C).",
              "A 10 % reduction of the capacity for bird-sensitive zones and migration corridors that have no public map, as in the Walloon method."],
     "basis": "EU Habitats and Birds Directives; national nature designations (WDPA, November 2026)."},
    {"id": "C", "short": "+ Forest and landscape law", "title": "Forest, landscape and zoning law",
     "intro": "Applies each jurisdiction's own rules on forests, landscape protection and land-use zoning, as checked on 27 November 2026.",
     "adds": ["Forest only where the jurisdiction admits wind in it: all forest in Finland, Sweden, Latvia and the German Länder that allow it (e.g. Bavaria, Baden-Württemberg, Hesse); restricted German Länder and most other countries keep coniferous plantations only (a modelling proxy for 'production forest of low ecological value'); none in Schleswig-Holstein, Hamburg, Bremen and Wallonia.",
              "Landscape protection areas (IUCN V, Landschaftsschutzgebiete, Polish protected landscape areas, AONB / National Landscapes, National Scenic Areas, biosphere reserves) excluded where the jurisdiction closes them: Germany, Poland, Hungary, the UK nations, Norway, Carinthia, Wallonia. Elsewhere they stay open subject to assessment.",
              "Wallonia's land-use plan: farmland only within 1.5 km of main infrastructure, conifers within 750 m.",
              "A further 15 % reduction for partial constraints without public maps (bat areas, ecological networks, radar study zones)."],
     "basis": "National and regional forest, nature-protection and planning law (Fachagentur Wind und Solar 2025 for Germany)."},
    {"id": "D", "short": "+ Open horizon", "title": "Open horizon around villages (reference)",
     "intro": "Adds the visual rule of the Walloon reference framework. This step is the national variant v13 that the energy model uses as its onshore wind cap after 2030.",
     "adds": ["Every village (built-up cluster of at least 10 ha) keeps an angle of 130 degrees free of turbines within 4 km, so that no village is surrounded.",
              "Wind farms of at least four turbines (linked within 1.5 km) are placed first; smaller groups and single turbines fill the remaining space."],
     "basis": "Walloon Cadre de référence éolien 2024, applied to every country."},
    {"id": "E", "short": "+ No forest", "title": "No turbines in forest",
     "intro": "A stricter reading for biodiversity and public acceptance: forests stay free of wind turbines everywhere.",
     "adds": ["No forest of any type, and no transitional woodland-shrub (clear-cuts and regrowing forest), in any country.",
              "The forest road switch has no effect from this step on."],
     "basis": "Both JRC ENSPRESO editions (2018, 2026) exclude forest. The largest cuts are in Sweden, Finland and Latvia."},
    {"id": "F", "short": "+ Wider protection", "title": "Wider landscape and nature protection",
     "intro": "The most restrictive step: landscape protection is applied everywhere and nature sites get a safety margin.",
     "adds": ["Landscape protection areas excluded in every country, including those where the law allows wind after assessment (France's regional natural parks, Spanish and Italian protected landscapes, Czech and Slovak protected landscape areas).",
              "A 500 m buffer around every Natura 2000 site."],
     "basis": "JRC ENSPRESO 2 (2026) uses the same 500 m Natura 2000 buffer."},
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
