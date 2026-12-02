# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: MIT

"""
Compose the network for one planning horizon from the electricity and
sector-coupling building blocks.

Starting from the clustered base network, the script adds the electricity
components (`add_electricity`), the sector-coupling components if enabled
(`prepare_sector_network`), applies temporal aggregation and the final
preparation for solving (`prepare_network`), and then handles the planning
horizon according to the foresight mode. In the first horizon of a myopic or
perfect foresight run, existing capacities are added (`add_existing_baseyear`).
In later myopic horizons, the optimised capacities of the previous horizon's
solved network are carried over as brownfield (`add_brownfield`). Under
perfect foresight, the horizon is stacked onto the previous composed network
to form a multi-period network (`prepare_perfect_foresight`). Finally, CO2
budget constraints and configured adjustments to costs and potentials are
applied and the network is exported for solving.
"""

import logging

import pandas as pd
import pypsa

from scripts._helpers import (
    configure_logging,
    load_costs,
    sanitize_custom_columns,
    set_scenario_config,
)
from scripts.add_brownfield import adjust_renewable_capacity_limits
from scripts.add_brownfield import main as apply_brownfield
from scripts.add_electricity import main as add_electricity_components
from scripts.add_electricity import (
    sanitize_carriers,
    sanitize_locations,
)
from scripts.add_existing_baseyear import main as add_existing_capacities
from scripts.prepare_network import (
    apply_co2_budget_constraints,
    apply_temporal_aggregation,
    maybe_adjust_costs_and_potentials,
)
from scripts.prepare_network import main as prepare_network_for_solving
from scripts._nuclear_fleet import apply_nuclear_fleet
from scripts._interconnection_limits import (
    apply_interconnection_limits,
    base_capacity,
    restore_in_service_links,
)
from scripts._renewable_limits import (
    apply_renewable_limits,
    scale_offshore_potentials,
    scale_onshore_potentials,
)
from scripts.prepare_perfect_foresight import apply_phase_outs
from scripts.prepare_perfect_foresight import main as prepare_perfect_foresight
from scripts.prepare_sector_network import (
    main as add_sector_components,
)

logger = logging.getLogger(__name__)

SECTOR_RENEWABLE_CARRIERS = {"solar rooftop"}


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake(
            "compose_network",
            run="test-run",
            horizon="2050",
        )
    configure_logging(snakemake)
    set_scenario_config(snakemake)

    # Extract configuration and parameters
    config = snakemake.config
    params = snakemake.params
    inputs = snakemake.input

    current_horizon = int(snakemake.wildcards.horizon)
    horizons = params.horizons
    foresight = params.foresight
    sector_mode = params.sector["enabled"]

    is_first_horizon = current_horizon == horizons[0]

    phase_outs = params.existing_capacities["phase_outs"]
    if phase_outs and foresight != "perfect":
        logger.warning(
            "existing_capacities.phase_outs is only applied under perfect foresight; "
            f"the {len(phase_outs)} configured rule(s) are ignored for foresight "
            f"'{foresight}', where phase-outs follow the powerplant lifetimes instead."
        )

    n = pypsa.Network(snakemake.input.network)
    n_previous = None if is_first_horizon else pypsa.Network(inputs.network_previous)
    nyears = n.snapshot_weightings.objective.sum() / 8760.0
    costs = load_costs(snakemake.input.tech_costs)

    # PatEx soft-link: CO2 intensity of gas, oil and coal from PatEx's factors
    # (weighted by its fuel use), so that PyPSA counts the CO2 PatEx counts.
    if params.patex["enable"] and params.patex["co2_intensity"]:
        import pandas as pd

        co2 = pd.read_csv(inputs.patex_co2_intensity, index_col=0)["CO2 intensity"]
        # refinery CO2 per MWh of oil is not a fuel intensity (prepare_sector_network)
        co2 = co2.drop("oil refining", errors="ignore")
        logger.info(
            "PatEx CO2 intensity [tCO2/MWh]: "
            + ", ".join(
                f"{c} {costs.at[c, 'CO2 intensity']:.4f} -> {v:.4f}"
                for c, v in co2.items()
            )
        )
        costs.loc[co2.index, "CO2 intensity"] = co2

    add_electricity_components(n, inputs, params, costs)

    if sector_mode:
        add_sector_components(n, inputs, params, costs, nyears, current_horizon)

    apply_temporal_aggregation(n, inputs, params)

    renewable_carriers = sorted(
        set(params.renewable_carriers)
        | (SECTOR_RENEWABLE_CARRIERS & set(n.generators.carrier))
    )

    # wind and solar caps per country (T31): inputs read once; offshore class
    # potentials scaled to the country cap where it is above them, before existing
    # capacity is subtracted per class (first horizon below, brownfield later)
    if params.renewable_limits["enable"]:
        if foresight == "perfect":
            raise NotImplementedError("renewable_limits: myopic or overnight only")
        limits_inputs = dict(
            goals=pd.read_csv(inputs.offshore_wind_goals),
            planned=pd.read_csv(inputs.renewables_planned)
            if params.renewable_limits["planned_file"]
            else None,
        )
        scale_offshore_potentials(
            n, int(current_horizon), params.renewable_limits, **limits_inputs
        )
        scale_onshore_potentials(
            n,
            int(current_horizon),
            params.renewable_limits,
            pd.read_csv(inputs.onshore_potential)
            if params.renewable_limits.get("onshore_potential_file")
            else None,
        )

    if foresight != "overnight" and is_first_horizon:
        add_existing_capacities(n, inputs, params, costs)
        if foresight == "myopic":
            adjust_renewable_capacity_limits(
                n, str(current_horizon), renewable_carriers
            )

    # DC links in service that upstream adds at zero capacity (Greenlink), before
    # prepare_network fixes the floors of DC links (interconnection_limits)
    if params.interconnection_limits["enable"]:
        restore_in_service_links(n, params.interconnection_limits["in_service_links"])

    prepare_network_for_solving(n, inputs, params, costs, nyears, current_horizon)

    # cross-border base = the grid as built, taken before brownfield: with a non-`opt`
    # transmission limit brownfield raises s_nom / p_nom to the previous optimum and the
    # caps would ratchet from horizon to horizon (audit #20)
    interconnection_base = (
        base_capacity(n) if params.interconnection_limits["enable"] else None
    )

    if foresight == "myopic" and not is_first_horizon:
        apply_brownfield(
            n, n_previous, inputs, params, current_horizon, renewable_carriers
        )

    # nuclear reactors from an official table, lifetime extension, must-run (T34)
    if params.nuclear_fleet["enable"]:
        apply_nuclear_fleet(
            n,
            n_previous,
            costs,
            current_horizon,
            {
                **params.nuclear_fleet,
                "fleet_file": inputs.nuclear_fleet,
                "regions_file": inputs.nuclear_fleet_regions,
            },
            params.conventional.get("nuclear", {}).get("p_max_pu"),
        )

    # wind and solar caps per country: offshore goals, planned 2030 capacity (T31)
    if params.renewable_limits["enable"]:
        apply_renewable_limits(
            n,
            int(current_horizon),
            params.renewable_limits,
            **limits_inputs,
            ground_pv=pd.read_csv(inputs.ground_pv)
            if params.renewable_limits.get("ground_pv_file")
            else None,
            onshore=pd.read_csv(inputs.onshore_potential)
            if params.renewable_limits.get("onshore_potential_file")
            else None,
        )

    # cross-border capacity per border: factor x (grid + TYNDP projects) (T30)
    if params.interconnection_limits["enable"]:
        if foresight == "perfect":
            raise NotImplementedError("interconnection_limits: myopic or overnight only")
        apply_interconnection_limits(
            n,
            int(current_horizon),
            params.interconnection_limits,
            pd.read_csv(inputs.interconnection_projects),
            pd.read_csv(inputs.interconnection_ntc)
            if params.interconnection_limits["ntc_file"]
            else None,
            base=interconnection_base,
            needs=pd.read_csv(inputs.interconnection_needs)
            if params.interconnection_limits["needs_file"]
            else None,
        )

    if foresight == "perfect":
        n = prepare_perfect_foresight(n, n_previous, params, current_horizon)
        apply_phase_outs(n, phase_outs, horizons)

    # PatEx soft-link: one CO2 intensity per fuel on every link, brownfield vintages and
    # fuels made from biogenic / captured carbon included (scripts/_carbon_coherence.py)
    if params.patex["enable"] and params.patex["co2_intensity"]:
        from scripts._carbon_coherence import FUELS, make_carbon_coherent

        make_carbon_coherent(
            n,
            {
                c: costs.at[c, "CO2 intensity"]
                for c in FUELS
                if c in costs.index and "CO2 intensity" in costs.columns
            },
        )

    apply_co2_budget_constraints(
        n, inputs=inputs, params=params, nyears=nyears, current_horizon=current_horizon
    )

    # base-year dispatch on existing capacities (existing_only, user 2026-11-23)
    if params.existing_only["enable"]:
        from scripts._existing_only import (
            add_co2_price,
            add_fuel_price_by_country,
            freeze_to_existing,
        )

        if foresight != "myopic" or len(horizons) != 1:
            raise ValueError("existing_only: myopic foresight with one planning horizon")
        freeze_to_existing(n)
        add_fuel_price_by_country(n, params.existing_only["fuel_prices_by_country"])
        if params.existing_only["co2_price"] is not None:
            add_co2_price(
                n,
                params.existing_only["co2_price"],
                params.existing_only["co2_price_shares"],
            )

    adjustments = params.adjustments
    maybe_adjust_costs_and_potentials(n, adjustments["electricity"], current_horizon)
    maybe_adjust_costs_and_potentials(n, adjustments["sector"], current_horizon)

    sanitize_custom_columns(n)
    sanitize_carriers(n, config)
    sanitize_locations(n)
    n.meta = dict(config, **dict(wildcards=dict(snakemake.wildcards)))
    if n.investment_periods.empty:
        n.consistency_check()
    else:
        logger.warning(
            "Skipping consistency check for multi-period (perfect foresight) network: "
            "known pandas/PyPSA MultiIndex limitation."
        )

    logger.info(f"Exporting composed network for horizon {current_horizon}")
    n.export_to_netcdf(snakemake.output[0])
