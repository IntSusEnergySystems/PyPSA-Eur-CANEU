# SPDX-License-Identifier: MIT
"""existing_batteries: fixed 2025 vintage of the battery fleet in the first horizon."""

import pandas as pd
import pypsa
import pytest

from scripts._existing_batteries import add_existing_batteries, read_existing_batteries


def _network():
    n = pypsa.Network()
    n.set_snapshots(range(2))
    nodes = ["BE0 0", "BE0 1", "NL0 0"]
    for node in nodes:
        n.add("Bus", node, carrier="AC")
        n.add("Bus", node + " low voltage", carrier="low voltage")
        for carrier, ac in (("battery", node), ("home battery", node + " low voltage")):
            n.add("Bus", f"{node} {carrier}", carrier=carrier)
            n.add("Store", f"{node} {carrier}-2030", bus=f"{node} {carrier}",
                  carrier=carrier, e_nom_extendable=True, e_cyclic=True,
                  capital_cost=10.0, lifetime=25.0, build_year=2030)
            n.add("Link", f"{node} {carrier} charger-2030", bus0=ac,
                  bus1=f"{node} {carrier}", carrier=f"{carrier} charger",
                  efficiency=0.98, p_nom_extendable=True, lifetime=10.0,
                  build_year=2030)
            n.add("Link", f"{node} {carrier} discharger-2030",
                  bus0=f"{node} {carrier}", bus1=ac,
                  carrier=f"{carrier} discharger", efficiency=0.98,
                  p_nom_extendable=True, lifetime=10.0, build_year=2030)
    pop = pd.DataFrame(
        {"ct": ["BE", "BE", "NL"], "fraction": [0.25, 0.75, 1.0]}, index=nodes
    )
    return n, pop


def test_fixed_vintage_split_by_population(tmp_path):
    n, pop = _network()
    fn = tmp_path / "b.csv"
    fn.write_text(
        "# comment\ncountry,carrier,e_nom_mwh,p_nom_mw\n"
        "BE,battery,400,200\nBE,home battery,800,400\nNL,battery,100,50\n"
        "FR,battery,999,999\n"
    )
    add_existing_batteries(n, read_existing_batteries(fn), pop, baseyear=2030,
                           build_year=2025, lifetime=15.0)

    s = n.stores.loc["BE0 1 battery-2025"]
    assert s.e_nom == pytest.approx(300.0)
    assert not s.e_nom_extendable
    assert s.build_year == 2025 and s.lifetime == 15.0
    assert s.bus == "BE0 1 battery" and s.e_cyclic

    ch = n.links.loc["BE0 0 home battery charger-2025"]
    dis = n.links.loc["BE0 0 home battery discharger-2025"]
    assert ch.p_nom == pytest.approx(100.0)
    assert ch.bus0 == "BE0 0 low voltage"
    # discharger delivers the power on the AC side
    assert dis.p_nom * dis.efficiency == pytest.approx(100.0)
    assert not (ch.p_nom_extendable or dis.p_nom_extendable)
    assert dis.lifetime == 15.0

    assert n.stores.loc["NL0 0 battery-2025", "e_nom"] == pytest.approx(100.0)
    assert "NL0 0 home battery-2025" not in n.stores.index  # no row, no vintage
    # extendable stores of the base year untouched
    assert n.stores.loc["BE0 1 battery-2030", "e_nom_extendable"]
    # country totals preserved
    be = n.stores.index.str.startswith("BE") & n.stores.index.str.endswith("-2025")
    assert n.stores.loc[be, "e_nom"].sum() == pytest.approx(1200.0)


def test_unknown_carrier_rejected(tmp_path):
    fn = tmp_path / "b.csv"
    fn.write_text("country,carrier,e_nom_mwh,p_nom_mw\nBE,flywheel,1,1\n")
    with pytest.raises(ValueError):
        read_existing_batteries(fn)
