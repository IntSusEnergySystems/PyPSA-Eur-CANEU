# SPDX-License-Identifier: MIT
"""
Refresh ``data/interconnection_projects_tyndp2024.csv`` (``interconnection_limits``,
T30) from the ENTSO-E TYNDP 2024 transmission projects.

    python scripts/update_interconnection_projects.py [--xlsx 20250312_export_transmission.xlsx]

Source: ENTSO-E TYNDP 2024 cost-benefit analysis export of the transmission projects
(``20250312_export_transmission.xlsx``, sheet ``Trans.Projects``: one row per project with
the promoter's commissioning year, status, borders and "Transfer capacity increase A-B /
B-A (MW)"), as distributed by Open-TYNDP (``CBA_projects.zip``; project sheets at
tyndp2024.entsoe.eu). TYNDP publishes no line ratings or coordinates per project: the
transfer-capacity increase is the only capacity given (for DC projects it is the
converter rating).

One output row per project and border between two countries (market zones mapped to
countries by their first two letters: UK → GB, PLI0 / PL00E / PL00I → PL; UKNI (Northern
Ireland) → IE, as the model's cross-border caps put Northern Ireland on the Irish side of
the GB–IE border (all-island market, Irish synchronous area); rows inside a country or
towards a non-European zone are kept with their country codes and filtered by the
model). A project whose two legs meet in an offshore hub that is no country (``OBZ``,
``BolEnergy``) becomes one row between the two onshore countries, with the smaller leg.
Commissioning year: the last year written by the promoter ("2030/2032" → 2032,
"12-2027" → 2027). ``in_pypsa_eur_tyndp2020``: the project ID is among the TYNDP 2020 new
AC lines PyPSA-Eur already adds as existing (``data/transmission_projects/tyndp2020/
new_lines.csv`` with the default statuses), so its capacity is already in the grid and
must not be added a second time.

``internal`` / ``internal_reason``: TYNDP books a project's transfer-capacity increase on
every border it relieves, not on the border it crosses. Projects whose lines lie inside
one country (German HVDC corridors, Luxembourg, Austrian, Swiss, Greek internal lines,
phase shifters) are flagged here by hand (``INTERNAL``, checked against the project
names and TYNDP 2024 project sheets): they make the existing cross-border lines usable,
which PyPSA-Eur's base (cross-border lines at s_max_pu, one node per zone) already
assumes, so counting them would add the same capacity twice (2026-12-02).

    python scripts/update_interconnection_projects.py --reclassify

re-derives the countries, hub merges and flags from the zones of the existing CSV
without downloading.
"""

import argparse
import datetime
import io
import re
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

URL = "https://storage.googleapis.com/open-tyndp-data-store/2024/CBA_projects.zip"
MEMBER = "20250312_export_transmission.xlsx"
ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "data" / "interconnection_projects_tyndp2024.csv"
TYNDP2020_LINES = ROOT / "data" / "transmission_projects" / "tyndp2020" / "new_lines.csv"
#: statuses PyPSA-Eur adds as existing by default (`transmission_projects.status`)
TYNDP2020_STATUS = {"under_construction", "in_permitting", "confirmed"}
#: column positions in sheet Trans.Projects (header on the second row)
COLS = {0: "project_id", 1: "project", 6: "commissioning", 7: "status_id",
        8: "cross_border", 22: "border", 23: "mw_a_to_b", 24: "mw_b_to_a"}


#: TYNDP projects whose lines lie inside one country, with the reason (all statuses)
INTERNAL = {
    35: "CZ internal corridor (Southwest-East)",
    130: "SuedOstLink: HVDC inside DE (Wolmirstedt - Isar)",
    132: "A-North: HVDC inside DE (Emden - Osterath)",
    200: "CZ internal corridor (Northwest-South)",
    235: "SuedLink: HVDC inside DE (Brunsbuettel / Wilster - Grossgartach / Bergrheinfeld)",
    254: "Ultranet: HVDC inside DE (Osterath - Philippsburg)",
    312: "St. Peter - Tauern: 380 kV inside AT",
    1034: "HVDC corridor inside DE (Northern - Western Germany)",
    1052: "Lienz - Malta - Obersielach: lines inside AT",
    1054: "Westtirol - Zell/Ziller: 220 kV inside AT",
    1096: "Beznau - Mettlen: lines inside CH",
    1102: "Mettlen - Ulrichen: lines inside CH",
    1103: "Bickigen - Chippis: lines inside CH",
    1140: "St. Peter - Duernrohr: 380 kV inside AT",
    1153: "phase shifters inside CH (PST romands)",
    1182: "Thesprotias substation and its 400 kV connection inside GR",
    1219: "Bofferdange - Bertrange: line inside LU",
    1229: "Rhine-Main-Link: HVDC inside DE",
    1233: "Laufenburg - Beznau - Breite: lines inside CH",
}
#: market zones that are no country: offshore hubs joining two countries' legs
HUBS = {"OBZ", "BolEnergy"}


def country(zone: str) -> str:
    zone = zone.strip()
    if zone == "UKNI":
        return "IE"
    return {"UK": "GB"}.get(zone[:2], zone[:2])


def merge_hubs(rows: pd.DataFrame) -> pd.DataFrame:
    """Two legs A–hub and hub–B of one project → one row A–B (smaller leg)."""
    at_hub = rows["zone0"].isin(HUBS) | rows["zone1"].isin(HUBS)
    merged = []
    for pid, legs in rows[at_hub].groupby("project_id"):
        if len(legs) != 2:
            print(f"project {pid}: {len(legs)} leg(s) at an offshore hub, dropped")
            continue
        ends = [z for z in pd.concat([legs["zone0"], legs["zone1"]]) if z not in HUBS]
        row = legs.iloc[0].copy()
        row["zone0"], row["zone1"] = ends
        for col in ("mw_0to1", "mw_1to0"):
            row[col] = legs[["mw_0to1", "mw_1to0"]].min(axis=1).min()
        merged.append(row)
    return pd.concat([rows[~at_hub], pd.DataFrame(merged)], ignore_index=True)


def finalise(rows: pd.DataFrame, source) -> pd.DataFrame:
    """Countries, offshore-hub merges, flags."""
    out = merge_hubs(rows)
    out["country0"] = out["zone0"].map(country)
    out["country1"] = out["zone1"].map(country)
    out["in_pypsa_eur_tyndp2020"] = out["project_id"].astype(str).isin(tyndp2020_ids())
    out["internal"] = out["project_id"].isin(INTERNAL)
    out["internal_reason"] = out["project_id"].map(INTERNAL).fillna("")
    out["source"] = source
    columns = ["project_id", "project", "zone0", "zone1", "country0", "country1",
               "mw_0to1", "mw_1to0", "commissioning_year", "commissioning_text",
               "status_id", "in_pypsa_eur_tyndp2020", "internal", "internal_reason",
               "source"]
    return out[columns].sort_values(["project_id", "zone0", "zone1"], ignore_index=True)


def last_year(text) -> float:
    years = re.findall(r"(20\d\d)", str(text))
    return float(years[-1]) if years else float("nan")


def tyndp2020_ids() -> set[str]:
    lines = pd.read_csv(TYNDP2020_LINES, index_col=0)
    lines = lines[lines["project_status"].isin(TYNDP2020_STATUS)]
    return set(lines["tags"].str.extract(r'tyndp2020_proj_id"=>"(\d+)')[0].dropna())


def build(sheet: pd.DataFrame, source: str) -> pd.DataFrame:
    body = sheet.iloc[2:, list(COLS)].set_axis(list(COLS.values()), axis=1)
    body = body[pd.to_numeric(body["project_id"], errors="coerce").notna()]
    rows = []
    for _, p in body.iterrows():
        borders = str(p["border"]).split("\n")
        ab = str(p["mw_a_to_b"]).split("\n")
        ba = str(p["mw_b_to_a"]).split("\n")
        for i, border in enumerate(borders):
            zones = [z for z in re.split(r"\s*-\s*", border.strip()) if z]
            if len(zones) != 2:
                continue
            rows.append({
                "project_id": int(p["project_id"]),
                "project": str(p["project"]).strip(),
                "zone0": zones[0], "zone1": zones[1],
                "mw_0to1": pd.to_numeric(ab[i] if i < len(ab) else None, errors="coerce"),
                "mw_1to0": pd.to_numeric(ba[i] if i < len(ba) else None, errors="coerce"),
                "commissioning_year": last_year(p["commissioning"]),
                "commissioning_text": str(p["commissioning"]).strip(),
                "status_id": pd.to_numeric(p["status_id"], errors="coerce"),
            })
    return finalise(pd.DataFrame(rows), source)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--xlsx", help=f"{MEMBER} (default: download)")
    parser.add_argument("--output", default=OUTPUT)
    parser.add_argument("--reclassify", action="store_true",
                        help="re-derive countries and flags from the existing CSV's zones")
    args = parser.parse_args()
    if args.reclassify:
        old = pd.read_csv(OUTPUT)
        table = finalise(old, old["source"].iloc[0])
    elif args.xlsx:
        source, origin = args.xlsx, Path(args.xlsx).name
    else:
        with urllib.request.urlopen(URL, timeout=300) as r:
            source = zipfile.ZipFile(io.BytesIO(r.read())).open(MEMBER)
        origin = f"{URL} ({MEMBER})"
    if not args.reclassify:
        sheet = pd.read_excel(source, sheet_name="Trans.Projects", header=None)
        table = build(
            sheet,
            f"ENTSO-E TYNDP 2024 transmission projects (CBA export 2025-03-12), {origin}, "
            f"read {datetime.date.today().isoformat()}",
        )
    table.to_csv(args.output, index=False)
    cross = table[table.country0 != table.country1]
    print(f"{len(table)} rows, {len(cross)} cross-border, "
          f"{cross.in_pypsa_eur_tyndp2020.sum()} already in PyPSA-Eur (TYNDP 2020 AC lines), "
          f"{cross.internal.sum()} internal")
    unknown = sorted(set(INTERNAL) - set(table.project_id))
    if unknown:
        print(f"INTERNAL ids not in the table: {unknown}")
    print(cross.drop(columns=["source", "project"]).to_string(index=False))
