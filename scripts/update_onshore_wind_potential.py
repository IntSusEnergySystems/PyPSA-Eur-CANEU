# SPDX-License-Identifier: MIT
"""
Refresh ``data/onshore_wind_potential.csv`` (``renewable_limits.onshore_potential_file``,
audit #15) from JRC ENSPRESO wind.

    python scripts/update_onshore_wind_potential.py --xlsx ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX

or from the pypsa-wal method on European data (``workflow_onwind_eu/``, national-law
variant; user 2026-11-27: "for now, we'll use v12"):

    python scripts/update_onshore_wind_potential.py \
        --onwind-eu workflow_onwind_eu/results/eu_v12/summary/countries.csv --run v12 \
        --output data/onshore_wind_potential_national_v12.csv

which takes the net GW of the variant (default ``national``) per country from
``workflow_onwind_eu/scripts/summarize_results.py``; countries outside that run (CY, MT)
keep the ENSPRESO value of ``data/onshore_wind_potential.csv``.

Source: JRC, ENSPRESO - Wind - onshore and offshore (EU-28, NUTS0/NUTS2, CC BY 4.0;
JRC109698 "Wind potentials for EU and neighbouring countries", 2018; Ruiz et al.,
Energy Strategy Reviews 26, 2019), file ``ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX`` from
https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/ENSPRESO/. Sheet "Wind Potential EU28
Full", onshore, measure "Potential capacity" [GWe], scenario "Reference - Large
turbines" (current legal exclusion zones and setback distances, 2016 onwards), summed
over the NUTS2 regions and the three capacity-factor classes (CF > 15 %), hub height
100 m. United Kingdom → GB.

Countries outside ENSPRESO (user, 2026-11-19):

- CH: Swiss Federal Office of Energy (BFE), "Windpotenzial Schweiz 2022", final report
  by Meteotest AG, 24 August 2022 (pubdb.bfe.admin.ch, publication 11422), §3.1 and
  Table 1: 4,439 turbines (1,979 E-160 5.5 MW, 1,173 E-138 4.2 MW, 1,287 E-92 2.3 MW)
  for 34.7 TWh/a, minus 15 % for military / aviation / air-traffic constraints = 29.5
  TWh/a. Exclusions as ENSPRESO's reference (500 m around residential zones, 300 m
  around inhabited hectares, national protection inventories). Capacity = 18,771 MW x
  29.5 / 34.7 = 15.96 GW (the report gives no GW total).
- NO: no official technical potential (NVE's 2019 national framework was withdrawn).
  Proxy country Sweden (user, 2026-11-19; neighbour with similar terrain, forest and
  settlement pattern): Sweden's ratio ENSPRESO / PyPSA-Eur potential (137.74 / 942.5 GW,
  EU28 run 2026-11-17) × Norway's PyPSA-Eur potential (790.3 GW) = 115.5 GW. The JRC
  itself had no Norwegian setback rule and adopted 500 m "on the grounds of similar
  geographical location, culture and economy" (JRC109698 Annex 1); Sweden's rule there
  is 1000 m, so the proxy is on the strict side.
- Balkan countries: no row (PyPSA-Eur potential).
"""

import argparse
from pathlib import Path

import pandas as pd

OUTPUT = Path(__file__).resolve().parent.parent / "data" / "onshore_wind_potential.csv"
SCENARIO = "Reference - Large turbines"
ISO = {
    "Austria": "AT", "Belgium": "BE", "Bulgaria": "BG", "Croatia": "HR", "Cyprus": "CY",
    "Czech Republic": "CZ", "Denmark": "DK", "Estonia": "EE", "Finland": "FI",
    "France": "FR", "Germany": "DE", "Greece": "GR", "Hungary": "HU", "Ireland": "IE",
    "Italy": "IT", "Latvia": "LV", "Lithuania": "LT", "Luxembourg": "LU", "Malta": "MT",
    "Netherlands": "NL", "Poland": "PL", "Portugal": "PT", "Romania": "RO",
    "Slovakia": "SK", "Slovenia": "SI", "Spain": "ES", "Sweden": "SE",
    "United Kingdom": "GB",
}
EXTRA = [
    ("CH", 15.958, "BFE, Windpotenzial Schweiz 2022 (Meteotest, 24 Aug 2022), 4439 turbines = "
     "18.771 GW x 29.5 / 34.7 TWh/a after the 15 % VBS/BAZL/Skyguide deduction"),
    ("NO", 115.497, "proxy SE (no official Norwegian potential): ENSPRESO / PyPSA-Eur "
     "potential of SE (137.74 / 942.5) x PyPSA-Eur potential of NO (790.3 GW), EU28 run "
     "2026-11-17"),
]
SOURCE = (
    "JRC ENSPRESO wind (JRC109698, 2018), ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX, sheet "
    "'Wind Potential EU28 Full', onshore potential capacity, scenario 'Reference - Large "
    "turbines', sum of NUTS2 and CF classes, read 2026-11-19"
)


def onshore_potential(xlsx: str) -> pd.DataFrame:
    d = pd.read_excel(xlsx, sheet_name="Wind Potential EU28 Full")
    sel = d[
        (d["Onshore Offshore"] == "Onshore")
        & (d["Measure"] == "Potential capacity")
        & (d["Scenario"] == SCENARIO)
    ]
    if sel.empty:
        raise ValueError(f"no onshore '{SCENARIO}' rows in {xlsx}")
    unknown = sorted(set(sel["Country"]) - set(ISO))
    if unknown:
        raise ValueError(f"countries without ISO code: {unknown}")
    gw = sel.groupby("Country")["Value"].sum().rename(index=ISO).sort_index()
    return pd.DataFrame({"country": gw.index, "cap_gw": gw.round(3).values, "source": SOURCE})


def onwind_eu_potential(countries_csv: str, run: str, variant: str) -> pd.DataFrame:
    d = pd.read_csv(countries_csv)
    d = d[d["variant"] == variant]
    if d.empty:
        raise ValueError(f"no variant '{variant}' in {countries_csv}")
    src = (f"pypsa-wal method on European data (workflow_onwind_eu), national-law variant "
           f"'{variant}', run {run}: net capacity of the placed 4 MW turbines (x 0.9 x 0.85)")
    return pd.DataFrame({"country": d["country"].values, "cap_gw": d["net_gw"].round(3).values,
                         "source": src})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--xlsx")
    g.add_argument("--onwind-eu", help="countries.csv of workflow_onwind_eu/scripts/summarize_results.py")
    p.add_argument("--run", default="", help="run name recorded in the source column")
    p.add_argument("--variant", default="national")
    p.add_argument("--output", default=str(OUTPUT))
    args = p.parse_args()
    if args.onwind_eu:
        out = onwind_eu_potential(args.onwind_eu, args.run, args.variant)
        base = pd.read_csv(OUTPUT)   # ENSPRESO for the countries outside the run
        out = pd.concat([out, base[~base.country.isin(out.country)]])
        out = out.sort_values("country").reset_index(drop=True)
    else:
        out = onshore_potential(args.xlsx)
        extra = pd.DataFrame(EXTRA, columns=["country", "cap_gw", "source"])
        out = pd.concat([out, extra]).sort_values("country").reset_index(drop=True)
    out.to_csv(args.output, index=False)
    print(out[["country", "cap_gw"]].to_string(index=False))
