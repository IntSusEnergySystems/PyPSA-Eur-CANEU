# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT
"""
Solves optimal operation and capacity for a network with the option to
iteratively optimize while updating line reactances.

This script is used for optimizing the electrical network as well as the
sector coupled network.

Total annual system costs are minimised with PyPSA. The full formulation of the
linear optimal power flow (plus investment planning)
is provided in the
[documentation of PyPSA](https://docs.pypsa.org/latest/user-guide/network-optimization/).

The optimization is based on the `network.optimize` function.
Additionally, some extra constraints specified in [solve_network][] are added.
"""

import importlib
import logging
import os
import re
import sys
from functools import partial
from typing import Any

import linopy
import numpy as np
import pandas as pd
import pypsa
import xarray as xr
import yaml
from linopy.constants import SolverStatus, TerminationCondition
from linopy.remote.oetc import OetcCredentials, OetcHandler, OetcSettings
from pypsa.descriptors import get_activity_mask

from scripts._benchmark import memory_logger
from scripts._helpers import (
    PYPSA_V1,
    configure_logging,
    get,
    set_scenario_config,
)

logger = logging.getLogger(__name__)

# Allow for PyPSA versions <0.35
if PYPSA_V1:
    pypsa.network.power_flow.logger.setLevel(logging.WARNING)
else:
    pypsa.pf.logger.setLevel(logging.WARNING)


class ObjectiveValueError(Exception):
    pass


# TODO: move to compose_network
def add_land_use_constraint(n: pypsa.Network) -> None:
    """
    Add global constraints for tech capacity limit.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance

    Returns
    -------
    pypsa.Network
        Network with added land use constraints
    """
    logger.info("Add land-use constraint for perfect foresight")

    def check_p_min_p_max(p_nom_max):
        p_nom_min = n.generators[ext_i].groupby(grouper).sum().p_nom_min
        p_nom_min = p_nom_min.reindex(p_nom_max.index)
        check = (
            p_nom_min.groupby(level=[0, 1]).sum()
            > p_nom_max.groupby(level=[0, 1]).min()
        )
        if check.sum():
            logger.warning(
                f"summed p_min_pu values at node larger than technical potential {check[check].index}"
            )

    grouper = [n.generators.carrier, n.generators.bus, n.generators.build_year]
    ext_i = n.generators.p_nom_extendable
    # get technical limit per node and investment period
    p_nom_max = n.generators[ext_i].groupby(grouper).min().p_nom_max
    # drop carriers without tech limit
    p_nom_max = p_nom_max[~p_nom_max.isin([np.inf, np.nan])]
    carriers = p_nom_max.index.get_level_values(0).unique()
    gen_i = n.generators[(n.generators.carrier.isin(carriers)) & (ext_i)].index
    n.generators.loc[gen_i, "p_nom_min"] = 0
    # check minimum capacities
    check_p_min_p_max(p_nom_max)
    # adjust name to fit syntax of nominal constraint per bus
    df = p_nom_max.reset_index()
    df["name"] = df.apply(
        lambda row: (
            f"nom_max_{row['carrier']}"
            + (f"_{row['build_year']}" if row["build_year"] is not None else "")
        ),
        axis=1,
    )

    for name in df.name.unique():
        df_carrier = df[df.name == name]
        bus = df_carrier.bus
        n.buses.loc[bus, name] = df_carrier.p_nom_max.values


def add_solar_potential_constraints(n: pypsa.Network, config: dict) -> None:
    """
    Add constraint to make sure the sum capacity of all solar technologies (fixed, tracking, ets. ) is below the region potential.

    Example:
    ES1 0: total solar potential is 10 GW, meaning:
           solar potential : 10 GW
           solar-hsat potential : 8 GW (solar with single axis tracking is assumed to have higher land use)
    The constraint ensures that:
           solar_p_nom + solar_hsat_p_nom * 1.13 <= 10 GW
    """
    land_use_factors = {
        "solar-hsat": config["renewable"]["solar"]["capacity_per_sqkm"]
        / config["renewable"]["solar-hsat"]["capacity_per_sqkm"],
    }
    rename = {} if PYPSA_V1 else {"Generator-ext": "Generator"}

    solar_carriers = ["solar", "solar-hsat"]
    solar = n.generators[
        n.generators.carrier.isin(solar_carriers) & n.generators.p_nom_extendable
    ].index

    solar_today = n.generators[
        (n.generators.carrier == "solar") & (n.generators.p_nom_extendable)
    ].index
    solar_hsat = n.generators[(n.generators.carrier == "solar-hsat")].index

    if solar.empty:
        return

    land_use = pd.DataFrame(1, index=solar, columns=["land_use_factor"])
    for carrier, factor in land_use_factors.items():
        land_use = land_use.apply(
            lambda x: (x * factor) if carrier in x.name else x, axis=1
        )

    location = pd.Series(n.buses.index, index=n.buses.index)
    ggrouper = n.generators.loc[solar].bus
    rhs = (
        n.generators.loc[solar_today, "p_nom_max"]
        .groupby(n.generators.loc[solar_today].bus.map(location))
        .sum()
        - n.generators.loc[solar_hsat, "p_nom"]
        .groupby(n.generators.loc[solar_hsat].bus.map(location))
        .sum()
        * land_use_factors["solar-hsat"]
    ).clip(lower=0)

    lhs = (
        (n.model["Generator-p_nom"].rename(rename).loc[solar] * land_use.squeeze())
        .groupby(ggrouper)
        .sum()
    )

    logger.info("Adding solar potential constraint.")
    n.model.add_constraints(lhs <= rhs, name="solar_potential")


def add_co2_sequestration_limit(
    n: pypsa.Network,
    limit_dict: dict[str, float],
    planning_horizons: str | None,
) -> None:
    """
    Add a global constraint on the amount of Mt CO2 that can be sequestered.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance
    limit_dict : dict[str, float]
        CO2 sequestration potential limit constraints by year.
    planning_horizons : str, optional
        The current planning horizon year or None in perfect foresight
    """

    if not n.investment_periods.empty:
        nyears = n.snapshot_weightings.groupby(level="period").generators.sum() / 8760
        periods = n.investment_periods
        limit = pd.Series(
            {period: nyears[period] * get(limit_dict, period) for period in periods}
        )
        limit.index = limit.index.map(lambda s: f"co2_sequestration_limit-{s}")
        names = limit.index
    else:
        nyears = n.snapshot_weightings.generators.sum() / 8760
        limit = get(limit_dict, int(planning_horizons)) * nyears
        periods = np.nan
        names = "co2_sequestration_limit"

    n.add(
        "GlobalConstraint",
        names,
        sense=">=",
        constant=-limit * 1e6,
        type="operational_limit",
        carrier_attribute="co2 sequestered",
        investment_period=periods,
    )


VALID_GLC_SENSES = {"<=", ">=", "=="}


def get_glc_sense(glc: pd.Series) -> str:
    """Return the validated sense of a global constraint."""
    sense = glc.loc["sense"]
    if sense not in VALID_GLC_SENSES:
        raise ValueError(
            f"Unsupported sense {sense!r} for global constraint {glc.name!r}. "
            f"Expected one of {sorted(VALID_GLC_SENSES)}."
        )
    return sense


def emission_stores(n: pypsa.Network, emissions: pd.Index) -> pd.DataFrame:
    """Return the non-cyclic stores that accumulate emissions on their bus."""
    bus_carrier = n.stores.bus.map(n.buses.carrier)
    stores = n.stores[bus_carrier.isin(emissions) & ~n.stores.e_cyclic]
    seeded = stores.index[stores.e_initial.ne(0) | stores.e_initial_per_period]
    if not seeded.empty:
        raise ValueError(
            f"Emission stores {list(seeded)} start from a non-zero level "
            "(e_initial or e_initial_per_period). The CO2 constraints read the "
            "store level as cumulative emissions, which only holds from zero."
        )
    return stores


def add_carbon_constraint(n: pypsa.Network, snapshots: pd.DatetimeIndex) -> None:
    glcs = n.global_constraints.query('type == "co2_atmosphere"')
    if glcs.empty:
        return
    for name, glc in glcs.iterrows():
        carattr = glc.carrier_attribute
        emissions = n.carriers.query(f"{carattr} != 0")[carattr]

        if emissions.empty:
            continue

        stores = emission_stores(n, emissions.index)
        if not stores.empty:
            last = n.snapshot_weightings.reset_index().groupby("period").last()
            last_i = last.set_index([last.index, last.timestep]).index
            final_e = n.model["Store-e"].loc[last_i, stores.index]
            time_valid = int(glc.loc["investment_period"])
            time_i = pd.IndexSlice[time_valid, :]
            lhs = final_e.loc[time_i, :] - final_e.shift(snapshot=1).loc[time_i, :]

            rhs = glc.constant
            n.model.add_constraints(
                lhs, get_glc_sense(glc), rhs, name=f"GlobalConstraint-{name}"
            )


def add_carbon_budget_constraint(n: pypsa.Network, snapshots: pd.DatetimeIndex) -> None:
    glcs = n.global_constraints.query('type == "Co2Budget"')
    if glcs.empty:
        return
    for name, glc in glcs.iterrows():
        carattr = glc.carrier_attribute
        emissions = n.carriers.query(f"{carattr} != 0")[carattr]

        if emissions.empty:
            continue

        stores = emission_stores(n, emissions.index)
        if not stores.empty:
            last = n.snapshot_weightings.reset_index().groupby("period").last()
            last_i = last.set_index([last.index, last.timestep]).index
            final_e = n.model["Store-e"].loc[last_i, stores.index]
            time_valid = int(glc.loc["investment_period"])
            time_i = pd.IndexSlice[time_valid, :]
            weighting = n.investment_period_weightings.loc[time_valid, "years"]
            lhs = final_e.loc[time_i, :] * weighting

            rhs = glc.constant
            n.model.add_constraints(
                lhs, get_glc_sense(glc), rhs, name=f"GlobalConstraint-{name}"
            )


def add_max_growth(n: pypsa.Network, opts: dict) -> None:
    """
    Add maximum growth rates for different carriers.
    """

    # take maximum yearly difference between investment periods since historic growth is per year
    factor = n.investment_period_weightings.years.max() * opts["factor"]
    for carrier in opts["max_growth"].keys():
        max_per_period = opts["max_growth"][carrier] * factor
        logger.info(
            f"set maximum growth rate per investment period of {carrier} to {max_per_period} GW."
        )
        n.carriers.loc[carrier, "max_growth"] = max_per_period * 1e3

    for carrier in opts["max_relative_growth"].keys():
        max_r_per_period = opts["max_relative_growth"][carrier]
        logger.info(
            f"set maximum relative growth per investment period of {carrier} to {max_r_per_period}."
        )
        n.carriers.loc[carrier, "max_relative_growth"] = max_r_per_period


def add_retrofit_gas_boiler_constraint(
    n: pypsa.Network, snapshots: pd.DatetimeIndex
) -> None:
    """
    Allow retrofitting of existing gas boilers to H2 boilers and impose load-following must-run condition on existing gas boilers.
    Modifies the network in place, no return value.

    n : pypsa.Network
        The PyPSA network to be modified
    snapshots : pd.DatetimeIndex
        The snapshots of the network
    """
    c = "Link"
    # existing gas boilers
    mask = n.links.carrier.str.contains("gas boiler") & ~n.links.p_nom_extendable
    gas_i = n.links[mask].index
    mask = n.links.carrier.str.contains("retrofitted H2 boiler")
    h2_i = n.links[mask].index

    if gas_i.empty or h2_i.empty:
        return

    logger.info("Add constraint for retrofitting gas boilers to H2 boilers.")

    n.links.loc[gas_i, "p_nom_extendable"] = True
    p_nom = n.links.loc[gas_i, "p_nom"]
    n.links.loc[gas_i, "p_nom"] = 0

    # heat profile
    cols = n.loads_t.p_set.columns[
        n.loads_t.p_set.columns.str.contains("heat")
        & ~n.loads_t.p_set.columns.str.contains("industry")
        & ~n.loads_t.p_set.columns.str.contains("agriculture")
    ]
    profile = n.loads_t.p_set[cols].div(
        n.loads_t.p_set[cols].groupby(level=0).max(), level=0
    )
    # to deal if max value is zero
    profile.fillna(0, inplace=True)
    profile.rename(columns=n.loads.bus.to_dict(), inplace=True)
    profile = profile.reindex(columns=n.links.loc[gas_i, "bus1"])
    profile.columns = gas_i

    rhs = profile.mul(p_nom)

    dispatch = n.model["Link-p"]
    active = get_activity_mask(n, c, snapshots, gas_i)
    rhs = rhs[active]
    if PYPSA_V1:
        p_gas = dispatch.sel(name=gas_i)
        p_h2 = dispatch.sel(name=h2_i)
    else:
        p_gas = dispatch.sel(Link=gas_i)
        p_h2 = dispatch.sel(Link=h2_i)

    lhs = p_gas + p_h2

    n.model.add_constraints(lhs == rhs, name="gas_retrofit")


def enforce_autarky(n: pypsa.Network, only_crossborder: bool = False) -> None:
    """
    Remove transmission lines to enforce autarky.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance
    only_crossborder : bool
        If True, only remove cross-border connections. If False, remove all lines.
    """
    if only_crossborder:
        lines_rm = n.lines.loc[
            n.lines.bus0.map(n.buses.country) != n.lines.bus1.map(n.buses.country)
        ].index
        links_rm = n.links.loc[
            n.links.bus0.map(n.buses.country) != n.links.bus1.map(n.buses.country)
        ].index
    else:
        lines_rm = n.lines.index
        links_rm = n.links.loc[n.links.carrier == "DC"].index

    logger.info(
        f"Enforcing autarky: removing {len(lines_rm)} lines and {len(links_rm)} links"
    )
    n.remove("Line", lines_rm)
    n.remove("Link", links_rm)


def add_load_balance_components(n, config, sign=1):
    """
    Add load shedding or load sinks to the network with carrier 'load'.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network to be modified.
    config : dict
        The load shedding or load sinks settings.
    sign : float
        Direction of the added generators. Positive for load shedding, negative for load sinks.

    Returns
    -------
    None
        Modifies PyPSA network in place.
    """
    if "load" not in n.carriers.index:
        n.add("Carrier", "load")

    carriers = config.get("carriers", {})
    default_cost = config.get("default_cost")
    balance_comp = "shedding" if sign > 0 else "sink"

    logger.info(
        f"Add load {balance_comp} for {'all carriers' if config.get('all_carriers') else ', '.join(carriers)}."
    )

    for bus_carrier, price in carriers.items():
        buses_i = n.buses[n.buses.carrier == bus_carrier].index
        n.add(
            "Generator",
            buses_i,
            f" load {balance_comp}",
            bus=buses_i,
            carrier="load",
            marginal_cost=price,
            p_nom=np.inf,
            sign=sign,
        )

    if config.get("all_carriers", False):
        buses_rest_i = n.buses[~n.buses.carrier.isin(carriers)].index
        n.add(
            "Generator",
            buses_rest_i,
            f" load {balance_comp}",
            bus=buses_rest_i,
            carrier="load",
            marginal_cost=default_cost,
            p_nom=np.inf,
            sign=sign,
        )


def prepare_network(
    n: pypsa.Network,
    config: dict,
    solve_opts: dict,
    foresight: str,
    planning_horizons: str | None,
    co2_sequestration_potential: dict[str, float],
    limit_max_growth: dict[str, Any] | None = None,
    rolling_horizon: bool = False,
) -> None:
    """
    Prepare network with various constraints and modifications.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance
    config : dict
        Configuration dictionary
    solve_opts : Dict
        Dictionary of solving options containing clip_p_max_pu, load_shedding etc.
    foresight : str
        Planning foresight type ('myopic' or 'perfect')
    planning_horizons : str or None
        The current planning horizon year or None for perfect foresight
    co2_sequestration_potential : Dict[str, float]
        CO2 sequestration potential constraints by year

    Returns
    -------
    pypsa.Network
        Modified PyPSA network with added constraints
    """
    if "clip_p_max_pu" in solve_opts:
        for df in (
            n.generators_t.p_max_pu,
            n.generators_t.p_min_pu,
            n.links_t.p_max_pu,
            n.links_t.p_min_pu,
            n.storage_units_t.inflow,
        ):
            df.where(df.abs() > solve_opts["clip_p_max_pu"], other=0.0, inplace=True)

    # PatEx soft-link: decentral heat pumps follow the heat load of their bus
    if config.get("patex", {}).get("enable") and config["patex"].get("heat_pump_profile"):
        from scripts._heat_pumps import apply_heat_pump_profile

        apply_heat_pump_profile(n)

    if (load_shedding := solve_opts.get("load_shedding", {})).get("enable", False):
        # intersect between macroeconomic and surveybased willingness to pay
        # http://journal.frontiersin.org/article/10.3389/fenrg.2015.00055/full
        add_load_balance_components(n, load_shedding)

    if (load_sinks := solve_opts.get("load_sinks", {})).get("enable", False):
        add_load_balance_components(n, load_sinks, sign=-1)

    if solve_opts.get("curtailment_mode"):
        n.add("Carrier", "curtailment", color="#fedfed", nice_name="Curtailment")
        n.generators_t.p_min_pu = n.generators_t.p_max_pu
        buses_i = n.buses.query("carrier == 'AC'").index
        n.add(
            "Generator",
            buses_i,
            suffix=" curtailment",
            bus=buses_i,
            p_min_pu=-1,
            p_max_pu=0,
            marginal_cost=-0.1,
            carrier="curtailment",
            p_nom=1e6,
        )

    if solve_opts.get("noisy_costs"):
        for t in n.components:
            # if 'capital_cost' in t.static:
            #    t.static['capital_cost'] += 1e1 + 2.*(np.random.random(len(t.static)) - 0.5)
            if "marginal_cost" in t.static:
                t.static["marginal_cost"] += 1e-2 + 2e-3 * (
                    np.random.random(len(t.static)) - 0.5
                )

        for t in n.components[["Line", "Link"]]:
            if t.static.empty:
                continue
            t.static["capital_cost"] += (
                1e-1 + 2e-2 * (np.random.random(len(t.static)) - 0.5)
            ) * t.static["length"]

    if solve_opts.get("nhours"):
        nhours = solve_opts["nhours"]
        n.set_snapshots(n.snapshots[:nhours])
        n.snapshot_weightings[:] = 8760.0 / nhours

    if foresight == "perfect":
        add_land_use_constraint(n)
        if limit_max_growth is not None and limit_max_growth["enable"]:
            add_max_growth(n, limit_max_growth)

    # PatEx soft-link (T32): the total cap may already be in the network (PatEx value)
    if (
        n.stores.carrier.eq("co2 sequestered").any()
        and "co2_sequestration_limit" not in n.global_constraints.index
    ):
        limit_dict = co2_sequestration_potential
        add_co2_sequestration_limit(
            n, limit_dict=limit_dict, planning_horizons=planning_horizons
        )

    # Apply autarky constraint if configured
    autarky_cfg = config["electricity"]["autarky"]
    if autarky_cfg["enable"]:
        only_crossborder = autarky_cfg["by_country"]
        enforce_autarky(n, only_crossborder=only_crossborder)

    # rolling horizon disables cyclic storage
    if rolling_horizon:
        n.storage_units.cyclic_state_of_charge = False
        n.storage_units.state_of_charge_initial = 0
        n.stores.e_cyclic = False
        n.stores.e_initial = 0


def add_CCL_constraints(
    n: pypsa.Network, config: dict, planning_horizons: str | None
) -> None:
    """
    Add CCL (country & carrier limit) constraint to the network.

    Add minimum and maximum levels of generator nominal capacity per carrier
    for individual countries. Opts and path for agg_p_nom_minmax.csv must be defined
    in config.yaml. Default file is available at data/agg_p_nom_minmax.csv.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance
    config : dict
        Configuration dictionary
    planning_horizons : str, optional
        The current planning horizon year or None in perfect foresight

    Example
    -------
    scenario:
        opts: [Co2L-CCL-24h]
    electricity:
        agg_p_nom_limits: data/agg_p_nom_minmax.csv
    """

    assert planning_horizons is not None, (
        "add_CCL_constraints are not implemented for perfect foresight, yet"
    )

    agg_p_nom_minmax = pd.read_csv(
        config["solving"]["agg_p_nom_limits"]["file"], index_col=[0, 1], header=[0, 1]
    )[planning_horizons]
    logger.info("Adding generation capacity constraints per carrier and country")
    p_nom = n.model["Generator-p_nom"]

    gens = n.generators.query("p_nom_extendable")

    if not PYPSA_V1:
        gens = gens.rename_axis(index="Generator-ext")

    if config["solving"]["agg_p_nom_limits"]["agg_offwind"]:
        rename_offwind = {
            "offwind-ac": "offwind-all",
            "offwind-dc": "offwind-all",
            "offwind-float": "offwind-all",
            "offwind": "offwind-all",
        }
        gens = gens.replace(rename_offwind)
    if config["solving"]["agg_p_nom_limits"]["agg_solar"]:
        rename_solar = {
            "solar": "solar-all",
            "solar-hsat": "solar-all",
            "solar rooftop": "solar-all",
        }
        gens = gens.replace(rename_solar)
    grouper = pd.concat([gens.bus.map(n.buses.country), gens.carrier], axis=1)
    lhs = p_nom.groupby(grouper).sum().rename(bus="country")

    if config["solving"]["agg_p_nom_limits"]["include_existing"]:
        gens_cst = n.generators.query("~p_nom_extendable").rename_axis(
            index="Generator-cst"
        )
        gens_cst = gens_cst[
            (gens_cst["build_year"] + gens_cst["lifetime"]) >= int(planning_horizons)
        ]
        if config["solving"]["agg_p_nom_limits"]["agg_offwind"]:
            gens_cst = gens_cst.replace(rename_offwind)
        if config["solving"]["agg_p_nom_limits"]["agg_solar"]:
            gens_cst = gens_cst.replace(rename_solar)
        rhs_cst = (
            pd.concat(
                [gens_cst.bus.map(n.buses.country), gens_cst[["carrier", "p_nom"]]],
                axis=1,
            )
            .groupby(["bus", "carrier"])
            .sum()
        )
        rhs_cst.index = rhs_cst.index.rename({"bus": "country"})
        rhs_min = agg_p_nom_minmax["min"].dropna()
        idx_min = rhs_min.index.join(rhs_cst.index, how="left")
        rhs_min = rhs_min.reindex(idx_min).fillna(0)
        rhs = (rhs_min - rhs_cst.reindex(idx_min).fillna(0).p_nom).dropna()
        rhs[rhs < 0] = 0
        minimum = xr.DataArray(rhs).rename(dim_0="group")
    else:
        minimum = xr.DataArray(agg_p_nom_minmax["min"].dropna()).rename(dim_0="group")

    index = minimum.indexes["group"].intersection(lhs.indexes["group"])
    if not index.empty:
        n.model.add_constraints(
            lhs.sel(group=index) >= minimum.loc[index], name="agg_p_nom_min"
        )

    if config["solving"]["agg_p_nom_limits"]["include_existing"]:
        rhs_max = agg_p_nom_minmax["max"].dropna()
        idx_max = rhs_max.index.join(rhs_cst.index, how="left")
        rhs_max = rhs_max.reindex(idx_max).fillna(0)
        rhs = (rhs_max - rhs_cst.reindex(idx_max).fillna(0).p_nom).dropna()
        rhs[rhs < 0] = 0
        maximum = xr.DataArray(rhs).rename(dim_0="group")
    else:
        maximum = xr.DataArray(agg_p_nom_minmax["max"].dropna()).rename(dim_0="group")

    index = maximum.indexes["group"].intersection(lhs.indexes["group"])
    if not index.empty:
        n.model.add_constraints(
            lhs.sel(group=index) <= maximum.loc[index], name="agg_p_nom_max"
        )


def add_EQ_constraints(n, o, scaling=1e-1):
    """
    Add equity constraints to the network.

    Currently this is only implemented for the electricity sector only.

    Opts must be specified in the config.yaml.

    Parameters
    ----------
    n : pypsa.Network
    o : str

    Example
    -------
    scenario:
        opts: [Co2L-EQ0.7-24h]

    Require each country or node to on average produce a minimal share
    of its total electricity consumption itself. Example: EQ0.7c demands each country
    to produce on average at least 70% of its consumption; EQ0.7 demands
    each node to produce on average at least 70% of its consumption.
    """
    # TODO: Generalize to cover myopic and other sectors?
    float_regex = r"[0-9]*\.?[0-9]+"
    level = float(re.findall(float_regex, o)[0])
    if o[-1] == "c":
        ggrouper = n.generators.bus.map(n.buses.country)
        lgrouper = n.loads.bus.map(n.buses.country)
        sgrouper = n.storage_units.bus.map(n.buses.country)
    else:
        ggrouper = n.generators.bus
        lgrouper = n.loads.bus
        sgrouper = n.storage_units.bus
    load = (
        n.snapshot_weightings.generators
        @ n.loads_t.p_set.groupby(lgrouper, axis=1).sum()
    )
    inflow = (
        n.snapshot_weightings.stores
        @ n.storage_units_t.inflow.groupby(sgrouper, axis=1).sum()
    )
    inflow = inflow.reindex(load.index).fillna(0.0)
    rhs = scaling * (level * load - inflow)
    p = n.model["Generator-p"]
    lhs_gen = (
        (p * (n.snapshot_weightings.generators * scaling))
        .groupby(ggrouper.to_xarray())
        .sum()
        .sum("snapshot")
    )
    # TODO: double check that this is really needed, why do have to subtract the spillage
    if not n.storage_units_t.inflow.empty:
        spillage = n.model["StorageUnit-spill"]
        lhs_spill = (
            (spillage * (-n.snapshot_weightings.stores * scaling))
            .groupby(sgrouper.to_xarray())
            .sum()
            .sum("snapshot")
        )
        lhs = lhs_gen + lhs_spill
    else:
        lhs = lhs_gen
    n.model.add_constraints(lhs >= rhs, name="equity_min")


def add_BAU_constraints(n: pypsa.Network, config: dict) -> None:
    """
    Add business-as-usual (BAU) constraints for minimum capacities.

    Parameters
    ----------
    n : pypsa.Network
        PyPSA network instance
    config : dict
        Configuration dictionary containing BAU minimum capacities
    """
    mincaps = pd.Series(config["electricity"]["BAU_mincapacities"])
    p_nom = n.model["Generator-p_nom"]
    ext_i = n.generators.query("p_nom_extendable")
    ext_carrier_i = xr.DataArray(ext_i.carrier)
    if not PYPSA_V1:
        ext_carrier_i = ext_carrier_i.rename_axis("Generator-ext")
    lhs = p_nom.groupby(ext_carrier_i).sum()
    rhs = mincaps[lhs.indexes["carrier"]].rename_axis("carrier")
    n.model.add_constraints(lhs >= rhs, name="bau_mincaps")


# TODO: think about removing or make per country
def add_SAFE_constraints(n, config):
    """
    Add a capacity reserve margin of a certain fraction above the peak demand.
    Renewable generators and storage do not contribute. Ignores network.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance.
    config : dict
        Configuration dictionary.

    Example
    -------
    config.yaml requires to specify opts:

    scenario:
        opts: [Co2L-SAFE-24h]
    electricity:
        SAFE_reservemargin: 0.1
    Which sets a reserve margin of 10% above the peak demand.
    """
    peakdemand = n.loads_t.p_set.sum(axis=1).max()
    margin = 1.0 + config["electricity"]["SAFE_reservemargin"]
    reserve_margin = peakdemand * margin
    conventional_carriers = config["electricity"]["conventional_carriers"]  # noqa: F841
    ext_gens_i = n.generators.query(
        "carrier in @conventional_carriers & p_nom_extendable"
    ).index
    p_nom = n.model["Generator-p_nom"].loc[ext_gens_i]
    lhs = p_nom.sum()
    exist_conv_caps = n.generators.query(
        "~p_nom_extendable & carrier in @conventional_carriers"
    ).p_nom.sum()
    rhs = reserve_margin - exist_conv_caps
    n.model.add_constraints(lhs >= rhs, name="safe_mintotalcap")


def add_operational_reserve_margin(n, sns, config):
    """
    Build reserve margin constraints based on the formulation given in
    https://genxproject.github.io/GenX.jl/stable/Model_Reference/core/#Operational-Reserves.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance.
    sns : pd.DatetimeIndex
        Snapshots for the simulation.
    config : dict
        Configuration dictionary.

    Example
    -------
    config.yaml requires to specify operational_reserve:
    operational_reserve:
        activate: true
        epsilon_load: 0.02 # percentage of load at each snapshot
        epsilon_vres: 0.02 # percentage of VRES at each snapshot
        contingency: 4000 # MW
    """
    reserve_config = config["electricity"]["operational_reserve"]
    EPSILON_LOAD = reserve_config["epsilon_load"]
    EPSILON_VRES = reserve_config["epsilon_vres"]
    CONTINGENCY = reserve_config["contingency"]

    vres_carriers = [  # noqa: F841
        "ror" if c == "hydro" else c
        for c in config["electricity"]["renewable_carriers"]
    ]
    generator_dim = "Generator" if not PYPSA_V1 else "name"

    gen_i = n.generators.query("carrier != 'load'").index  # exclude load shedding
    fix_i = n.generators.loc[gen_i].query("not p_nom_extendable").index
    ext_i = n.generators.loc[gen_i].query("p_nom_extendable").index
    vres_i = n.generators.loc[gen_i].query("carrier in @vres_carriers").index

    # Reserve Variables
    n.model.add_variables(0, np.inf, coords=[sns, gen_i], name="Generator-r")
    reserve = n.model["Generator-r"]
    lhs = reserve.sum(generator_dim)

    # Share of extendable renewable capacities
    if not ext_i.empty and not vres_i.empty:
        capacity_factor = n.generators_t.p_max_pu[vres_i.intersection(ext_i)]
        p_nom_vres = n.model["Generator-p_nom"].loc[vres_i.intersection(ext_i)]
        if not PYPSA_V1:
            p_nom_vres = p_nom_vres.rename({"Generator-ext": "Generator"})
        lhs += (p_nom_vres * (-EPSILON_VRES * xr.DataArray(capacity_factor))).sum(
            generator_dim
        )

    # Total demand per t
    demand = n.get_switchable_as_dense("Load", "p_set").sum(axis=1)

    # VRES potential of non extendable generators
    capacity_factor = n.generators_t.p_max_pu[vres_i.difference(ext_i)]
    renewable_capacity = n.generators.p_nom[vres_i.difference(ext_i)]
    potential = (capacity_factor * renewable_capacity).sum(axis=1)

    # Right-hand-side
    rhs = EPSILON_LOAD * demand + EPSILON_VRES * potential + CONTINGENCY

    n.model.add_constraints(lhs >= rhs, name="reserve_margin")

    # additional constraint that capacity is not exceeded

    dispatch = n.model["Generator-p"].sel(name=gen_i)
    reserve = n.model["Generator-r"]
    lhs = dispatch + reserve

    p_max_pu = n.get_switchable_as_dense("Generator", "p_max_pu")

    if not ext_i.empty:
        capacity_variable = n.model["Generator-p_nom"].sel(name=ext_i)
        if not PYPSA_V1:
            capacity_variable = capacity_variable.rename({"Generator-ext": "Generator"})
        lhs -= capacity_variable * xr.DataArray(p_max_pu[ext_i])

    capacity_fixed = n.generators.p_nom[fix_i]
    rhs = (p_max_pu[fix_i] * capacity_fixed).reindex(columns=gen_i, fill_value=0)

    n.model.add_constraints(lhs <= rhs, name="Generator-p-reserve-upper")


def add_TES_energy_to_power_ratio_constraints(n: pypsa.Network) -> None:
    """
    Add TES constraints to the network.

    For each TES storage unit, enforce:
        Store-e_nom - etpr * Link-p_nom == 0

    Parameters
    ----------
    n : pypsa.Network
        A PyPSA network with TES and heating sectors enabled.

    Raises
    ------
    ValueError
        If no valid TES storage or charger links are found.
    RuntimeError
        If the TES storage and charger indices do not align.
    """
    indices_charger_p_nom_extendable = n.links.index[
        n.links.index.str.contains("water tanks charger|water pits charger")
        & n.links.p_nom_extendable
    ]
    indices_stores_e_nom_extendable = n.stores.index[
        n.stores.index.str.contains("water tanks|water pits")
        & n.stores.e_nom_extendable
    ]

    if indices_charger_p_nom_extendable.empty or indices_stores_e_nom_extendable.empty:
        logger.debug(
            "No valid extendable charger links or stores found for TES energy-to-power constraints.Not enforcing TES energy-to-power ratio constraints!"
        )
        return

    energy_to_power_ratio_values = n.links.loc[
        indices_charger_p_nom_extendable, "energy to power ratio"
    ].values

    linear_expr_list = []
    for charger, tes, energy_to_power_value in zip(
        indices_charger_p_nom_extendable,
        indices_stores_e_nom_extendable,
        energy_to_power_ratio_values,
    ):
        charger_var = n.model["Link-p_nom"].loc[charger]
        if not tes == charger.replace(" charger", ""):
            # e.g. "DE0 0 urban central water tanks charger-2050" -> "DE0 0 urban central water tanks-2050"
            raise RuntimeError(
                f"Charger {charger} and TES {tes} do not match. "
                "Ensure that the charger and TES are in the same location and refer to the same technology."
            )
        store_var = n.model["Store-e_nom"].loc[tes]
        linear_expr = store_var - energy_to_power_value * charger_var
        linear_expr_list.append(linear_expr)

    # Merge the individual expressions
    dim = "Store-ext, Link-ext" if PYPSA_V1 else "name"
    merged_expr = linopy.expressions.merge(
        linear_expr_list, dim=dim, cls=type(linear_expr_list[0])
    )

    n.model.add_constraints(merged_expr == 0, name="TES_energy_to_power_ratio")


def add_TES_charger_ratio_constraints(n: pypsa.Network) -> None:
    """
    Add TES charger ratio constraints.

    For each TES unit, enforce:
        Link-p_nom(charger) - efficiency * Link-p_nom(discharger) == 0

    Parameters
    ----------
    n : pypsa.Network
        A PyPSA network with TES and heating sectors enabled.

    Raises
    ------
    ValueError
        If no valid TES discharger or charger links are found.
    RuntimeError
        If the charger and discharger indices do not align.
    """
    indices_charger_p_nom_extendable = n.links.index[
        n.links.index.str.contains(
            "water tanks charger|water pits charger|aquifer thermal energy storage charger"
        )
        & n.links.p_nom_extendable
    ]
    indices_discharger_p_nom_extendable = n.links.index[
        n.links.index.str.contains(
            "water tanks discharger|water pits discharger|aquifer thermal energy storage discharger"
        )
        & n.links.p_nom_extendable
    ]

    if (
        indices_charger_p_nom_extendable.empty
        or indices_discharger_p_nom_extendable.empty
    ):
        logger.debug(
            "No valid extendable TES discharger or charger links found for TES charger ratio constraints. Not enforcing TES charger_ratio constraints."
        )
        return

    for charger, discharger in zip(
        indices_charger_p_nom_extendable, indices_discharger_p_nom_extendable
    ):
        if not charger.replace(" charger", " ") == discharger.replace(
            " discharger", " "
        ):
            # e.g. "DE0 0 urban central water tanks charger-2050" -> "DE0 0 urban central water tanks-2050"
            raise RuntimeError(
                f"Charger {charger} and discharger {discharger} do not match. "
                "Ensure that the charger and discharger are in the same location and refer to the same technology."
            )

    eff_discharger = n.links.efficiency[indices_discharger_p_nom_extendable].values
    lhs = (
        n.model["Link-p_nom"].loc[indices_charger_p_nom_extendable]
        - n.model["Link-p_nom"].loc[indices_discharger_p_nom_extendable]
        * eff_discharger
    )

    n.model.add_constraints(lhs == 0, name="TES_charger_ratio")


def add_battery_constraints(n):
    """
    Add constraint ensuring that charger = discharger, i.e.
    1 * charger_size - efficiency * discharger_size = 0
    """
    if not n.links.p_nom_extendable.any():
        return

    discharger_bool = n.links.index.str.contains("battery discharger")
    charger_bool = n.links.index.str.contains("battery charger")

    dischargers_ext = n.links[discharger_bool].query("p_nom_extendable").index
    chargers_ext = n.links[charger_bool].query("p_nom_extendable").index

    eff = n.links.efficiency[dischargers_ext].values
    lhs = (
        n.model["Link-p_nom"].loc[chargers_ext]
        - n.model["Link-p_nom"].loc[dischargers_ext] * eff
    )

    n.model.add_constraints(lhs == 0, name="Link-charger_ratio")


def add_lossy_bidirectional_link_constraints(n):
    if not n.links.p_nom_extendable.any() or not any(n.links.get("reversed", [])):
        return

    carriers = n.links.loc[n.links.reversed, "carrier"].unique()  # noqa: F841
    backwards = n.links.query(
        "carrier in @carriers and p_nom_extendable and reversed and active"
    ).index
    forwards = backwards.str.replace("-reversed", "")
    lhs = n.model["Link-p_nom"].loc[backwards]
    rhs = n.model["Link-p_nom"].loc[forwards]
    n.model.add_constraints(lhs == rhs, name="Link-bidirectional_sync")


def add_chp_constraints(n):
    electric = (
        n.links.index.str.contains("urban central")
        & n.links.index.str.contains("CHP")
        & n.links.index.str.contains("electric")
    )
    heat = (
        n.links.index.str.contains("urban central")
        & n.links.index.str.contains("CHP")
        & n.links.index.str.contains("heat")
    )

    electric_ext = n.links[electric].query("p_nom_extendable").index
    heat_ext = n.links[heat].query("p_nom_extendable").index

    electric_fix = n.links[electric].query("~p_nom_extendable").index
    heat_fix = n.links[heat].query("~p_nom_extendable").index

    p = n.model["Link-p"]  # dimension: [time, link]

    # output ratio between heat and electricity and top_iso_fuel_line for extendable
    if not electric_ext.empty:
        p_nom = n.model["Link-p_nom"]

        lhs = (
            p_nom.loc[electric_ext]
            * (n.links.p_nom_ratio * n.links.efficiency)[electric_ext].values
            - p_nom.loc[heat_ext] * n.links.efficiency[heat_ext].values
        )
        n.model.add_constraints(lhs == 0, name="chplink-fix_p_nom_ratio")

        rename = {} if PYPSA_V1 else {"Link-ext": "Link"}
        lhs = (
            p.loc[:, electric_ext]
            + p.loc[:, heat_ext]
            - p_nom.rename(rename).loc[electric_ext]
        )
        n.model.add_constraints(lhs <= 0, name="chplink-top_iso_fuel_line_ext")

    # top_iso_fuel_line for fixed
    if not electric_fix.empty:
        lhs = p.loc[:, electric_fix] + p.loc[:, heat_fix]
        rhs = n.links.p_nom[electric_fix]
        n.model.add_constraints(lhs <= rhs, name="chplink-top_iso_fuel_line_fix")

    # back-pressure
    if not electric.empty:
        lhs = (
            p.loc[:, heat] * (n.links.efficiency[heat] * n.links.c_b[electric].values)
            - p.loc[:, electric] * n.links.efficiency[electric]
        )
        n.model.add_constraints(lhs <= rhs, name="chplink-backpressure")


def add_pipe_retrofit_constraint(n):
    """
    Add constraint for retrofitting existing CH4 pipelines to H2 pipelines.
    """
    if "reversed" not in n.links.columns:
        n.links["reversed"] = False
    gas_pipes_i = n.links.query(
        "carrier == 'gas pipeline' and p_nom_extendable and ~reversed and active"
    ).index
    h2_retrofitted_i = n.links.query(
        "carrier == 'H2 pipeline retrofitted' and p_nom_extendable and ~reversed and active"
    ).index

    if h2_retrofitted_i.empty or gas_pipes_i.empty:
        return

    p_nom = n.model["Link-p_nom"]

    config = n.config
    CH4_per_H2 = 1 / config["sector"]["H2_retrofit_capacity_per_CH4"]
    lhs = p_nom.loc[gas_pipes_i] + CH4_per_H2 * p_nom.loc[h2_retrofitted_i]
    rhs = n.links.p_nom[gas_pipes_i]
    if not PYPSA_V1:
        rhs = rhs.rename_axis("Link-ext")

    n.model.add_constraints(lhs == rhs, name="Link-pipe_retrofit")


def add_flexible_egs_constraint(n):
    """
    Upper bounds the charging capacity of the geothermal reservoir according to
    the well capacity.
    """
    well_index = n.links.loc[n.links.carrier == "geothermal heat"].index
    storage_index = n.storage_units.loc[
        n.storage_units.carrier == "geothermal heat"
    ].index

    p_nom_rhs = n.model["Link-p_nom"].loc[well_index]
    p_nom_lhs = n.model["StorageUnit-p_nom"].loc[storage_index]

    n.model.add_constraints(
        p_nom_lhs <= p_nom_rhs,
        name="upper_bound_charging_capacity_of_geothermal_reservoir",
    )


def add_import_limit_constraint(n: pypsa.Network, sns: pd.DatetimeIndex):
    """
    Add constraint for limiting green energy imports (synthetic and biomass).
    Does not include fossil fuel imports.
    """

    nyears = n.snapshot_weightings.generators.sum() / 8760

    import_links = n.links.loc[n.links.carrier.str.contains("import")].index
    import_gens = n.generators.loc[n.generators.carrier.str.contains("import")].index

    config = n.config
    limit = config["sector"]["imports"]["limit"]
    limit_sense = config["sector"]["imports"]["limit_sense"]

    if (import_links.empty and import_gens.empty) or not np.isfinite(limit):
        return

    weightings = n.snapshot_weightings.loc[sns, "generators"]

    # everything needs to be in MWh_fuel
    eff = n.links.loc[import_links, "efficiency"]

    p_gens = n.model["Generator-p"].loc[sns, import_gens]
    p_links = n.model["Link-p"].loc[sns, import_links]

    lhs = (p_gens * weightings).sum() + (p_links * eff * weightings).sum()

    rhs = limit * 1e6 * nyears

    n.model.add_constraints(lhs, limit_sense, rhs, name="import_limit")


def pool_net_flow(n: pypsa.Network, sns: pd.DatetimeIndex, pool: str, country: str):
    """
    Annual net flow of ``country`` into an EU-wide pool (MWh over the period): supply
    of its located components into the pool buses (its own import and production
    copies, its conversion links, e.g. Fischer-Tropsch) minus what its located
    components draw (boilers, transport, industry...). None if nothing is located there.
    """
    from scripts.prepare_sector_network import component_countries, pool_buses

    buses = set(pool_buses(n, pool))
    w = n.snapshot_weightings.loc[sns, "generators"]
    terms = []
    gens = n.generators.index[n.generators.bus.isin(buses)]
    gens = gens[component_countries(n, "Generator").reindex(gens).eq(country).values]
    if len(gens):
        terms.append((n.model["Generator-p"].loc[sns, gens] * w).sum())
    ports = sorted(c for c in n.links if c.startswith("bus") and c[3:].isdigit())
    where = component_countries(n, "Link")
    for port in ports:
        links = n.links.index[n.links[port].isin(buses) & where.eq(country).values]
        if links.empty:
            continue
        if port == "bus0":
            coeff = -1.0
        else:
            k = port[3:]
            coeff = n.links.loc[links, "efficiency" if k == "1" else f"efficiency{k}"]
        terms.append((n.model["Link-p"].loc[sns, links] * coeff * w).sum())
    if not terms:
        return None
    total = terms[0]
    for t in terms[1:]:
        total = total + t
    return total


def add_export_share_limits(n: pypsa.Network, sns: pd.DatetimeIndex) -> None:
    """
    ``import_limits.export_shares``: for each ``export_share`` constraint ("oil|NO",
    constant = share f), the country's net flow into the EU-wide oil pool minus its own
    green liquids (``GREEN_LIQUIDS``, not limited), "net fossil flow", is limited
    (``export_share_basis``):

    - ``production``: <= f x its oil production (its located ``oil production``
      generators);
    - ``cap``: <= f x its domestic oil cap of the horizon (the ``domestic_limit``
      constraint "oil|<country>"; production basis if it has none);
    - ``surplus``: the ``cap`` limit and <= f x (cap - D), D its own fossil oil use
      (its located fossil supply P + W, production and its world-market copies, minus
      its net fossil flow). Written on production, P <= f cap + (1 - f) D, i.e.
      ``f P - (1 - f) W + (1 - f) net <= f cap``: the same limit for a surplus country
      (W = 0), not binding for a net importer (D > cap), which covers its shortfall with
      its own world imports instead of being forced to draw from the pool.

    The rest of its production is sold outside the model. Named
    ``GlobalConstraint-<name>`` (``-surplus`` for the second one; dual in ``mu``).
    """
    from scripts._import_limits_config import GREEN_LIQUIDS
    from scripts.prepare_sector_network import component_countries, pool_buses

    glcs = n.global_constraints[n.global_constraints.type == "export_share"]
    cfg = n.config.get("import_limits", {}) if hasattr(n, "config") else {}
    basis = cfg.get("export_share_basis", "production")
    caps = n.global_constraints[n.global_constraints.type == "domestic_limit"]
    caps = caps.set_index("carrier_attribute").constant
    w = n.snapshot_weightings.loc[sns, "generators"]
    buses = set(pool_buses(n, "oil"))
    gen_ct = component_countries(n, "Generator")
    link_ct = component_countries(n, "Link")
    green_carriers = GREEN_LIQUIDS["Generator"]
    for name, glc in glcs.iterrows():
        fuel, _, country = glc.carrier_attribute.partition("|")
        net = pool_net_flow(n, sns, "oil", country)
        prod = n.generators.index[(n.generators.carrier == "oil production")
                                  & gen_ct.eq(country).values]
        if net is None or prod.empty:
            logger.info(f"{name}: no pool flow or production, constraint skipped")
            continue
        cap = caps.get(f"{fuel}|{country}") if basis in ("cap", "surplus") else None
        if basis != "production" and cap is None:
            logger.warning(f"{name}: no domestic oil cap for {country}, production basis")
        if cap is not None:
            lhs = net  # <= share x cap (constant), right-hand side below
        else:
            lhs = net - glc.constant * (n.model["Generator-p"].loc[sns, prod] * w).sum()
        green = n.generators.index[n.generators.carrier.isin(green_carriers)
                                   & n.generators.bus.isin(buses)
                                   & gen_ct.eq(country).values]
        if len(green):
            lhs = lhs - (n.model["Generator-p"].loc[sns, green] * w).sum()
        for port in sorted(c for c in n.links if c.startswith("bus") and c[3:].isdigit()
                           and c != "bus0"):
            links = n.links.index[n.links.carrier.isin(GREEN_LIQUIDS["Link"])
                                  & n.links[port].isin(buses) & link_ct.eq(country).values]
            if links.empty:
                continue
            k = port[3:]
            coeff = n.links.loc[links, "efficiency" if k == "1" else f"efficiency{k}"]
            lhs = lhs - (n.model["Link-p"].loc[sns, links] * coeff * w).sum()
        rhs = glc.constant * float(cap) if cap is not None else 0.0
        n.model.add_constraints(lhs <= rhs, name=f"GlobalConstraint-{name}")
        logger.info(f"{name}: net fossil oil flow <= {glc.constant:.3f} x "
                    + (f"cap ({rhs / 1e6:.1f} TWh)" if cap is not None else "production"))
        if basis != "surplus" or cap is None:
            continue
        f = float(glc.constant)
        world = n.generators.index[n.generators.bus.isin(buses) & gen_ct.eq(country).values
                                   & ~n.generators.carrier.isin(green_carriers)]
        world = world.difference(prod)
        surplus = f * (n.model["Generator-p"].loc[sns, prod] * w).sum() + (1 - f) * lhs
        if len(world):
            surplus = surplus - (1 - f) * (n.model["Generator-p"].loc[sns, world] * w).sum()
        n.model.add_constraints(surplus <= rhs, name=f"GlobalConstraint-{name}-surplus")
        logger.info(f"{name}: net fossil oil flow <= {f:.3f} x (cap - own fossil use)")


def add_supply_limits_per_fuel(n: pypsa.Network, sns: pd.DatetimeIndex) -> None:
    """
    Cap gross imports and domestic production per fuel (``import_limits``).

    Reads the ``GlobalConstraint`` rows of type ``import_limit`` / ``domestic_limit``
    written by ``prepare_sector_network.add_supply_limits`` (``constant`` in MWh over
    the modelled period) and sums the components of that fuel (``IMPORT_FUELS`` /
    ``DOMESTIC_FUELS``): generator dispatch, link output. ``carrier_attribute``:

    - "fuel": whole network;
    - "fuel|EU:c1,c2,...": the PatEx region, its located components and the unlocated
      (EU-wide) ones; "fuel|GB": one country outside it, its located components;
    - imports also count what comes from outside the region: gross gas / H2 pipeline
      inflow (``PIPELINES``) and, for fuels on an EU-wide pool (``POOL_FLOW_FUEL``), the
      net annual flow of each outside country into the pool (EU) or out of it (that
      country): auxiliary variables x ≥ net, y ≥ −net, x, y ≥ 0; not for the fuels of
      ``import_limits.trade_outside_caps`` (their trade between modelled regions is
      free, only imports from outside the model count).

    Named ``GlobalConstraint-<name>`` so that its dual is written to ``mu``.
    """
    from scripts._import_limits_config import (
        DOMESTIC_FUELS,
        IMPORT_FUELS,
        PIPELINES,
        POOL_FLOW_FUEL,
    )
    from scripts.prepare_sector_network import component_countries

    fuels = {"import_limit": IMPORT_FUELS, "domestic_limit": DOMESTIC_FUELS}
    glcs = n.global_constraints[n.global_constraints.type.isin(list(fuels))]
    weightings = n.snapshot_weightings.loc[sns, "generators"]
    bus_country = (
        n.buses.location.replace("", np.nan)
        .fillna(pd.Series(n.buses.index, n.buses.index))
        .map(n.buses.country)
    )
    flow_pool = {f: p for p, f in POOL_FLOW_FUEL.items()}
    cfg = n.config.get("import_limits", {}) if hasattr(n, "config") else {}
    penalty = cfg.get("transit_penalty", 0.0)
    # fuels whose trade between modelled regions is outside the caps (green molecules)
    untraded = set(cfg.get("trade_outside_caps", []) or [])
    outside = {
        r.partition("|")[2]
        for r in glcs.carrier_attribute
        if "|" in r and not r.partition("|")[2].startswith("EU:")
    }
    pool_vars = {}

    def pool_terms(pool: str, eu: bool, country: str | None):
        """Σ x_c (EU region) or y_country (outside country), created once per pool."""
        if pool not in pool_vars:
            pool_vars[pool] = {}
            for c in sorted(outside):
                net = pool_net_flow(n, sns, pool, c)
                if net is None:
                    continue
                x = n.model.add_variables(lower=0, name=f"pool-{pool}-{c}-to-EU")
                y = n.model.add_variables(lower=0, name=f"pool-{pool}-EU-to-{c}")
                n.model.add_constraints(x - net >= 0, name=f"pool-{pool}-{c}-export")
                n.model.add_constraints(y + net >= 0, name=f"pool-{pool}-{c}-import")
                if penalty:  # tie-break: each side imports for itself unless a cap binds
                    n.model.objective = n.model.objective + penalty * (x + y)
                pool_vars[pool][c] = (x, y)
        if eu:
            return [x for x, _ in pool_vars[pool].values()]
        return [pool_vars[pool][country][1]] if country in pool_vars[pool] else []

    for name, glc in glcs.iterrows():
        fuel, _, region = glc.carrier_attribute.partition("|")
        component, carriers = fuels[glc.type][fuel]
        static = n.static(component)
        index = static.index[static.carrier.isin(carriers)]
        eu = region.startswith("EU:")
        countries = set(region[3:].split(",")) if eu else {region}
        if region:
            where = component_countries(n, component, carriers).reindex(index)
            keep = where.isin(countries) | (where.isna() if eu else False)
            index = index[keep.values]
        terms = []
        if not index.empty:
            p = n.model[f"{component}-p"].loc[sns, index]
            if component == "Link":
                p = p * n.links.loc[index, "efficiency"]
            terms.append((p * weightings).sum())
        if region and glc.type == "import_limit" and fuel in PIPELINES and (
            fuel not in untraded
        ):
            pipes = n.links[n.links.carrier.isin(PIPELINES[fuel])]
            c0, c1 = pipes.bus0.map(bus_country), pipes.bus1.map(bus_country)
            inflow = pipes.index[~c0.isin(countries) & c0.notna() & c1.isin(countries)]
            if not inflow.empty:
                p = n.model["Link-p"].loc[sns, inflow] * n.links.loc[inflow, "efficiency"]
                terms.append((p * weightings).sum())
        if region and glc.type == "import_limit" and fuel in flow_pool and (
            fuel not in untraded
        ):
            terms += pool_terms(flow_pool[fuel], eu, None if eu else region)
        if not terms:
            logger.info(f"{name}: no component, constraint skipped")
            continue
        lhs = terms[0]
        for t in terms[1:]:
            lhs = lhs + t
        n.model.add_constraints(
            lhs, glc.sense, glc.constant, name=f"GlobalConstraint-{name}"
        )

    # Uncapped pool fuels (``uncapped_imports``, e.g. fossil oil and coal): no cap, but
    # the same tie-break on the pool flows, so that each region still imports for
    # itself. Without it the world-market import copies of the regions (identical
    # generators on one EU-wide bus, ``split_pooled_supply``) are interchangeable and
    # the solver picks one arbitrarily (2035: all of Europe's oil through CH; user,
    # 2026-12-07). Behind ``uncapped_pool_tie_break`` (default off: a run whose config
    # lacks the key, e.g. one already started, is unchanged).
    if penalty and outside and cfg.get("uncapped_pool_tie_break", False):
        for fuel in cfg.get("uncapped_imports", []) or []:
            if fuel in flow_pool and fuel not in untraded:
                pool_terms(flow_pool[fuel], True, None)
                logger.info(f"import_limits: transit tie-break on the {fuel} pool flows "
                            f"of {sorted(outside)} (uncapped fuel)")


def add_co2_atmosphere_constraint(n, snapshots):
    glcs = n.global_constraints[n.global_constraints.type == "co2_atmosphere"]

    if glcs.empty:
        return
    for name, glc in glcs.iterrows():
        carattr = glc.carrier_attribute
        emissions = n.carriers.query(f"{carattr} != 0")[carattr]

        if emissions.empty:
            continue

        stores = emission_stores(n, emissions.index)
        if not stores.empty:
            last_i = snapshots[-1]
            lhs = n.model["Store-e"].loc[last_i, stores.index]
            rhs = glc.constant

            n.model.add_constraints(
                lhs, get_glc_sense(glc), rhs, name=f"GlobalConstraint-{name}"
            )


def extra_functionality(
    n: pypsa.Network,
    snapshots: pd.DatetimeIndex,
    planning_horizons: str | None = None,
    snakemake=None,
) -> None:
    """
    Add custom constraints and functionality.

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance with config and params attributes
    snapshots : pd.DatetimeIndex
        Simulation timesteps
    planning_horizons : str, optional
        The current planning horizon year or None in perfect foresight.

    Notes
    -----
    Collects supplementary constraints which will be passed to
    ``pypsa.optimization.optimize``.

    If you want to enforce additional custom constraints, this is a good
    location to add them. The arguments ``opts`` and
    ``snakemake.config`` are expected to be attached to the network.
    """
    config = n.config
    constraints = config["solving"].get("constraints", {})
    if constraints["BAU"] and n.generators.p_nom_extendable.any():
        add_BAU_constraints(n, config)
    if constraints["SAFE"] and n.generators.p_nom_extendable.any():
        add_SAFE_constraints(n, config)
    if constraints["CCL"] and n.generators.p_nom_extendable.any():
        add_CCL_constraints(n, config, planning_horizons)

    reserve = config["electricity"].get("operational_reserve", {})
    if reserve.get("activate"):
        add_operational_reserve_margin(n, snapshots, config)

    if EQ_o := constraints["EQ"]:
        add_EQ_constraints(n, EQ_o.replace("EQ", ""))

    if {"solar-hsat", "solar"}.issubset(
        config["electricity"]["renewable_carriers"]
    ) and {"solar-hsat", "solar"}.issubset(
        config["electricity"]["extendable_carriers"]["Generator"]
    ):
        add_solar_potential_constraints(n, config)

    add_TES_energy_to_power_ratio_constraints(n)
    add_TES_charger_ratio_constraints(n)
    add_battery_constraints(n)
    add_lossy_bidirectional_link_constraints(n)
    add_pipe_retrofit_constraint(n)
    if n._multi_invest:
        add_carbon_constraint(n, snapshots)
        add_carbon_budget_constraint(n, snapshots)
        add_retrofit_gas_boiler_constraint(n, snapshots)
    else:
        add_co2_atmosphere_constraint(n, snapshots)

    if config["sector"]["enhanced_geothermal"]["enable"]:
        add_flexible_egs_constraint(n)

    if config["sector"]["imports"]["enable"]:
        add_import_limit_constraint(n, snapshots)

    if n.global_constraints.type.isin(["import_limit", "domestic_limit"]).any():
        add_supply_limits_per_fuel(n, snapshots)

    if (n.global_constraints.type == "export_share").any():
        add_export_share_limits(n, snapshots)

    # decentral heat pump heat per country (patex.heat_pump_cap)
    from scripts._heat_pumps import (
        LIMIT_TYPE as HP_LIMIT,
        add_heat_pump_limit_constraints,
    )

    if n.global_constraints.type.eq(HP_LIMIT).any():
        add_heat_pump_limit_constraints(n, snapshots)

    # decentral heating electricity per country (patex.heat_electricity_cap)
    from scripts._heat_pumps import (
        ELECTRICITY_LIMIT_TYPE as HE_LIMIT,
        add_heat_electricity_limit_constraints,
    )

    if n.global_constraints.type.eq(HE_LIMIT).any():
        add_heat_electricity_limit_constraints(n, snapshots)

    # decentral resistive heating electricity per country (patex.resistive_heat_cap)
    from scripts._heat_pumps import (
        RESISTIVE_LIMIT_TYPE as RH_LIMIT,
        add_resistive_limit_constraints,
    )

    if n.global_constraints.type.eq(RH_LIMIT).any():
        add_resistive_limit_constraints(n, snapshots)

    # cross-border capacity per border (interconnection_limits, T30)
    from scripts._interconnection_limits import (
        LIMIT_TYPE as NTC_LIMIT,
        add_interconnection_constraints,
    )

    if n.global_constraints.type.eq(NTC_LIMIT).any():
        if n._multi_invest:
            raise NotImplementedError("interconnection_limits: not with perfect foresight")
        add_interconnection_constraints(n)

    # wind and solar caps per country (renewable_limits, T31)
    from scripts._renewable_limits import (
        LIMIT_TYPE as RES_LIMIT,
        add_renewable_limit_constraints,
    )

    if n.global_constraints.type.eq(RES_LIMIT).any():
        if n._multi_invest:
            raise NotImplementedError("renewable_limits: not with perfect foresight")
        # land per MW of single-axis tracking PV relative to fixed tilt, as upstream's
        # add_solar_potential_constraints (audit #19)
        renewable = config["renewable"]
        land_factors = {}
        if "solar" in renewable and "solar-hsat" in renewable:
            land_factors["solar-hsat"] = (
                renewable["solar"]["capacity_per_sqkm"]
                / renewable["solar-hsat"]["capacity_per_sqkm"]
            )
        add_renewable_limit_constraints(n, land_factors)

    # carbon in products as in the inventory (patex.inventory_product_carbon, audit #7)
    from scripts._product_carbon import LIMIT_TYPE as PRODUCT_CARBON
    from scripts._product_carbon import add_product_carbon_constraints

    if n.global_constraints.type.eq(PRODUCT_CARBON).any():
        if n._multi_invest:
            raise NotImplementedError("inventory_product_carbon: not with perfect foresight")
        add_product_carbon_constraints(n, snapshots)

    # geological CO2 storage per country (co2_storage, T32)
    from scripts._co2_storage import LIMIT_TYPE, add_co2_storage_constraints

    if n.global_constraints.type.eq(LIMIT_TYPE).any():
        if n._multi_invest:
            raise NotImplementedError("co2_storage: not with perfect foresight")
        add_co2_storage_constraints(n, snapshots)

    if n.params.custom_extra_functionality:
        source_path = n.params.custom_extra_functionality
        assert os.path.exists(source_path), f"{source_path} does not exist"
        sys.path.append(os.path.dirname(source_path))
        module_name = os.path.splitext(os.path.basename(source_path))[0]
        module = importlib.import_module(module_name)
        custom_extra_functionality = getattr(module, module_name)
        custom_extra_functionality(n, snapshots, snakemake)


def check_objective_value(n: pypsa.Network, solving: dict, horizon: str) -> None:
    """
    Check if objective value matches expected value within tolerance.

    Parameters
    ----------
    n : pypsa.Network
        Network with solved objective
    solving : Dict
        Dictionary containing objective checking parameters
    horizon : str
        Planning horizon of the current solve, used to select the expected
        value for myopic foresight (per-horizon mapping)

    Raises
    ------
    ObjectiveValueError
        If objective value differs from expected value beyond tolerance
    """
    check_objective = solving["check_objective"]
    if not check_objective["enable"]:
        return
    atol = check_objective["atol"]
    rtol = check_objective["rtol"]
    expected_value = check_objective["expected_value"]
    if isinstance(expected_value, dict):
        expected_value = expected_value[int(horizon)]
    if not np.isclose(n.objective, expected_value, atol=atol, rtol=rtol):
        raise ObjectiveValueError(
            f"Objective value {n.objective} differs from expected value "
            f"{expected_value} by more than {atol}."
        )


def collect_kwargs(
    config: dict,
    solving: dict,
    planning_horizons: str | None = None,
    log_fn: str | None = None,
    mode: str = "single",
    horizon: int | None = None,
    overlap: int | None = None,
) -> tuple[dict, dict]:
    """
    Prepare keyword arguments separated for model creation and model solving.

    Parameters
    ----------
    config : dict
        Configuration dictionary containing solver settings
    solving : dict
        Dictionary of solving options and configuration
    planning_horizons : str, optional
        The current planning horizon year or None in perfect foresight
    log_fn : str, optional
        Path to solver log file
    mode : str, optional
        Optimization mode: 'single', 'rolling_horizon', or 'iterative'
        Default is 'single'

    Returns
    -------
    tuple[dict, dict]
        Two dictionaries: (model_kwargs, solve_kwargs)
        - model_kwargs: Arguments for n.optimize.create_model()
        - solve_kwargs: Arguments for n.optimize.solve_model()
        For 'rolling_horizon' and 'iterative' modes, returns merged kwargs
        with additional mode-specific parameters
    """
    set_of_options = solving["solver"]["options"]
    cf_solving = solving["options"]

    # Model creation kwargs
    model_kwargs = {}
    model_kwargs["multi_investment_periods"] = config["foresight"] == "perfect"
    model_kwargs["transmission_losses"] = cf_solving.get("transmission_losses", False)
    model_kwargs["linearized_unit_commitment"] = cf_solving.get(
        "linearized_unit_commitment", False
    )

    # Solve kwargs
    solver_name = solving["solver"]["name"]
    solver_options = solving["solver_options"][set_of_options] if set_of_options else {}

    solve_kwargs = {}
    solve_kwargs["solver_name"] = solver_name
    solve_kwargs["solver_options"] = solver_options
    solve_kwargs["assign_all_duals"] = cf_solving.get("assign_all_duals", False)
    solve_kwargs["io_api"] = cf_solving.get("io_api", None)
    solve_kwargs["keep_files"] = cf_solving.get("keep_files", False)

    if log_fn:
        solve_kwargs["log_fn"] = log_fn

    oetc = solving.get("oetc", None)
    if oetc:
        oetc["credentials"] = OetcCredentials(
            email=os.environ["OETC_EMAIL"], password=os.environ["OETC_PASSWORD"]
        )
        oetc["solver"] = solver_name
        oetc["solver_options"] = solver_options
        oetc_settings = OetcSettings(**oetc)
        oetc_handler = OetcHandler(oetc_settings)
        solve_kwargs["remote"] = oetc_handler

    if solver_name == "gurobi":
        logging.getLogger("gurobipy").setLevel(logging.CRITICAL)

    # Handle special modes
    if mode == "rolling_horizon":
        all_kwargs = {**model_kwargs, **solve_kwargs}
        all_kwargs["horizon"] = (
            horizon if horizon is not None else cf_solving["horizon"]
        )
        all_kwargs["overlap"] = (
            overlap if overlap is not None else cf_solving["overlap"]
        )
        return all_kwargs, {}

    elif mode == "iterative":
        all_kwargs = {**model_kwargs, **solve_kwargs}
        all_kwargs["track_iterations"] = cf_solving["track_iterations"]
        all_kwargs["min_iterations"] = cf_solving["min_iterations"]
        all_kwargs["max_iterations"] = cf_solving["max_iterations"]

        if cf_solving["post_discretization"].get("enable", False):
            logger.info("Add post-discretization parameters.")
            cf_solving["post_discretization"].pop("enable", None)
            all_kwargs.update(cf_solving["post_discretization"])

        return all_kwargs, {}

    return model_kwargs, solve_kwargs


def create_optimization_model(
    n: pypsa.Network,
    config: dict,
    params: dict,
    model_kwargs: dict,
    solve_kwargs: dict,
    planning_horizons: str | None = None,
    snakemake=None,
) -> None:
    """
    Prepare optimization problem by creating model and adding extra functionality.

    This function:
    1. Attaches config and params to network for extra_functionality
    2. Creates the optimization model
    3. Adds extra functionality (custom constraints)

    Parameters
    ----------
    n : pypsa.Network
        The PyPSA network instance
    config : dict
        Configuration dictionary containing solver settings
    params : dict
        Dictionary of solving parameters
    model_kwargs : dict
        Arguments for n.optimize.create_model()
    solve_kwargs : dict
        Arguments for n.optimize.solve_model()
    planning_horizons : str, optional
        The current planning horizon year or None in perfect foresight
    """
    # Add config and params to network for extra_functionality
    n.config = config
    n.params = params

    # Create optimization model
    logger.info("Creating optimization model...")
    n.optimize.create_model(**model_kwargs)

    # Add extra functionality (custom constraints)
    logger.info("Adding extra functionality (custom constraints)...")
    extra_functionality(n, n.snapshots, planning_horizons, snakemake=snakemake)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "solve_network",
            configfiles="config/test/config.overnight.yaml",
            horizon=2030,
        )
    configure_logging(snakemake)  # pylint: disable=E0606
    set_scenario_config(snakemake)

    solve_opts = snakemake.params.solving["options"]
    cf_solving = snakemake.params.solving["options"]

    np.random.seed(solve_opts.get("seed", 123))

    # Load network
    n = pypsa.Network(snakemake.input.network)
    planning_horizons = snakemake.wildcards.horizon

    # Prepare network (settings before solving)
    prepare_network(
        n,
        config=snakemake.config,
        solve_opts=snakemake.params.solving["options"],
        foresight=snakemake.params.foresight,
        planning_horizons=planning_horizons,
        co2_sequestration_potential=snakemake.params["co2_sequestration_potential"],
        limit_max_growth=snakemake.params["sector"]["limit_max_growth"],
        rolling_horizon=cf_solving["rolling_horizon"],
    )

    # Determine solve mode
    rolling_horizon = cf_solving["rolling_horizon"]
    skip_iterations = cf_solving.get("skip_iterations", False)

    if not n.lines.s_nom_extendable.any():
        skip_iterations = True
        logger.info("No expandable lines found. Skipping iterative solving.")

    logging_frequency = snakemake.config.get("solving", {}).get(
        "mem_logging_frequency", 30
    )

    # Solve network based on mode
    with memory_logger(
        filename=getattr(snakemake.log, "memory", None), interval=logging_frequency
    ) as mem:
        if rolling_horizon:
            logger.info("Using rolling horizon optimization...")
            all_kwargs, _ = collect_kwargs(
                snakemake.config,
                snakemake.params.solving,
                planning_horizons,
                log_fn=snakemake.log.solver,
                mode="rolling_horizon",
            )

            n.config = snakemake.config
            n.params = snakemake.params
            all_kwargs["extra_functionality"] = partial(
                extra_functionality,
                planning_horizons=planning_horizons,
                snakemake=snakemake,
            )
            n.optimize.optimize_with_rolling_horizon(**all_kwargs)
            status, condition = "", ""

        elif skip_iterations:
            logger.info("Using single-pass optimization...")
            model_kwargs, solve_kwargs = collect_kwargs(
                snakemake.config,
                snakemake.params.solving,
                planning_horizons,
                log_fn=snakemake.log.solver,
                mode="single",
            )
            create_optimization_model(
                n,
                config=snakemake.config,
                params=snakemake.params,
                model_kwargs=model_kwargs,
                solve_kwargs=solve_kwargs,
                planning_horizons=planning_horizons,
                snakemake=snakemake,
            )

            logger.info("Solving model...")
            status, condition = n.optimize.solve_model(**solve_kwargs)

        else:
            logger.info("Using iterative transmission expansion optimization...")

            all_kwargs, _ = collect_kwargs(
                snakemake.config,
                snakemake.params.solving,
                planning_horizons,
                log_fn=snakemake.log.solver,
                mode="iterative",
            )

            n.config = snakemake.config
            n.params = snakemake.params
            all_kwargs["extra_functionality"] = partial(
                extra_functionality,
                planning_horizons=planning_horizons,
                snakemake=snakemake,
            )
            status, condition = n.optimize.optimize_transmission_expansion_iteratively(
                **all_kwargs
            )

    logger.info(f"Maximum memory usage: {mem.mem_usage}")

    # Check results
    if not rolling_horizon:
        if status != SolverStatus.ok:
            logger.warning(
                f"Solving status '{status}' with termination condition '{condition}'"
            )
        check_objective_value(n, snakemake.params.solving, snakemake.wildcards.horizon)

    if condition in [
        TerminationCondition.infeasible,
        TerminationCondition.infeasible_or_unbounded,
    ]:
        labels = n.model.compute_infeasibilities()
        logger.info(f"Labels:\n{labels}")
        n.model.print_infeasibilities()
        raise RuntimeError("Solving status 'infeasible'. Infeasibilities computed.")

    if status == SolverStatus.warning:
        raise RuntimeError("Solving status 'warning'. Discarding solution.")

    n.meta = dict(snakemake.config, **dict(wildcards=dict(snakemake.wildcards)))
    n.export_to_netcdf(snakemake.output.network)

    if snakemake.output.get("model"):
        n.model.to_netcdf(snakemake.output.model)

    config_output = getattr(snakemake.output, "config", None)
    if config_output:
        with open(config_output, "w") as file:
            yaml.dump(
                n.meta,
                file,
                default_flow_style=False,
                allow_unicode=True,
                sort_keys=False,
            )
