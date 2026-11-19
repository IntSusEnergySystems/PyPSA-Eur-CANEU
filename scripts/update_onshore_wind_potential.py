# SPDX-License-Identifier: MIT
"""
Refresh ``data/onshore_wind_potential.csv`` (``renewable_limits.onshore_potential_file``,
audit #15) from JRC ENSPRESO wind.

    python scripts/update_onshore_wind_potential.py --xlsx ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX

Source: JRC, ENSPRESO - Wind - onshore and offshore (EU-28, NUTS0/NUTS2, CC BY 4.0;
JRC109698 "Wind potentials for EU and neighbouring countries", 2018; Ruiz et al.,
Energy Strategy Reviews 26, 2019), file ``ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX`` from
https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/ENSPRESO/. Sheet "Wind Potential EU28
Full", onshore, measure "Potential capacity" [GWe], scenario "Reference - Large
turbines" (current legal exclusion zones and setback distances, 2016 onwards), summed
over the NUTS2 regions and the three capacity-factor classes (CF > 15 %), hub height
100 m. United Kingdom → GB. Countries outside ENSPRESO (CH, NO, Balkans) get no row.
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


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--xlsx", required=True)
    p.add_argument("--output", default=str(OUTPUT))
    args = p.parse_args()
    out = onshore_potential(args.xlsx)
    out.to_csv(args.output, index=False)
    print(out[["country", "cap_gw"]].to_string(index=False))
