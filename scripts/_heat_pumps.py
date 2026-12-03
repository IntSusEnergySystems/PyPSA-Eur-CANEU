# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Decentral heat pumps of the PatEx soft-link (``patex.heat_pump_cap``,
``patex.heat_pump_profile``; reasons: ``docs/buildings.md``).

Decentral heat pumps are the heat pumps on the ``rural heat`` and ``urban decentral
heat`` buses (building heat pumps); district heating heat pumps (``urban central
heat``) are heat supply, not buildings, and are left alone. In PyPSA-Eur a heat pump
is a reversed link: ``bus0`` is the heat bus, ``p_nom`` is MW_th, ``p0 <= 0`` is its
heat output (``p_min_pu = -1``) and the efficiency to ``bus1`` is 1 / COP.

- **Cap** (``heat_pump_cap``): one ``GlobalConstraint`` per PatEx country, type
  ``heat_pump_limit``, ``constant`` = PatEx's heat-pump useful heat of the horizon
  (bundle ``heat pump heat``, TWh/a) in MWh over the modelled period. The annual heat
  output of all its decentral heat pumps (existing and new) stays at or below it.
  Written by ``prepare_sector_network``, enforced in ``solve_network``
  (``add_heat_pump_limit_constraints``; dual in ``mu``).
- **Profile** (``heat_pump_profile``): in each snapshot the heat output of a decentral
  heat pump is at most ``p_nom × L(t) / max L`` with ``L`` the total heat load of its
  bus: a building heat pump is sized on its building's demand and follows it, it
  cannot run flat while boilers take the peaks. Applied at solve time, when the
  existing heat pumps of the brownfield are in the network.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

LIMIT_TYPE = "heat_pump_limit"
DECENTRAL_HEAT = ["rural heat", "urban decentral heat"]


def decentral_heat_pumps(n: pypsa.Network) -> pd.Index:
    """Heat pump links whose heat bus (bus0) is a decentral heat bus."""
    links = n.links
    hp = links.carrier.str.contains("heat pump")
    on_decentral = links.bus0.map(n.buses.carrier).isin(DECENTRAL_HEAT)
    return links.index[hp & on_decentral]


def add_heat_pump_limits(
    n: pypsa.Network, heat: pd.Series, countries: list[str], nyears: float
) -> None:
    """
    One ``heat_pump_limit`` global constraint per country of ``countries`` in ``heat``.

    ``heat``: country → PatEx heat-pump useful heat [TWh/a] (bundle ``heat pump
    heat``). ``constant`` in MWh over the modelled period (``nyears``).
    """
    heat = heat.reindex([c for c in countries if c in heat.index]).dropna()
    for ct, value in heat.items():
        n.add(
            "GlobalConstraint",
            f"heat pump limit {ct}",
            type=LIMIT_TYPE,
            carrier_attribute=ct,
            sense="<=",
            constant=value * 1e6 * nyears,
        )
    logger.info(
        "patex.heat_pump_cap: decentral heat pump heat [TWh/a] at most PatEx's:\n"
        + heat.round(2).to_string()
    )


def add_heat_pump_limit_constraints(n: pypsa.Network, sns: pd.DatetimeIndex) -> None:
    """Annual heat of the decentral heat pumps per country ≤ ``constant``."""
    glcs = n.global_constraints[n.global_constraints.type == LIMIT_TYPE]
    hps = decentral_heat_pumps(n)
    country = n.links.loc[hps, "bus0"].map(n.buses.country)
    weightings = n.snapshot_weightings.loc[sns, "generators"]
    for name, glc in glcs.iterrows():
        index = hps[(country == glc.carrier_attribute).values]
        if index.empty:
            logger.info(f"{name}: no decentral heat pump, constraint skipped")
            continue
        # heat output = -p0 (reversed link)
        heat = -(n.model["Link-p"].loc[sns, index] * weightings).sum()
        n.model.add_constraints(heat, glc.sense, glc.constant, name=f"GlobalConstraint-{name}")


def heat_load_ceiling(n: pypsa.Network) -> pd.DataFrame:
    """
    Snapshot × decentral heat bus: total heat load / its peak (0..1).

    Buses without load are left out (their heat pumps keep ``p_min_pu``).
    """
    loads = n.loads[n.loads.bus.map(n.buses.carrier).isin(DECENTRAL_HEAT)]
    p = pd.DataFrame(
        {i: loads.at[i, "p_set"] for i in loads.index}, index=n.snapshots, dtype=float
    )
    varying = loads.index.intersection(n.loads_t.p_set.columns)
    p[varying] = n.loads_t.p_set[varying]
    total = p.T.groupby(loads.bus).sum().T
    peak = total.max()
    total = total.loc[:, peak > 0]
    return (total / peak[peak > 0]).clip(lower=0.0, upper=1.0)


def apply_heat_pump_profile(n: pypsa.Network) -> None:
    """Decentral heat pumps: heat output ≤ p_nom × heat load of their bus / its peak."""
    hps = decentral_heat_pumps(n)
    ceiling = heat_load_ceiling(n)
    bus = n.links.loc[hps, "bus0"]
    hps = hps[bus.isin(ceiling.columns).values]
    if hps.empty:
        logger.warning("patex.heat_pump_profile: no decentral heat pump on a loaded bus")
        return
    lower = -ceiling[n.links.loc[hps, "bus0"]].set_axis(hps, axis=1)
    if "p_min_pu" in n.links_t and not n.links_t.p_min_pu.empty:
        current = n.links_t.p_min_pu.reindex(columns=hps)
        current = current.fillna(n.links.loc[hps, "p_min_pu"])
    else:
        current = pd.DataFrame(
            {i: n.links.at[i, "p_min_pu"] for i in hps}, index=n.snapshots, dtype=float
        )
    # the tighter of the two (both ≤ 0)
    new = lower.where(lower > current, current)
    n.links_t.p_min_pu = pd.concat(
        [n.links_t.p_min_pu.drop(columns=hps, errors="ignore"), new], axis=1
    )
    mean = (-new).mean().mean()
    logger.info(
        f"patex.heat_pump_profile: {len(hps)} decentral heat pumps follow their bus heat "
        f"load (mean ceiling {mean:.2f} of p_nom)"
    )
