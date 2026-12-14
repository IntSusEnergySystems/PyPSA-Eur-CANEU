# SPDX-License-Identifier: MIT
"""
Data-centre electricity as its own flat load (``patex.data_centers``).

Neither PatEx nor PyPSA-Eur has data centres as a demand: today's are inside the
measured load, PatEx has no data-centre electricity (user, 2026-12-01), and their growth
is not modelled. Method (docs/energy.md,
"Data centres"):

- EU27 total of the horizon: Commission / IEA anchors (``eu_total``, 68 TWh in 2024,
  114 TWh in 2030), linear between them; after the last anchor, the relative growth of
  the TYNDP 2026 EU27 sum (``tyndp_scenario``).
- Split over the EU27 countries with their TYNDP 2026 shares of ``share_year``, no
  country below today's level (JRC 2022, Ireland CSO): the countries at the floor keep
  today's value, the rest of the EU total is split over the others.
- Today's data centres are taken out of the measured load (flat), so the base load
  rescaled to PatEx keeps the shape of the other uses (also out of PatEx's base load
  with ``in_patex_base_load``); the horizon's are added as a flat load ``<load> data centres`` (EirGrid:
  flat through the day and the week), both split over a country's nodes like its
  measured load.
"""

import numpy as np
import pandas as pd
import pypsa

CARRIER = "data centres"


def eu_trend(tyndp: pd.DataFrame, scenario: str, countries: pd.Index) -> pd.Series:
    """
    Sum over ``countries`` of TYNDP data-centre electricity [TWh] per year for
    ``scenario``; years the scenario does not have (HEV, LEV: 2035 and 2040 only) are
    taken from NT.
    """
    table = tyndp[tyndp.country.isin(countries)].pivot_table(
        index="year", columns="scenario", values="twh", aggfunc="sum"
    )
    if scenario not in table.columns:
        raise ValueError(f"patex.data_centers: TYNDP scenario {scenario} not in the table")
    return table[scenario].combine_first(table["NT"]).dropna().sort_index()


def eu_total(anchors: dict[int, float], trend: pd.Series, horizon: int) -> float:
    """
    EU27 data-centre electricity [TWh] of ``horizon``: linear between the ``anchors``
    (constant before the first); after the last anchor, its value × the relative
    change of ``trend`` (linear between its years, constant after the last).
    """
    years = sorted(anchors)
    values = [anchors[y] for y in years]
    if horizon <= years[-1]:
        return float(np.interp(horizon, years, values))
    level = lambda y: float(np.interp(y, trend.index, trend.values))  # noqa: E731
    return values[-1] * level(horizon) / level(years[-1])


def split_with_floor(total: float, share: pd.Series, floor: pd.Series) -> pd.Series:
    """
    ``total`` split in proportion to ``share``, no country below ``floor``: countries
    whose part would be lower get their floor, the rest of the total is split over the
    others (repeated until none is below). If the floors exceed the total: the floors.
    """
    share = share.reindex(floor.index).fillna(0.0).clip(lower=0.0)
    fixed = pd.Index([])
    while True:
        free = floor.index.difference(fixed)
        rest = total - floor[fixed].sum()
        if free.empty or rest <= 0 or share[free].sum() <= 0:
            out = floor.copy()
            break
        part = share[free] / share[free].sum() * rest
        low = part < floor[free]
        if not low.any():
            out = pd.concat([floor[fixed], part])
            break
        fixed = fixed.union(low.index[low])
    return out.reindex(floor.index)


def data_centre_demand(
    tyndp: pd.DataFrame,
    today: pd.Series,
    anchors: dict[int, float],
    horizon: int,
    scenario: str = "NT",
    share_year: int = 2040,
) -> pd.DataFrame:
    """
    Data-centre electricity per country [TWh/a]: columns ``today`` (``today``, the
    countries of the method) and ``horizon``.

    ``tyndp``: columns country, scenario, year, twh (``data/data_centres_tyndp2026.csv``).
    """
    countries = today.index
    sel = tyndp[(tyndp.scenario == scenario) & (tyndp.year == share_year)]
    if sel.empty:
        raise ValueError(
            f"patex.data_centers: no TYNDP values for {scenario} {share_year}"
        )
    share = sel.set_index("country")["twh"]
    total = eu_total(anchors, eu_trend(tyndp, scenario, countries), horizon)
    return pd.DataFrame(
        {"today": today, "horizon": split_with_floor(total, share, today)}
    )


def node_split(p_set: pd.DataFrame, weights: pd.Series) -> pd.Series:
    """Share of each load (column) in a country's measured load energy."""
    energy = p_set.clip(lower=0.0).multiply(weights, axis=0).sum()
    if energy.sum() <= 0:
        return pd.Series(1.0 / len(energy), index=energy.index)
    return energy / energy.sum()


def flat_load(energy_mwh: float, split: pd.Series, weights: pd.Series) -> pd.DataFrame:
    """Snapshot × load [MW]: ``energy_mwh`` over the modelled period, flat, split."""
    mw = energy_mwh / weights.sum()
    return pd.DataFrame(
        np.outer(np.ones(len(weights)), split.values * mw),
        index=weights.index,
        columns=split.index,
    )


def add_data_centre_load(
    n: pypsa.Network, loads_i: pd.Index, p_set: pd.DataFrame
) -> None:
    """``<load> data centres`` on the bus of each electricity load ``loads_i``."""
    if CARRIER not in n.carriers.index:
        n.add("Carrier", CARRIER)
    n.add(
        "Load",
        loads_i,
        suffix=f" {CARRIER}",
        bus=n.loads.loc[loads_i, "bus"].values,
        carrier=CARRIER,
        p_set=p_set[loads_i],
    )
