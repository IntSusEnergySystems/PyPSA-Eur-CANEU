# SPDX-License-Identifier: MIT
"""Existing building heating stock of Switzerland and Norway for the base-year run.

Upstream's stock (``data/existing_infrastructure/existing_heating_raw.csv``, EC study
"Mapping and analyses of the current and future heating/cooling fuel deployment",
2016, data 2012) covers the EU28 only: CH and NO lack their boilers and direct
electric heaters, which leaves most of their heat demand without supply when the
heating stock is frozen (``existing_only``). This script writes their rows
(``existing_only.existing_heating_file``), in GW of heat output:

    capacity[t] = m x peak x share[t]

- ``share[t]``: heat delivered by technology t in buildings (district heat and solar
  thermal excluded: modelled elsewhere), from official statistics (below), fuel use
  times upstream's boiler efficiencies (technology-data 2025);
- ``peak``: the country's peak decentral heat load (rural + urban decentral) in the
  network, weather year of the run;
- ``m``: median ratio of upstream's stock to that peak over the countries the EC
  study covers (same network), so CH and NO are sized like the others.

Usage (local, reads a composed or solved network of the run):
    python scripts/build_existing_heating_ch_no.py <network.nc> data/existing_heating_2025_ch_no.csv
"""

import sys

import country_converter as coco
import pandas as pd
import pypsa

# technology-data 2025 (costs_2025_processed.csv of the run): heat out / fuel in
EFF = {"gas boiler": 0.975, "oil boiler": 0.9, "biomass boiler": 0.84,
       "resistive heater": 0.9}

# --- Switzerland, 2024, PJ final energy, space heating + hot water -----------------
# BFE, "Analyse des schweizerischen Energieverbrauchs 2000-2024 nach
# Verwendungszwecken", Prognos/TEP/Infras, October 2025: households Tab. 20 (space
# heating, by heating system) and Tab. 22 (hot water); all buildings Tab. 45 and 46.
CH_HH = {  # households, space + hot water
    "oil boiler": 39.3 + 6.5,
    "gas boiler": 35.7 + 7.4,
    "resistive heater": 8.9 + 8.4,
    "hp electricity": 9.5 + 1.7,
    "hp ambient": 20.3 + 2.9,
    "biomass boiler": 17.5 + 1.6,
}
CH_HH_SOLAR = 0.9 + 1.5
CH_BUILDINGS = {  # all buildings (households, services, industry buildings)
    "oil boiler": 64.7 + 9.3,
    "gas boiler": 58.0 + 10.9,
    "electricity": 21.2 + 11.3,
    "biomass boiler": 28.7 + 2.8,
    "ambient and solar": 24.9 + 5.4,
}
# BFE does not split services by heating system: the rest of the buildings
# (all buildings - households) gets the households' ratio of heat-pump ambient heat to
# heat-pump electricity; its electricity beyond that is direct electric heating.
# Air / ground: upstream's CH proportion (EC study: air 1.0, ground 0.849 GW).
CH_GROUND_SHARE = 0.849 / (1.0 + 0.849)
# Check: BFE Gesamtenergiestatistik 2024, Tab. 35: heat pumps 6,679 MW heating power.

# --- Norway, TWh ---------------------------------------------------------------------
# Heat pumps 2024: 21.9 TWh heat, 9.5 TWh electricity: NVE estimate, published on
# Energifakta Norge (Ministry of Energy), "Varmeforsyning", updated 16.09.2025.
# Direct electric heating: electricity for space heating and hot water in the run's
# energy totals (households + services, energy_totals.csv) minus the heat pumps' 9.5.
# Fuels 2023: SSB table 11561 (energy balance), households (EB120304) + services
# (EB120303): solid biofuels 5.714 + 0.046; oil products 0.078 + 4.782 and liquid
# biofuels 0.604 (oil boilers); natural gas 0.021 + 0.098. District heat excluded.
# Air / ground: NVE Rapport 60/2016 "Varmepumper i energisystemet", installed 2015:
# air-air 4.9 + air-water 0.4 GW, liquid-water 1.2 GW.
NO_HP = {"heat": 21.9, "electricity": 9.5}
NO_FUELS = {"biomass boiler": 5.714 + 0.046, "oil boiler": 0.078 + 4.782 + 0.604,
            "gas boiler": 0.021 + 0.098}
NO_GROUND_SHARE = 1.2 / (4.9 + 0.4 + 1.2)

TECHS = ["gas boiler", "coal boiler", "oil boiler", "resistive heater",
         "air heat pump", "ground heat pump", "biomass boiler"]


def ch_heat() -> pd.Series:
    rest = {k: CH_BUILDINGS[k] - CH_HH[k]
            for k in ["oil boiler", "gas boiler", "biomass boiler"]}
    hh_el = CH_HH["resistive heater"] + CH_HH["hp electricity"]
    rest_el = CH_BUILDINGS["electricity"] - hh_el
    rest_ambient = CH_BUILDINGS["ambient and solar"] - CH_HH["hp ambient"] - CH_HH_SOLAR
    rest_hp_el = rest_ambient * CH_HH["hp electricity"] / CH_HH["hp ambient"]
    hp_heat = (CH_HH["hp electricity"] + CH_HH["hp ambient"] + rest_hp_el + rest_ambient)
    heat = {t: (CH_HH[t] + rest[t]) * EFF[t] for t in rest}
    heat["resistive heater"] = (CH_HH["resistive heater"] + rest_el - rest_hp_el) * EFF[
        "resistive heater"]
    heat["ground heat pump"] = hp_heat * CH_GROUND_SHARE
    heat["air heat pump"] = hp_heat * (1 - CH_GROUND_SHARE)
    return pd.Series(heat) / 3.6  # TWh


def no_heat(energy_totals: pd.DataFrame) -> pd.Series:
    cols = ["electricity residential space", "electricity residential water",
            "electricity services space", "electricity services water"]
    el = energy_totals.loc["NO", cols].sum()
    heat = {t: v * EFF[t] for t, v in NO_FUELS.items()}
    heat["resistive heater"] = (el - NO_HP["electricity"]) * EFF["resistive heater"]
    heat["ground heat pump"] = NO_HP["heat"] * NO_GROUND_SHARE
    heat["air heat pump"] = NO_HP["heat"] * (1 - NO_GROUND_SHARE)
    return pd.Series(heat)


def peak_decentral_heat(n: pypsa.Network) -> pd.Series:
    """GW, per country."""
    carrier = n.loads.bus.map(n.buses.carrier)
    loads = n.loads.index[carrier.isin(["rural heat", "urban decentral heat"])]
    p = n.get_switchable_as_dense("Load", "p_set")[loads]
    country = n.loads.loc[loads, "bus"].map(n.buses.location).str[:2]
    return p.T.groupby(country).sum().T.max() / 1e3


def main(network_fn: str, out_fn: str, energy_totals_fn: str) -> None:
    n = pypsa.Network(network_fn)
    peak = peak_decentral_heat(n)
    raw = pd.read_csv("data/existing_infrastructure/existing_heating_raw.csv", index_col=0)
    raw.index = coco.convert(raw.index.tolist(), to="iso2")
    stock = raw.drop(["CH", "NO"]).dropna(how="all").fillna(0).sum(axis=1)
    ratio = (stock / peak).dropna()
    m = ratio.median()
    energy_totals = pd.read_csv(energy_totals_fn, index_col=[0, 1]).xs(2023, level=1)
    rows = {}
    for c, heat in {"CH": ch_heat(), "NO": no_heat(energy_totals)}.items():
        share = heat / heat.sum()
        rows[c] = (m * peak[c] * share).reindex(TECHS).fillna(0.0)
        print(f"{c}: peak {peak[c]:.2f} GW, heat by technology [TWh]\n{heat.round(2)}")
    out = pd.DataFrame(rows).T.round(3)
    out.index.name = "country"
    print(f"m = median stock/peak over {len(ratio)} EC-study countries = {m:.3f}")
    print(out, "\ntotal GW", out.sum(axis=1).round(2).to_dict())
    header = (
        "# Existing building heating stock, GW heat output, CH and NO (replaces upstream's\n"
        "# rows). Built by scripts/build_existing_heating_ch_no.py from BFE 2024 (CH), NVE /\n"
        f"# Energifakta 2024 and SSB 11561 2023 (NO); m = {m:.3f}. Docs: docs/existing_2025.md\n"
    )
    with open(out_fn, "w") as f:
        f.write(header)
        out.to_csv(f)


if __name__ == "__main__":
    main(*sys.argv[1:4])
