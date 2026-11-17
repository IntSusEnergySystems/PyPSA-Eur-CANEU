# SPDX-License-Identifier: MIT
"""Renewable (biogenic) waste from PatEx (patex.renewable_waste, audit #7)."""

from types import SimpleNamespace

import pandas as pd
import pypsa
import pytest

from scripts.prepare_sector_network import RENEWABLE_WASTE_CO2, add_patex_renewable_waste


def setup(tmp_path):
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2040-01-01", periods=3, freq="h"))
    nodes = pd.Index(["BE0 0", "NL0 0"])
    n.add("Bus", nodes, country=["BE", "NL"], carrier="AC")
    n.add("Bus", "BE0 0 urban central heat", carrier="urban central heat")
    n.add("Bus", "co2 atmosphere", carrier="co2")
    n.add("Bus", nodes + " co2 stored", carrier="co2 stored")
    pop = pd.DataFrame({"total": [1.0, 1.0], "ct": ["BE", "NL"]}, index=nodes)
    par = pd.DataFrame({"waste to energy renewable fuel": [5.0, 8.0]}, index=["BE", "NL"])
    pot = pd.DataFrame({"municipal solid waste": [10e6, 4e6]}, index=nodes)  # MWh/a
    pot.to_csv(tmp_path / "pot.csv")
    costs = pd.DataFrame(
        {"capital_cost": [100.0, 150.0, 50.0], "VOM": [1.0, 1.0, 0.0],
         "efficiency": [0.25, 0.22, 1.0], "efficiency-heat": [0.6, 0.55, 0.0],
         "lifetime": [25, 25, 25]},
        index=["waste CHP", "waste CHP CC", "biomass CHP capture"],
    )
    spatial = SimpleNamespace(co2=SimpleNamespace(nodes=nodes + " co2 stored"))
    return n, costs, pop, par, str(tmp_path / "pot.csv"), spatial


def test_min_patex_enspreso_and_must_burn(tmp_path):
    n, costs, pop, par, pot, spatial = setup(tmp_path)
    add_patex_renewable_waste(n, costs, pop, par, pot, 8760.0, spatial, capture=True,
                              cc_fraction=0.9)
    e = n.stores.e_nom.groupby(n.stores.bus.str[:2]).sum() / 1e6
    assert e["BE"] == pytest.approx(5.0)  # PatEx below ENSPRESO (10)
    assert e["NL"] == pytest.approx(4.0)  # ENSPRESO (4) below PatEx (8)
    assert (n.stores.e_initial == n.stores.e_nom).all()
    # CHP without CO2, CC variant: biogenic CO2 captured, booked from the atmosphere
    chp = n.links.loc["BE0 0 renewable waste CHP"]
    assert chp.bus2 == "BE0 0 urban central heat"
    assert n.links.at["NL0 0 renewable waste CHP", "bus2"] == ""
    cc = n.links.loc["BE0 0 renewable waste CHP CC"]
    assert cc.bus3 == "co2 atmosphere" and cc.bus4 == "BE0 0 co2 stored"
    assert cc.efficiency3 == pytest.approx(-RENEWABLE_WASTE_CO2 * 0.9)
    assert cc.efficiency4 == pytest.approx(RENEWABLE_WASTE_CO2 * 0.9)


def test_no_capture(tmp_path):
    n, costs, pop, par, pot, spatial = setup(tmp_path)
    add_patex_renewable_waste(n, costs, pop, par, pot, 8760.0, spatial, capture=False,
                              cc_fraction=0.9)
    assert not n.links.carrier.eq("renewable waste CHP CC").any()
