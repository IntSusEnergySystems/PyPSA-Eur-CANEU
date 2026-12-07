# SPDX-License-Identifier: MIT
"""Tests of scripts/_heat_pumps.py (patex.heat_pump_cap, patex.heat_pump_profile)."""

import pandas as pd
import pypsa
import pytest

from scripts._heat_pumps import (
    LIMIT_TYPE,
    add_heat_pump_limit_constraints,
    add_heat_pump_limits,
    apply_heat_pump_profile,
    decentral_heat_demand,
    decentral_heat_pumps,
    heat_load_ceiling,
)

LOAD = [10.0, 40.0, 20.0, 10.0]  # rural heat; peak 40


def _network():
    """AA: rural + urban central heat; cheap heat pumps, expensive gas boilers."""
    n = pypsa.Network()
    n.set_snapshots(pd.RangeIndex(4))
    n.add("Carrier", ["AC", "rural heat", "urban central heat"])
    n.add("Bus", "AA0", carrier="AC", country="AA", location="AA0")
    for h in ["rural heat", "urban central heat"]:
        n.add("Bus", f"AA0 {h}", carrier=h, country="AA", location="AA0")
    n.add("Generator", "AA0 power", bus="AA0", p_nom=1e3, marginal_cost=1.0)
    n.add("Load", "AA0 rural heat", bus="AA0 rural heat",
          p_set=pd.Series(LOAD, index=n.snapshots))
    n.add("Load", "AA0 agriculture heat", bus="AA0 rural heat", p_set=0.0)
    n.add("Load", "AA0 urban central heat", bus="AA0 urban central heat", p_set=5.0)
    for h in ["rural", "urban central"]:
        # reversed link: bus0 heat, p_nom MW_th, p0 <= 0, efficiency 1/COP
        n.add("Link", f"AA0 {h} air heat pump", bus0=f"AA0 {h} heat", bus1="AA0",
              carrier=f"{h} air heat pump", p_nom=100.0, p_min_pu=-1.0, p_max_pu=0.0,
              efficiency=1 / 3)
        n.add("Link", f"AA0 {h} gas boiler", bus0="AA0", bus1=f"AA0 {h} heat",
              carrier=f"{h} gas boiler", p_nom=100.0, efficiency=1.0, marginal_cost=50.0)
    n.links_t.p_min_pu["AA0 urban central air heat pump"] = -1.0
    return n


def test_decentral_heat_pumps_only():
    n = _network()
    assert list(decentral_heat_pumps(n)) == ["AA0 rural air heat pump"]


def test_ceiling_follows_bus_load():
    n = _network()
    c = heat_load_ceiling(n)
    assert list(c.columns) == ["AA0 rural heat"]
    assert list(c["AA0 rural heat"]) == pytest.approx([0.25, 1.0, 0.5, 0.25])
    apply_heat_pump_profile(n)
    assert list(n.links_t.p_min_pu["AA0 rural air heat pump"]) == pytest.approx(
        [-0.25, -1.0, -0.5, -0.25]
    )
    # district heating heat pump untouched
    assert (n.links_t.p_min_pu["AA0 urban central air heat pump"] == -1.0).all()
    # existing tighter bound kept
    n.links_t.p_min_pu.loc[0, "AA0 rural air heat pump"] = -0.1
    apply_heat_pump_profile(n)
    assert n.links_t.p_min_pu.at[0, "AA0 rural air heat pump"] == pytest.approx(-0.1)


def test_profile_limits_output():
    # heat pump 20 MW_th following the load: at most 20 x load/40 = half of each hour
    n = _network()
    n.links.loc["AA0 rural air heat pump", "p_nom"] = 20.0
    apply_heat_pump_profile(n)
    n.optimize(solver_name="highs", include_objective_constant=False)
    heat = -n.links_t.p0["AA0 rural air heat pump"]
    assert list(heat) == pytest.approx([5.0, 20.0, 10.0, 5.0])


def test_cap_on_annual_heat():
    n = _network()
    add_heat_pump_limits(n, pd.Series({"AA": 30e-6, "BB": 1.0}), ["AA"], nyears=1.0)
    glc = n.global_constraints
    assert list(glc.index) == ["heat pump limit AA"]
    assert glc.at["heat pump limit AA", "type"] == LIMIT_TYPE
    assert glc.at["heat pump limit AA", "constant"] == pytest.approx(30.0)
    n.optimize(solver_name="highs", include_objective_constant=False,
               extra_functionality=lambda n, sns: add_heat_pump_limit_constraints(n, sns))
    # without the cap the heat pump would cover the whole 80 MWh
    heat = -n.links_t.p0["AA0 rural air heat pump"]
    assert heat.sum() == pytest.approx(30.0)
    assert n.global_constraints.at["heat pump limit AA", "mu"] < 0
    # the district heating heat pump is not capped
    assert -n.links_t.p0["AA0 urban central air heat pump"].sum() == pytest.approx(20.0)


def _network_with_resistive():
    """_network() + a cheap rural resistive heater; COP varies by snapshot."""
    n = _network()
    n.add("Link", "AA0 rural resistive heater", bus0="AA0", bus1="AA0 rural heat",
          carrier="rural resistive heater", p_nom=100.0, efficiency=1.0, marginal_cost=0.0)
    n.add("Link", "AA0 urban central resistive heater", bus0="AA0",
          bus1="AA0 urban central heat", carrier="urban central resistive heater",
          p_nom=100.0, efficiency=1.0, marginal_cost=0.0)
    n.links_t.efficiency["AA0 rural air heat pump"] = pd.Series(
        [1 / 4, 1 / 2, 1 / 4, 1 / 4], index=n.snapshots)  # COP 4, 2, 4, 4
    return n


def test_decentral_resistive_heaters_only():
    from scripts._heat_pumps import decentral_resistive_heaters

    n = _network_with_resistive()
    assert list(decentral_resistive_heaters(n)) == ["AA0 rural resistive heater"]


def test_cap_on_heating_electricity():
    from scripts._heat_pumps import (
        ELECTRICITY_LIMIT_TYPE,
        add_heat_electricity_limit_constraints,
        add_heat_electricity_limits,
    )

    # rural load 80 MWh. Heat pump capped at 30 MWh of heat; electricity capped at 20 MWh.
    n = _network_with_resistive()
    add_heat_pump_limits(n, pd.Series({"AA": 30e-6}), ["AA"], nyears=1.0)
    add_heat_electricity_limits(n, pd.Series({"AA": 20e-6, "BB": 1.0}), ["AA"], nyears=1.0)
    glc = n.global_constraints
    assert glc.at["heat electricity limit AA", "type"] == ELECTRICITY_LIMIT_TYPE
    assert glc.at["heat electricity limit AA", "constant"] == pytest.approx(20.0)
    assert "heat electricity limit BB" not in glc.index

    def extra(n, sns):
        add_heat_pump_limit_constraints(n, sns)
        add_heat_electricity_limit_constraints(n, sns)

    n.optimize(solver_name="highs", include_objective_constant=False,
               extra_functionality=extra)
    hp = "AA0 rural air heat pump"
    hp_heat = -n.links_t.p0[hp]
    hp_el = n.links_t.p1[hp]
    res_el = n.links_t.p0["AA0 rural resistive heater"]
    assert hp_heat.sum() == pytest.approx(30.0)
    # heat-pump electricity uses the snapshot COP
    assert hp_el.sum() == pytest.approx((hp_heat * n.links_t.efficiency[hp]).sum())
    assert (hp_el + res_el).sum() == pytest.approx(20.0)
    assert n.global_constraints.at["heat electricity limit AA", "mu"] < 0
    # the rest of the rural heat comes from the gas boiler
    assert n.links_t.p1["AA0 rural gas boiler"].sum() == pytest.approx(
        -(80.0 - hp_heat.sum() - res_el.sum()))
    # district heating is outside the cap: its heat pump still serves all 20 MWh
    assert -n.links_t.p0["AA0 urban central air heat pump"].sum() == pytest.approx(20.0)


def test_heating_electricity_cap_without_it():
    # without the electricity cap the free resistive heater covers the rest (50 MWh)
    n = _network_with_resistive()
    add_heat_pump_limits(n, pd.Series({"AA": 30e-6}), ["AA"], nyears=1.0)
    n.optimize(solver_name="highs", include_objective_constant=False,
               extra_functionality=lambda n, sns: add_heat_pump_limit_constraints(n, sns))
    assert n.links_t.p0["AA0 rural resistive heater"].sum() == pytest.approx(50.0)


def test_decentral_heat_demand_per_country():
    # 4 snapshots weighted 2190 h each = one year; rural load mean 20 MW -> 175.2 GWh
    n = _network()
    n.snapshot_weightings.loc[:, :] = 2190.0
    d = decentral_heat_demand(n)
    assert list(d.index) == ["AA"]  # urban central heat not counted
    assert d["AA"] == pytest.approx(20.0 * 8760 / 1e6)


def test_decentral_heat_demand_country_from_location():
    # as in prepare_sector_network: heat bus without its own country
    n = _network()
    n.buses.loc["AA0 rural heat", "country"] = ""
    assert list(decentral_heat_demand(n).index) == ["AA"]


def test_decentral_heat_demand_sector_split_buses():
    # as in prepare_sector_network before the heat buses are merged
    n = _network()
    n.add("Carrier", "services rural heat")
    n.add("Bus", "AA0 services rural heat", carrier="services rural heat",
          country="", location="AA0")
    n.add("Load", "AA0 services rural heat", bus="AA0 services rural heat", p_set=10.0)
    n.add("Bus", "AA0 agriculture heat", carrier="agriculture heat", location="AA0")
    n.add("Load", "AA0 agri", bus="AA0 agriculture heat", p_set=99.0)
    n.snapshot_weightings.loc[:, :] = 2190.0
    d = decentral_heat_demand(n)
    assert d["AA"] == pytest.approx((20.0 + 10.0) * 8760 / 1e6)


def test_cap_on_resistive_electricity():
    from scripts._heat_pumps import (
        RESISTIVE_LIMIT_TYPE,
        add_resistive_limit_constraints,
        add_resistive_limits,
    )

    # rural load 80 MWh; heat pump capped at 30 MWh, resistive electricity at 20 MWh:
    # the gas boiler takes the remaining 30 MWh
    n = _network_with_resistive()
    add_heat_pump_limits(n, pd.Series({"AA": 30e-6}), ["AA"], nyears=1.0)
    add_resistive_limits(n, pd.Series({"AA": 20e-6, "BB": 1.0}), ["AA"], nyears=1.0)
    glc = n.global_constraints
    assert glc.at["resistive heat limit AA", "type"] == RESISTIVE_LIMIT_TYPE
    assert "resistive heat limit BB" not in glc.index

    def extra(n, sns):
        add_heat_pump_limit_constraints(n, sns)
        add_resistive_limit_constraints(n, sns)

    n.optimize(solver_name="highs", include_objective_constant=False,
               extra_functionality=extra)
    assert n.links_t.p0["AA0 rural resistive heater"].sum() == pytest.approx(20.0)
    assert (-n.links_t.p0["AA0 rural air heat pump"]).sum() == pytest.approx(30.0)
    assert n.links_t.p1["AA0 rural gas boiler"].sum() == pytest.approx(-30.0)
