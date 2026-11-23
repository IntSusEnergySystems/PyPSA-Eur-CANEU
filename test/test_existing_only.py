# SPDX-License-Identifier: MIT
"""Base-year run on existing capacities (scripts/_existing_only.py)."""

import pandas as pd
import pypsa
import pytest

from scripts._existing_only import (
    add_co2_price,
    freeze_to_existing,
    override_irena,
    read_capacity_overrides,
)


def test_override_irena_replaces_listed_years_only():
    idx = pd.MultiIndex.from_tuples(
        [
            ("PV", "BE", 2023),
            ("PV", "BE", 2024),
            ("PV", "BE", 2024),  # second grid row (on/off-grid), summed
            ("Onshore", "BE", 2024),
        ],
        names=["Technology", "Country", "Year"],
    )
    irena = pd.Series([8.0, 9.0, 0.5, 3.0], index=idx)
    overrides = pd.DataFrame(
        {
            "country": ["BE", "BE"],
            "technology": ["PV", "PV"],
            "year": [2024, 2025],
            "capacity_mw": [9.6, 10.4],
        }
    )
    out = override_irena(irena, overrides)
    assert out[("PV", "BE", 2023)] == 8.0
    assert out[("PV", "BE", 2024)] == 9.6
    assert out[("PV", "BE", 2025)] == 10.4
    assert out[("Onshore", "BE", 2024)] == 3.0


def test_capacity_file_is_complete():
    df = read_capacity_overrides("data/renewable_capacities_2025.csv")
    assert set(df.technology) == {"PV", "Onshore", "Offshore"}
    assert set(df.year) == {2024, 2025}
    assert df.groupby(["country", "technology"]).size().eq(2).all()
    assert df.country.nunique() == 28
    assert (df.capacity_mw >= 0).all()


def network():
    n = pypsa.Network()
    n.set_snapshots(range(2))
    n.add("Bus", "AC0", carrier="AC")
    n.add("Bus", "AC1", carrier="AC")
    n.add("Bus", "LV0", carrier="low voltage")
    n.add("Bus", "heat0", carrier="urban central heat")
    n.add("Bus", "gas0", carrier="gas")
    n.add("Bus", "H2 0", carrier="H2")
    n.add("Bus", "battery0", carrier="battery")
    n.add("Bus", "co2 atmosphere", carrier="co2")
    n.add("Generator", "solar-2025", bus="AC0", carrier="solar",
          p_nom=5.0, p_nom_extendable=True)
    n.add("Generator", "rooftop-2025", bus="LV0", carrier="solar rooftop",
          p_nom_extendable=True)
    n.add("Generator", "gas supply", bus="gas0", carrier="gas", p_nom_extendable=True)
    n.add("Generator", "heat vent", bus="heat0", carrier="urban central heat vent",
          p_nom_extendable=True)
    n.add("StorageUnit", "PHS", bus="AC0", carrier="PHS", p_nom_extendable=True)
    n.add("Store", "battery", bus="battery0", carrier="battery", e_nom_extendable=True)
    n.add("Store", "H2 Store", bus="H2 0", carrier="H2 Store", e_nom_extendable=True)
    n.add("Store", "co2 atmosphere", bus="co2 atmosphere", carrier="co2",
          e_nom_extendable=True)
    n.add("Line", "line", bus0="AC0", bus1="AC1", x=0.1, s_nom=100, s_nom_extendable=True)
    n.add("Link", "CCGT-2025", bus0="gas0", bus1="AC0", carrier="CCGT",
          p_nom=2.0, p_nom_extendable=True)
    n.add("Link", "heat pump", bus0="LV0", bus1="heat0", carrier="urban central air heat pump",
          p_nom_extendable=True)
    n.add("Link", "battery charger", bus0="AC0", bus1="battery0", carrier="battery charger",
          p_nom_extendable=True)
    n.add("Link", "distribution", bus0="AC0", bus1="LV0",
          carrier="electricity distribution grid", p_nom_extendable=True)
    n.add("Link", "electrolysis", bus0="AC0", bus1="H2 0", carrier="H2 Electrolysis",
          p_nom_extendable=True)
    n.add("Link", "DC1", bus0="AC0", bus1="AC1", carrier="DC", p_nom=50,
          p_nom_extendable=True)
    n.add("Link", "DC1-reversed", bus0="AC1", bus1="AC0", carrier="DC", p_nom=0,
          p_nom_extendable=True)
    n.links["reversed"] = n.links.index.str.endswith("-reversed")
    n.add("GlobalConstraint", "lv_limit", type="transmission_volume_expansion_limit",
          sense="<=", constant=1.0)
    return n


def test_freeze_to_existing():
    n = network()
    counts = freeze_to_existing(n)
    g = n.generators.p_nom_extendable
    assert not g["solar-2025"] and not g["rooftop-2025"]
    assert g["gas supply"] and g["heat vent"]  # fuel supply, vents stay
    assert n.generators.at["solar-2025", "p_nom"] == 5.0  # existing vintage kept
    assert not n.storage_units.p_nom_extendable.any()
    s = n.stores.e_nom_extendable
    assert not s["battery"] and s["H2 Store"] and s["co2 atmosphere"]
    assert not n.lines.s_nom_extendable.any()
    lk = n.links.p_nom_extendable
    assert not lk[["CCGT-2025", "heat pump", "battery charger", "DC1", "DC1-reversed"]].any()
    assert lk["distribution"] and lk["electrolysis"]
    assert n.links.at["DC1-reversed", "p_nom"] == 50
    assert n.global_constraints.empty
    assert counts["Link"] == 5


def test_add_co2_price():
    n = network()
    add_co2_price(n, 74)
    assert n.stores.at["co2 atmosphere", "marginal_cost"] == -74.0
    assert n.stores.at["battery", "marginal_cost"] == 0.0


def test_co2_price_charges_emissions():
    """A unit emitting 1 t/MWh pays the price through the atmosphere store."""
    n = pypsa.Network()
    n.set_snapshots([0])
    n.add("Bus", "el")
    n.add("Bus", "fuel")
    n.add("Bus", "co2 atmosphere")
    n.add("Generator", "fuel", bus="fuel", p_nom=10, marginal_cost=10)
    n.add("Link", "plant", bus0="fuel", bus1="el", bus2="co2 atmosphere",
          efficiency=1.0, efficiency2=1.0, p_nom=10)
    n.add("Store", "co2 atmosphere", bus="co2 atmosphere", e_nom=100, e_min_pu=-1)
    n.add("Load", "load", bus="el", p_set=5)
    add_co2_price(n, 74)
    n.optimize(solver_name="highs")
    assert n.objective == pytest.approx(5 * (10 + 74))
