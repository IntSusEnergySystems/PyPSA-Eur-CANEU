# SPDX-License-Identifier: MIT
"""Existing building heating stock sized on each bus's peak heat load (``heating_stock``).

Upstream (``build_existing_heating_distribution``) spreads a 2012 country stock (EC
study, 2016) over nodes by population and over rural / urban by the urban population
share, the latter without removing the district-heated part of the towns: urban
decentral buses get too much, rural ones too little, and countries whose 2012 stock is
small are short everywhere. With ``existing_only`` (frozen heating) this left heat
unserved at peak hours; with myopic foresight the first horizon rebuilds the gap.

Here every residential / services rural and urban decentral heat bus gets
``peak_multiplier`` x its peak heat load, split by its country's technology shares
(``shares_file``, JRC-IDEES 2023, ``scripts/build_heating_stock_shares.py``). Heat
pumps: urban decentral buses are air-sourced (upstream's heat pump sources); a
country's ground heat pumps go to its rural buses (up to their heat pump capacity), the
rest of the rural heat pumps are air-sourced.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

TECHS = ["gas boiler", "coal boiler", "oil boiler", "resistive heater",
         "air heat pump", "ground heat pump", "biomass boiler"]
DECENTRAL = ["residential rural", "services rural",
             "residential urban decentral", "services urban decentral"]


def read_shares(fn: str) -> pd.DataFrame:
    shares = pd.read_csv(fn, comment="#", index_col=0)
    missing = set(TECHS) - set(shares.columns)
    if missing:
        raise ValueError(f"{fn}: missing columns {sorted(missing)}")
    total = shares[TECHS].sum(axis=1)
    if not ((total - 1).abs() < 1e-3).all():
        raise ValueError(f"{fn}: shares do not sum to 1: {total.round(4).to_dict()}")
    return shares


def peak_heat_load(n: pypsa.Network, nodes: pd.Index, heat_name: str) -> pd.Series:
    """Peak of the summed loads on ``<node> <heat_name> heat`` [MW], per node."""
    buses = nodes + f" {heat_name} heat"
    loads = n.loads.index[n.loads.bus.isin(buses)]
    p = n.get_switchable_as_dense("Load", "p_set")[loads]
    peak = p.T.groupby(n.loads.loc[loads, "bus"]).sum().T.max()
    return peak.reindex(buses).fillna(0.0).set_axis(nodes)


def heating_stock_by_peak(
    n: pypsa.Network,
    existing: pd.DataFrame,
    shares: pd.DataFrame,
    peak_multiplier: float,
    coal_boilers: bool,
) -> pd.DataFrame:
    """Replace the decentral columns of ``existing`` (upstream's distribution, index
    nodes, columns (heat name, technology), MW heat) by the peak-based stock."""
    out = existing.copy()
    nodes = out.index
    country = pd.Series(nodes.str[:2], index=nodes)
    missing = sorted(set(country) - set(shares.index))
    if missing:
        raise ValueError(f"heating_stock: no technology shares for {missing}")
    s = shares.loc[country, TECHS].set_axis(nodes)
    if not coal_boilers:
        s["oil boiler"] += s["coal boiler"]
        s["coal boiler"] = 0.0

    total = pd.DataFrame(
        {h: peak_multiplier * peak_heat_load(n, nodes, h) for h in DECENTRAL}
    )
    hp_share = s["air heat pump"] + s["ground heat pump"]
    # ground heat pumps of the country, put on its rural buses
    rural = total[[h for h in DECENTRAL if "rural" in h]].sum(axis=1)
    ground = (s["ground heat pump"] * total.sum(axis=1)).groupby(country).sum()
    rural_hp = (hp_share * rural).groupby(country).sum()
    ground_frac = (ground / rural_hp).clip(upper=1).fillna(0.0)

    for h in DECENTRAL:
        cap = s.mul(total[h], axis=0)
        hp = hp_share * total[h]
        if "rural" in h:
            g = hp * country.map(ground_frac)
            cap["ground heat pump"], cap["air heat pump"] = g, hp - g
        else:
            cap["ground heat pump"], cap["air heat pump"] = 0.0, hp
        for t in TECHS:
            if t == "coal boiler" and not coal_boilers:
                continue
            out[(h, t)] = cap[t]

    by_country = sum(out[h] for h in DECENTRAL).groupby(country).sum()
    logger.info(
        f"heating_stock: {peak_multiplier} x peak heat load per bus, shares from "
        f"shares_file; GW heat by country:\n{(by_country / 1e3).round(2)}"
    )
    return out
