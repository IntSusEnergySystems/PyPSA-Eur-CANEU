# SPDX-License-Identifier: MIT
"""Technology mix of the existing building heating stock per country (``heating_stock``).

Writes ``data/heating_stock_shares_2023.csv``: per country, the share of each heating
technology in the useful heat that buildings get from their own systems (space and
water heating, households and services; district heat and solar thermal excluded, they
are modelled elsewhere), plus the efficiency of solid-fuel boilers. ``heating_stock``
sizes each decentral heat bus at ``peak_multiplier`` x its peak heat load and splits it
by these shares (``scripts/_heating_stock.py``).

Sources:

- EU27: JRC-IDEES 2023 (v2023-1.00, JRC, CC BY 4.0), ``Residential`` sheet
  ``RES_hh_tes`` and ``Tertiary`` sheet ``SER_hh_tes`` (thermal energy service, ktoe
  useful), year 2023; solid-fuel efficiency = useful / final energy of solids
  (``RES_hh_fec``, ``SER_hh_fec``). Mapping: solids -> coal boiler; LPG and diesel oil
  -> oil boiler; natural gas (conventional heaters and gas heat pumps) -> gas boiler;
  biomass -> biomass boiler; geothermal -> ground heat pump; advanced electric heating
  (heat pumps) -> air / ground heat pump; conventional electric heating and electric
  water heating -> resistive heater. JRC-IDEES does not split heat pumps by source: the
  ground share of each country is the 2012 one of the EC study behind upstream's stock
  (``existing_heating_raw.csv``).
- CH, NO: the rows of ``data/existing_heating_2025_ch_no.csv`` (BFE 2024; NVE /
  Energifakta 2024, SSB 2023), normalised.
- Other countries (GB): upstream's 2012 stock (EC study 2016), normalised.

Usage (local): python scripts/build_heating_stock_shares.py data/heating_stock_shares_2023.csv
"""

import sys
from pathlib import Path

import country_converter as coco
import pandas as pd

JRC_DIR = Path("data/jrc_idees/archive/2023-v1")
YEAR = 2023
TECHS = ["gas boiler", "coal boiler", "oil boiler", "resistive heater",
         "air heat pump", "ground heat pump", "biomass boiler"]
# JRC-IDEES code segment after Thermal.SH / .WH / .HW -> technology
JRC_MAP = {
    "Solids": "coal boiler", "LPG": "oil boiler", "Oil": "oil boiler",
    "Gas": "gas boiler", "GasTH": "gas boiler", "GasHP": "gas boiler",
    "Biomass": "biomass boiler", "Geo": "ground heat pump",
    "AdvElc": "heat pump", "ConvElc": "resistive heater", "Elc": "resistive heater",
}
USES = {"SH", "WH", "HW"}  # space heating; water heating (households WH, services HW)


def read_jrc(country: str, sector: str, sheet: str) -> pd.Series:
    jrc = "EL" if country == "GR" else country
    fn = JRC_DIR / jrc / f"JRC-IDEES-2023_{sector}_{jrc}.xlsx"
    d = pd.read_excel(fn, sheet_name=sheet, header=0)
    d = d.set_index(d.columns[-1])[YEAR].dropna()
    parts = d.index.to_series().str.split(".")
    keep = parts.str.len().ge(8) & parts.str[6].isin(USES)
    d, parts = d[keep], parts[keep]
    return d.groupby(parts.str[7].values).sum()


def jrc_country(country: str, ground_share: float) -> tuple[pd.Series, float]:
    tes = read_jrc(country, "Residential", "RES_hh_tes").add(
        read_jrc(country, "Tertiary", "SER_hh_tes"), fill_value=0)
    fec = read_jrc(country, "Residential", "RES_hh_fec").add(
        read_jrc(country, "Tertiary", "SER_hh_fec"), fill_value=0)
    heat = tes.groupby(tes.index.map(JRC_MAP)).sum()  # unmapped (DH, solar...) dropped
    hp = heat.pop("heat pump") if "heat pump" in heat else 0.0
    heat["ground heat pump"] = heat.get("ground heat pump", 0.0) + hp * ground_share
    heat["air heat pump"] = hp * (1 - ground_share)
    coal_eff = tes.get("Solids", 0.0) / fec["Solids"] if fec.get("Solids", 0) > 0 else float("nan")
    return heat.reindex(TECHS).fillna(0.0), coal_eff


def main(out_fn: str) -> None:
    raw = pd.read_csv("data/existing_infrastructure/existing_heating_raw.csv", index_col=0)
    raw.index = coco.convert(raw.index.tolist(), to="iso2")
    raw = raw.fillna(0.0)
    hp = raw["air heat pump"] + raw["ground heat pump"]
    ground = (raw["ground heat pump"] / hp).where(hp > 0)
    ground = ground.fillna(ground.median())

    rows, coal_eff = {}, {}
    jrc = sorted(p.name for p in JRC_DIR.iterdir() if p.is_dir() and p.name != "EU27")
    for c in ["GR" if j == "EL" else j for j in jrc]:
        rows[c], coal_eff[c] = jrc_country(c, ground.get(c, ground.median()))
    chno = pd.read_csv("data/existing_heating_2025_ch_no.csv", comment="#", index_col=0)
    for c in chno.index:
        rows[c] = chno.loc[c, TECHS]
    for c in raw.index.difference(list(rows)):
        if raw.loc[c].sum() > 0:
            rows[c] = raw.loc[c, TECHS]

    out = pd.DataFrame(rows).T[TECHS]
    out = out.div(out.sum(axis=1), axis=0)
    eff = pd.Series(coal_eff).reindex(out.index)
    out["coal boiler efficiency"] = eff.fillna(eff.median())
    out.index.name = "country"
    out = out.sort_index().round(4)
    print(out.to_string())
    header = (
        "# Building heating stock: share of useful heat by technology (space + water, "
        "households + services,\n# district heat and solar excluded) and solid-fuel "
        "boiler efficiency. Built by\n# scripts/build_heating_stock_shares.py: JRC-IDEES "
        "2023 (year 2023) for the EU27, BFE / NVE / SSB for CH and NO,\n# EC study 2016 "
        "(2012) otherwise. Docs: docs/existing_2025.md\n"
    )
    with open(out_fn, "w") as f:
        f.write(header)
        out.to_csv(f)


if __name__ == "__main__":
    main(sys.argv[1])
