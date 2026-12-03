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
