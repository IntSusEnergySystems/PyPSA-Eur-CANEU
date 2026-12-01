# SPDX-License-Identifier: MIT
"""One CO2 intensity per fuel on every link (patex.co2_intensity, 2026-12-01)."""

import pandas as pd
import pypsa
import pytest

from scripts._carbon_coherence import make_carbon_coherent

OIL, GAS = 0.27, 0.21  # arbitrary, above technology-data's


def network():
    n = pypsa.Network()
    n.set_snapshots(pd.RangeIndex(2))
    for bus, carrier in [
        ("EU oil", "oil"), ("BE gas", "gas"), ("BE H2", "H2"), ("BE biomass", "solid biomass"),
        ("BE biogas", "biogas"), ("co2 atmosphere", "co2"), ("BE co2 stored", "co2 stored"),
        ("BE AC", "AC"), ("BE naphtha", "naphtha for industry"),
        ("BE process emissions", "process emissions"),
    ]:
        n.add("Bus", bus, carrier=carrier)
    # electrobiofuels as upstream builds it: technology-data's oil content 0.2571
    n.add("Link", "BE electrobiofuels", bus0="BE biomass", bus1="EU oil", bus2="BE H2",
          bus3="co2 atmosphere", efficiency=1.325, efficiency2=-1.15,
          efficiency3=-1.325 * 0.2571, carrier="electrobiofuels")
    # biogas upgrading with capture, already coherent
    n.add("Link", "BE biogas to gas CC", bus0="BE biogas", bus1="BE gas",
          bus2="BE co2 stored", bus3="co2 atmosphere", efficiency=1.0, efficiency2=0.13,
          efficiency3=-(GAS + 0.13), carrier="biogas to gas CC")
    # a 2030 gas CHP with capture at last horizon's intensity (0.2), 90 % captured
    n.add("Link", "BE gas CHP CC-2030", bus0="BE gas", bus1="BE AC", bus2="co2 atmosphere",
          bus3="BE co2 stored", efficiency=0.4, efficiency2=0.02, efficiency3=0.18,
          carrier="urban central gas CHP CC")
    # naphtha: carbon into products, must be left alone
    n.add("Link", "BE naphtha for industry", bus0="EU oil", bus1="BE naphtha",
          bus2="BE process emissions", efficiency=1.0, efficiency2=0.016,
          carrier="naphtha for industry")
    # Fischer-Tropsch from captured CO2, coherent
    n.add("Link", "BE Fischer-Tropsch", bus0="BE H2", bus1="EU oil", bus2="BE co2 stored",
          efficiency=0.734, efficiency2=-0.734 * OIL, carrier="Fischer-Tropsch")
    return n


def carbon_residual(n, name, intensity):
    co2 = {"co2": 1.0, "co2 stored": 1.0}
    link = n.links.loc[name]
    carbon = lambda bus: co2.get(n.buses.at[bus, "carrier"],
                                 intensity.get(n.buses.at[bus, "carrier"], 0.0))
    res = carbon(link.bus0)
    for i in range(1, 4):
        bus = link.get(f"bus{i}", "")
        if bus:
            res -= link["efficiency" if i == 1 else f"efficiency{i}"] * carbon(bus)
    return res


def test_every_link_balances_its_carbon():
    n = network()
    intensity = {"oil": OIL, "gas": GAS}
    make_carbon_coherent(n, intensity)
    for name in n.links.index.drop("BE naphtha for industry"):
        assert carbon_residual(n, name, intensity) == pytest.approx(0.0, abs=1e-12), name


def test_uptake_and_split():
    n = network()
    summary = make_carbon_coherent(n, {"oil": OIL, "gas": GAS})
    assert n.links.at["BE electrobiofuels", "efficiency3"] == pytest.approx(-1.325 * OIL)
    # capture split kept: 90 % of the current intensity
    assert n.links.at["BE gas CHP CC-2030", "efficiency3"] == pytest.approx(0.9 * GAS)
    assert n.links.at["BE gas CHP CC-2030", "efficiency2"] == pytest.approx(0.1 * GAS)
    # coherent and product links untouched
    assert n.links.at["BE naphtha for industry", "efficiency2"] == 0.016
    assert set(summary.carrier) == {"electrobiofuels", "urban central gas CHP CC"}
