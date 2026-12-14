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
- **Electricity cap** (``heat_electricity_cap``): one ``GlobalConstraint`` per PatEx
  country, type ``heat_electricity_limit``, ``constant`` = PatEx's electricity for
  building space and water heating of the horizon (bundle ``electricity {residential,
  services} {space,water}``: heat-pump plus direct electric electricity, TWh/a) in MWh
  over the modelled period. The annual electricity of its decentral heat pumps
  (``-p0 × efficiency``, efficiency = 1 / COP per snapshot) and decentral resistive
  heaters (``p0``) stays at or below it. With the heat-pump cap alone, the CO2 price
  moved the heat PatEx keeps on boilers to resistive heaters (2026-12-06 runs).
"""

import logging

import pandas as pd
import pypsa
import xarray as xr

logger = logging.getLogger(__name__)

LIMIT_TYPE = "heat_pump_limit"
ELECTRICITY_LIMIT_TYPE = "heat_electricity_limit"
RESISTIVE_LIMIT_TYPE = "resistive_heat_limit"
#: bundle columns (patex_energy_totals_{h}.csv) of PatEx's building heating electricity
HEATING_ELECTRICITY = [
    "electricity residential space",
    "electricity residential water",
    "electricity services space",
    "electricity services water",
]
DECENTRAL_HEAT = ["rural heat", "urban decentral heat"]


def decentral_heat_pumps(n: pypsa.Network) -> pd.Index:
    """Heat pump links whose heat bus (bus0) is a decentral heat bus."""
    links = n.links
    hp = links.carrier.str.contains("heat pump")
    on_decentral = links.bus0.map(n.buses.carrier).isin(DECENTRAL_HEAT)
    return links.index[hp & on_decentral]


def decentral_resistive_heaters(n: pypsa.Network) -> pd.Index:
    """Resistive heater links whose heat bus (bus1) is a decentral heat bus."""
    links = n.links
    rh = links.carrier.str.contains("resistive heater")
    on_decentral = links.bus1.map(n.buses.carrier).isin(DECENTRAL_HEAT)
    return links.index[rh & on_decentral]


def decentral_heat_demand(n: pypsa.Network) -> pd.Series:
    """Annual heat load of the decentral heat buses per country [TWh/a]."""
    # in prepare_sector_network the buses are still split by sector ("residential
    # rural heat", "services urban decentral heat", ...); merged later
    carrier = n.loads.bus.map(n.buses.carrier).fillna("")
    loads = n.loads[carrier.str.endswith(tuple(DECENTRAL_HEAT))]
    p = pd.DataFrame(
        {i: loads.at[i, "p_set"] for i in loads.index}, index=n.snapshots, dtype=float
    )
    varying = loads.index.intersection(n.loads_t.p_set.columns)
    p[varying] = n.loads_t.p_set[varying]
    w = n.snapshot_weightings.generators
    nyears = w.sum() / 8760.0
    energy = p.mul(w, axis=0).sum() / nyears / 1e6
    # country of the bus's location: heat buses get their own ``country`` only later
    # (empty while prepare_sector_network adds the components)
    country = loads.bus.map(n.buses.location).map(n.buses.country)
    return energy.groupby(country).sum()


def add_heat_pump_limits(
    n: pypsa.Network,
    heat: pd.Series,
    countries: list[str],
    nyears: float,
    source: str = "PatEx",
) -> None:
    """
    One ``heat_pump_limit`` global constraint per country of ``countries`` in ``heat``.

    ``heat``: country → heat-pump useful heat [TWh/a] (bundle ``heat pump heat``, or
    the trend share × decentral heat demand). ``constant`` in MWh over the modelled
    period (``nyears``).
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
        f"patex.heat_pump_cap: decentral heat pump heat [TWh/a] at most ({source}):\n"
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


def add_heat_electricity_limits(
    n: pypsa.Network, electricity: pd.Series, countries: list[str], nyears: float
) -> None:
    """
    One ``heat_electricity_limit`` global constraint per country of ``countries`` in
    ``electricity``.

    ``electricity``: country → PatEx electricity for building space and water heating
    [TWh/a] (sum of ``HEATING_ELECTRICITY``). ``constant`` in MWh over the modelled
    period (``nyears``).
    """
    electricity = electricity.reindex([c for c in countries if c in electricity.index]).dropna()
    for ct, value in electricity.items():
        n.add(
            "GlobalConstraint",
            f"heat electricity limit {ct}",
            type=ELECTRICITY_LIMIT_TYPE,
            carrier_attribute=ct,
            sense="<=",
            constant=value * 1e6 * nyears,
        )
    logger.info(
        "patex.heat_electricity_cap: electricity of decentral heat pumps and resistive "
        "heaters [TWh/a] at most PatEx's space and water heating electricity:\n"
        + electricity.round(2).to_string()
    )


def add_heat_electricity_limit_constraints(
    n: pypsa.Network, sns: pd.DatetimeIndex
) -> None:
    """Annual electricity of decentral heat pumps + resistive heaters per country ≤ ``constant``."""
    glcs = n.global_constraints[n.global_constraints.type == ELECTRICITY_LIMIT_TYPE]
    hps = decentral_heat_pumps(n)
    rhs = decentral_resistive_heaters(n)
    hp_country = n.links.loc[hps, "bus0"].map(n.buses.country)
    rh_country = n.links.loc[rhs, "bus1"].map(n.buses.country)
    weightings = n.snapshot_weightings.loc[sns, "generators"]
    efficiency = n.get_switchable_as_dense("Link", "efficiency", sns)
    p = n.model["Link-p"]
    for name, glc in glcs.iterrows():
        hp = hps[(hp_country == glc.carrier_attribute).values]
        rh = rhs[(rh_country == glc.carrier_attribute).values]
        terms = []
        if len(hp):
            var = p.loc[sns, hp]
            coeff = xr.DataArray(
                efficiency.loc[sns, hp].mul(weightings, axis=0).to_numpy(),
                coords={var.dims[0]: sns, var.dims[1]: hp},
            )
            # heat pump electricity = -p0 / COP (reversed link, p0 <= 0)
            terms.append(-(var * coeff).sum())
        if len(rh):
            terms.append((p.loc[sns, rh] * weightings).sum())
        if not terms:
            logger.info(f"{name}: no decentral heat pump or resistive heater, skipped")
            continue
        lhs = terms[0] if len(terms) == 1 else terms[0] + terms[1]
        n.model.add_constraints(lhs, glc.sense, glc.constant, name=f"GlobalConstraint-{name}")


def add_resistive_limits(
    n: pypsa.Network, electricity: pd.Series, countries: list[str], nyears: float
) -> None:
    """
    One ``resistive_heat_limit`` global constraint per country of ``countries`` in
    ``electricity`` (today's resistive heating electricity [TWh/a]); ``constant`` in
    MWh over the modelled period (``nyears``).
    """
    electricity = electricity.reindex(
        [c for c in countries if c in electricity.index]
    ).dropna()
    for ct, value in electricity.items():
        n.add(
            "GlobalConstraint",
            f"resistive heat limit {ct}",
            type=RESISTIVE_LIMIT_TYPE,
            carrier_attribute=ct,
            sense="<=",
            constant=value * 1e6 * nyears,
        )
    logger.info(
        "patex.resistive_heat_cap: electricity of decentral resistive heaters [TWh/a] "
        "at most today's:\n" + electricity.round(2).to_string()
    )


def add_resistive_limit_constraints(n: pypsa.Network, sns: pd.DatetimeIndex) -> None:
    """Annual electricity of the decentral resistive heaters per country ≤ ``constant``."""
    glcs = n.global_constraints[n.global_constraints.type == RESISTIVE_LIMIT_TYPE]
    rhs = decentral_resistive_heaters(n)
    country = n.links.loc[rhs, "bus1"].map(n.buses.country)
    weightings = n.snapshot_weightings.loc[sns, "generators"]
    for name, glc in glcs.iterrows():
        index = rhs[(country == glc.carrier_attribute).values]
        if index.empty:
            logger.info(f"{name}: no decentral resistive heater, constraint skipped")
            continue
        lhs = (n.model["Link-p"].loc[sns, index] * weightings).sum()
        n.model.add_constraints(lhs, glc.sense, glc.constant, name=f"GlobalConstraint-{name}")
