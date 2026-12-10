# SPDX-FileCopyrightText: Contributors to PyPSA-Eur <https://github.com/pypsa/pypsa-eur>
#
# SPDX-License-Identifier: CC0-1.0

"""
Production implementation of streamlined PyPSA-EUR workflow compose rules.

This file implements the streamlined workflow structure:
base → simplified → clustered → composed → solved

All configuration is now driven by config sections rather than wildcards.
"""


def get_compose_inputs(w):
    """Determine inputs for compose rule based on foresight and horizon."""
    cfg = get_config(w)
    foresight = cfg["foresight"]
    horizon = int(w.horizon)
    sector_enabled = cfg["sector"]["enabled"]
    horizons = cfg["planning_horizons"]
    elec = cfg["electricity"]
    sector = cfg["sector"]
    import_carriers = sector["imports"]["price"] if sector["imports"]["enable"] else {}

    # Electricity-only inputs (always included)
    inputs = dict(
        **input_profile_tech(w),
        **input_class_regions(w),
        **input_conventional(w),
        tech_costs=resources("costs_{horizon}_processed.csv"),
        powerplants=(
            resources("powerplants.csv")
            if elec["conventional_carriers"]
            or elec["extendable_carriers"]["Generator"]
            or "hydro" in elec["renewable_carriers"]
            or elec["estimate_battery_capacities"]
            or (
                elec["estimate_renewable_capacities"]["enable"]
                and elec["estimate_renewable_capacities"]["from_powerplantmatching"]
            )
            or (foresight != "overnight" and horizon == horizons[0])
            else []
        ),
        hydro_capacities=ancient("data/hydro_capacities.csv"),
        unit_commitment="data/unit_commitment.csv",
        fuel_price=(
            resources("monthly_fuel_price.csv")
            if cfg["conventional"]["dynamic_fuel_price"]
            else []
        ),
        co2_price=resources("co2_price.csv"),
        nuclear_fleet=(
            cfg["nuclear_fleet"]["fleet_file"] if cfg["nuclear_fleet"]["enable"] else []
        ),
        nuclear_fleet_regions=(
            resources("onshore_regions.geojson") if cfg["nuclear_fleet"]["enable"] else []
        ),
        interconnection_projects=(
            cfg["interconnection_limits"]["projects_file"]
            if cfg["interconnection_limits"]["enable"]
            else []
        ),
        interconnection_ntc=(
            cfg["interconnection_limits"]["ntc_file"]
            if cfg["interconnection_limits"]["enable"]
            and cfg["interconnection_limits"]["ntc_file"]
            else []
        ),
        interconnection_needs=(
            cfg["interconnection_limits"]["needs_file"]
            if cfg["interconnection_limits"]["enable"]
            and cfg["interconnection_limits"]["needs_file"]
            else []
        ),
        offshore_wind_goals=(
            cfg["renewable_limits"]["offshore_goals_file"]
            if cfg["renewable_limits"]["enable"]
            else []
        ),
        renewables_planned=(
            cfg["renewable_limits"]["planned_file"]
            if cfg["renewable_limits"]["enable"]
            and cfg["renewable_limits"]["planned_file"]
            else []
        ),
        ground_pv=(
            cfg["renewable_limits"]["ground_pv_file"]
            if cfg["renewable_limits"]["enable"]
            and cfg["renewable_limits"]["ground_pv_file"]
            else []
        ),
        onshore_potential=(
            cfg["renewable_limits"]["onshore_potential_file"]
            if cfg["renewable_limits"]["enable"]
            and cfg["renewable_limits"]["onshore_potential_file"]
            else []
        ),
        existing_rooftop_share=(
            cfg["renewable_limits"]["existing_rooftop_share_file"]
            if cfg["renewable_limits"]["existing_rooftop_share_file"]
            and foresight != "overnight"
            and horizon == horizons[0]
            else []
        ),
        renewable_capacities=(
            cfg["existing_only"]["renewable_capacities_file"]
            if cfg["existing_only"]["enable"]
            and cfg["existing_only"]["renewable_capacities_file"]
            and foresight != "overnight"
            and horizon == horizons[0]
            else []
        ),
        existing_batteries=(
            cfg["existing_batteries"]["file"]
            if cfg["existing_batteries"]["enable"]
            and foresight != "overnight"
            and horizon == horizons[0]
            else []
        ),
        heating_stock_shares=(
            cfg["heating_stock"]["shares_file"]
            if cfg["heating_stock"]["enable"]
            and foresight != "overnight"
            and horizon == horizons[0]
            else []
        ),
        existing_waste_to_energy=(
            cfg["existing_only"]["waste_to_energy_file"]
            if cfg["existing_only"]["enable"] and cfg["existing_only"]["waste_to_energy_file"]
            else []
        ),
        co2_storage_projects=(
            cfg["co2_storage"]["projects_file"] if cfg["co2_storage"]["enable"] else []
        ),
        ev_charging_profiles=(
            cfg["ev_flexibility"]["charging_profile_file"]
            if cfg["ev_flexibility"]["enable"]
            else []
        ),
        eurostat=(
            resources("eurostat_energy_balances.csv")
            if cfg["co2_budget"]["relative"]
            # PatEx import limits: today's domestic production per fuel
            or (
                cfg["import_limits"]["enable"]
                and cfg["patex"]["enable"]
                and cfg["patex"]["import_limits"]
            )
            else []
        ),
        # PatEx import limits: population of the EU and of the non-PatEx countries
        # (their import caps = EU import cap per person x population)
        population=(
            rules.retrieve_jrc_ardeco.output["ardeco_pop"]
            if cfg["import_limits"]["enable"]
            and cfg["patex"]["enable"]
            and cfg["patex"]["import_limits"]
            and cfg["patex"]["fallback_import_caps"] == "eu_per_capita"
            else []
        ),
        # official production projections of the non-PatEx countries (GB, NO)
        production_projections=(
            cfg["import_limits"]["production_projections"]
            if cfg["import_limits"]["enable"]
            and cfg["patex"]["enable"]
            and cfg["patex"]["import_limits"]
            and cfg["import_limits"]["production_projections"]
            else []
        ),
        # world-market import prices per horizon (sector.imports)
        import_prices=(
            cfg["import_limits"]["import_prices"]
            if cfg["import_limits"]["enable"]
            and cfg["patex"]["enable"]
            and cfg["import_limits"]["import_prices"]
            else []
        ),
        # share of GB / NO oil production that may flow into the EU
        export_shares=(
            cfg["import_limits"]["export_shares"]
            if cfg["import_limits"]["enable"]
            and cfg["patex"]["enable"]
            and cfg["patex"]["import_limits"]
            and cfg["import_limits"]["export_shares"]
            else []
        ),
        co2=(
            rules.retrieve_ghg_emissions.output["csv"]
            if cfg["co2_budget"]["relative"]
            else []
        ),
        load=resources("electricity_demand.nc"),
        snapshot_weightings=resources("snapshot_weightings.csv"),
        network=resources("networks/clustered.nc"),
        solar_rooftop_potentials=(
            resources("solar_rooftop_potentials.csv")
            if "solar" in cfg["electricity"]["renewable_carriers"]
            else []
        ),
    )

    # Sector-specific inputs (only when sector coupling is enabled)
    if sector_enabled:
        enable_ptes = cfg["sector"]["district_heating"]["ptes"]["enable"]
        sector_inputs = dict(
            **input_heat_source_power(w),
            clustered_gas_network=(
                rules.cluster_gas_network.output.clustered_gas_network
                if sector["gas_network"] or sector["H2_retrofit"]
                else []
            ),
            gas_input_nodes_simplified=(
                rules.build_gas_input_locations.output.gas_input_nodes_simplified
                if sector["gas_network"] or {"gas", "H2"} & set(import_carriers)
                else []
            ),
            pop_weighted_energy_totals=resources("pop_weighted_energy_totals.csv"),
            pop_weighted_heat_totals=(
                resources("pop_weighted_heat_totals.csv") if sector["heating"] else []
            ),
            shipping_demand=resources("shipping_demand.csv"),
            transport_demand=resources("transport_demand.csv"),
            transport_data=resources("transport_data.csv"),
            avail_profile=resources("avail_profile.csv"),
            dsm_profile=resources("dsm_profile.csv"),
            heat_dsm_profile=resources("residential_heat_dsm_profile.csv"),
            biomass_potentials=resources("biomass_potentials_{horizon}.csv"),
            h2_cavern=(
                resources("salt_cavern_potentials.csv")
                if sector["hydrogen_underground_storage"]
                else []
            ),
            clustered_pop_layout=resources("pop_layout.csv"),
            industrial_demand=resources("industrial_energy_demand_{horizon}.csv"),
            hourly_heat_demand_total=resources("hourly_heat_demand_total.nc"),
            industrial_production=resources("industrial_production_{horizon}.csv"),
            district_heat_share=resources("district_heat_share_{horizon}.csv"),
            heating_efficiencies=resources("heating_efficiencies.csv"),
            existing_heating_distribution=resources(
                "existing_heating_distribution_{horizon}.csv"
            ),
            temp_soil_total=resources("temp_soil_total.nc"),
            temp_air_total=resources("temp_air_total.nc"),
            cop_profiles=resources("cop_profiles_{horizon}.nc"),
            direct_heat_source_utilisation_profiles=resources(
                "direct_heat_source_utilisation_profiles_{horizon}.nc"
            ),
            retro_cost=(
                resources("retro_cost.csv")
                if cfg["sector"]["retrofitting"]["retro_endogen"]
                else []
            ),
            floor_area=(
                resources("floor_area.csv")
                if cfg["sector"]["retrofitting"]["retro_endogen"]
                else []
            ),
            biomass_transport_costs=(
                resources("biomass_transport_costs.csv")
                if cfg["sector"]["biomass_transport"]
                or cfg["sector"]["biomass_spatial"]
                else []
            ),
            sequestration_potential=(
                resources("co2_sequestration_potential.csv")
                if cfg["sector"]["regional_co2_sequestration_potential"]["enable"]
                else []
            ),
            ptes_e_max_pu_profiles=(
                resources("ptes_e_max_pu_profiles_{horizon}.nc")
                if enable_ptes
                and cfg["sector"]["district_heating"]["ptes"]["dynamic_capacity"]
                else []
            ),
            ptes_direct_utilisation_profiles=(
                resources("ptes_direct_utilisation_profiles_{horizon}.nc")
                if enable_ptes
                and cfg["sector"]["district_heating"]["ptes"]["supplemental_heating"][
                    "enable"
                ]
                else []
            ),
            solar_thermal_total=(
                resources("solar_thermal_total.nc")
                if cfg["sector"]["solar_thermal"]
                else []
            ),
            egs_potentials=(
                resources("egs_potentials.csv")
                if cfg["sector"]["enhanced_geothermal"]["enable"]
                else []
            ),
            egs_overlap=(
                resources("egs_overlap.csv")
                if cfg["sector"]["enhanced_geothermal"]["enable"]
                else []
            ),
            egs_capacity_factors=(
                resources("egs_capacity_factors.csv")
                if cfg["sector"]["enhanced_geothermal"]["enable"]
                else []
            ),
            ates_potentials=(
                resources("ates_potentials_{horizon}.csv")
                if cfg["sector"]["district_heating"]["ates"]["enable"]
                else []
            ),
        )
        if cfg["patex"]["enable"]:
            for name in ("energy_totals", "parameters", "co2_intensity", "supply"):
                sector_inputs[f"patex_{name}"] = resources(f"patex_{name}_{{horizon}}.csv")
            if cfg["patex"]["cooling"]:
                sector_inputs["patex_cooling_profile"] = resources(
                    "patex_cooling_profile.nc"
                )
                sector_inputs["patex_cooling_today"] = resources(
                    "patex_cooling_today.csv"
                )
            if cfg["patex"]["data_centers"]["enable"]:
                sector_inputs["patex_data_centres_tyndp"] = (
                    "data/data_centres_tyndp2026.csv"
                )
                sector_inputs["patex_data_centres_today"] = "data/data_centres_today.csv"
            if (
                cfg["patex"]["heat_pump_cap"]
                and cfg["patex"]["heat_pump_cap_source"] == "trend"
            ):
                sector_inputs["heat_pump_trend"] = resources("heat_pump_trend.csv")
            if cfg["patex"]["resistive_heat_cap"]:
                sector_inputs["resistive_heating_today"] = resources(
                    "resistive_heating_today.csv"
                )
            if cfg["patex"]["temperature_shift"].get(int(horizon), 0.0):
                # horizon's climate: shifted heat demand and cooling profiles
                sector_inputs["hourly_heat_demand_horizon"] = resources(
                    "hourly_heat_demand_total_{horizon}.nc"
                )
                if cfg["patex"]["cooling"]:
                    sector_inputs["patex_cooling_profile_horizon"] = resources(
                        "patex_cooling_profile_{horizon}.nc"
                    )
        inputs.update(sector_inputs)

    # Add brownfield inputs for non-first horizons
    if foresight == "overnight" and len(horizons) > 1:
        raise ValueError(
            "Overnight optimization can only be run for a single planning horizon."
        )

    if horizon != horizons[0]:
        # Not first horizon - need previous network
        prev_horizon = horizons[horizons.index(horizon) - 1]

        if foresight == "myopic":
            # Myopic uses solved network from previous horizon
            inputs["network_previous"] = RESULTS + f"networks/solved_{prev_horizon}.nc"
        elif foresight == "perfect":
            # Perfect foresight uses composed network from previous horizon.
            # Format after resources() so the shared-resources policy sees the
            # {horizon} wildcard and keeps the file run-specific.
            inputs["network_previous"] = resources(
                "networks/composed_{horizon}.nc"
            ).replace("{horizon}", str(prev_horizon))
        else:
            raise ValueError(f"Invalid foresight type: {foresight}")

    # imported by compose_network.py; listed so code changes trigger reruns
    inputs["code_dependencies"] = [
        "scripts/add_electricity.py",
        "scripts/add_existing_baseyear.py",
        "scripts/add_brownfield.py",
        "scripts/prepare_network.py",
        "scripts/prepare_perfect_foresight.py",
        "scripts/prepare_sector_network.py",
        "scripts/_helpers.py",
    ]

    return inputs


# Main composition rule - combines all network building steps
rule compose_network:
    """Assembles the full network by adding electricity and sector components to the clustered grid."""
    input:
        unpack(get_compose_inputs),
    output:
        resources("networks/composed_{horizon}.nc"),
    log:
        logs("compose_network_{horizon}.log"),
    benchmark:
        benchmarks("compose_network_{horizon}")
    threads: 1
    resources:
        mem_mb=10000,
    params:
        foresight=config_provider("foresight"),
        electricity=config_provider("electricity"),
        sector=config_provider("sector"),
        clustering=config_provider("clustering"),
        clustering_temporal=config_provider("clustering", "temporal"),
        existing_capacities=config_provider("existing_capacities"),
        pypsa_eur=config_provider("pypsa_eur"),
        renewable=config_provider("renewable"),
        conventional=config_provider("conventional"),
        costs=config_provider("costs"),
        emission_prices=config_provider("costs", "emission_prices"),
        load=config_provider("load"),
        lines=config_provider("lines"),
        links=config_provider("links"),
        transmission_losses=config_provider("solving", "options", "transmission_losses"),
        industry=config_provider("industry"),
        limited_heat_sources=config_provider(
            "sector", "district_heating", "limited_heat_sources"
        ),
        countries=config_provider("countries"),
        snapshots=config_provider("snapshots"),
        drop_leap_day=config_provider("enable", "drop_leap_day"),
        energy_totals_year=config_provider("energy", "energy_totals_year"),
        horizons=config_provider("planning_horizons"),
        renewable_carriers=config_provider("electricity", "renewable_carriers"),
        conventional_carriers=config_provider("electricity", "conventional_carriers"),
        fuel_carriers=config_provider("existing_capacities", "conventional_carriers"),
        heat_pump_sources=config_provider("sector", "heat_pump_sources"),
        h2_retrofit=config_provider("sector", "H2_retrofit"),
        h2_retrofit_capacity_per_ch4=config_provider(
            "sector", "H2_retrofit_capacity_per_CH4"
        ),
        capacity_threshold=config_provider("existing_capacities", "threshold_capacity"),
        temperature_limited_stores=config_provider(
            "sector", "district_heating", "temperature_limited_stores"
        ),
        enable_ptes=config_provider("sector", "district_heating", "ptes", "enable"),
        dynamic_ptes_capacity=config_provider(
            "sector", "district_heating", "ptes", "dynamic_capacity"
        ),
        direct_utilisation_heat_sources=config_provider(
            "sector", "district_heating", "direct_utilisation_heat_sources"
        ),
        co2_budget=config_provider("co2_budget"),
        adjustments=config_provider("adjustments"),
        patex=config_provider("patex"),
        import_limits=config_provider("import_limits"),
        distribution_grid=config_provider("distribution_grid"),
        co2_storage=config_provider("co2_storage"),
        renewable_limits=config_provider("renewable_limits"),
        interconnection_limits=config_provider("interconnection_limits"),
        ev_flexibility=config_provider("ev_flexibility"),
        nuclear_fleet=config_provider("nuclear_fleet"),
        existing_only=config_provider("existing_only"),
        existing_lifetime=config_provider("existing_lifetime"),
        existing_batteries=config_provider("existing_batteries"),
        heating_stock=config_provider("heating_stock"),
    script:
        scripts("compose_network.py")
