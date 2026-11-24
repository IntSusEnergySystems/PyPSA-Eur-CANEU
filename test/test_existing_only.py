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
    n.add("Link", "waste CHP", bus0="gas0", bus1="AC0", carrier="waste CHP",
          p_nom_extendable=True)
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
    assert lk["distribution"] and lk["electrolysis"] and lk["waste CHP"]
    assert n.links.at["DC1-reversed", "p_nom"] == 50
    assert n.global_constraints.empty
    assert counts["Link"] == 5


def test_ets_share():
    from scripts._existing_only import ets_share

    shares = {"rural": 0.0, "kerosene for aviation": 0.4, "shipping": 0.5,
              "shipping methanol": 0.6}
    assert ets_share("rural gas boiler", shares) == 0.0
    assert ets_share("shipping oil", shares) == 0.5
    assert ets_share("shipping methanol", shares) == 0.6  # longest prefix
    assert ets_share("CCGT", shares) == 1.0


def test_co2_price_on_ets_links_only():
    """Power pays the full price, a decentral boiler none, aviation its share;
    the store and removals are untouched."""
    n = pypsa.Network()
    n.set_snapshots([0])
    for b in ["el", "gas", "heat", "oil", "kero", "co2 atmosphere", "co2 stored"]:
        n.add("Bus", b)
    n.add("Link", "CCGT", bus0="gas", bus1="el", bus2="co2 atmosphere",
          carrier="CCGT", efficiency=0.5, efficiency2=0.2, marginal_cost=1.0)
    n.add("Link", "boiler", bus0="gas", bus1="heat", bus2="co2 atmosphere",
          carrier="rural gas boiler", efficiency=0.9, efficiency2=0.2)
    n.add("Link", "plane", bus0="oil", bus1="kero", bus2="co2 atmosphere",
          carrier="kerosene for aviation", efficiency2=0.27)
    n.add("Link", "CHP CC", bus0="gas", bus1="el", bus2="co2 atmosphere",
          bus3="co2 stored", carrier="urban central gas CHP CC",
          efficiency2=0.02, efficiency3=0.18)
    n.add("Link", "biogas", bus0="gas", bus1="gas", bus2="co2 atmosphere",
          carrier="biogas to gas", efficiency2=-0.2)
    n.add("Store", "co2 atmosphere", bus="co2 atmosphere", e_nom=1e3, e_min_pu=-1)
    add_co2_price(n, 74, {"rural": 0.0, "kerosene for aviation": 0.4})
    mc = n.links.marginal_cost
    assert mc["CCGT"] == pytest.approx(1.0 + 74 * 0.2)
    assert mc["boiler"] == 0.0
    assert mc["plane"] == pytest.approx(74 * 0.4 * 0.27)
    assert mc["CHP CC"] == pytest.approx(74 * 0.02)  # captured part not priced
    assert mc["biogas"] == 0.0
    assert n.stores.at["co2 atmosphere", "marginal_cost"] == 0.0


def test_co2_price_charges_emissions():
    """A plant emitting 1 t/MWh of fuel pays the price per MWh of fuel."""
    n = pypsa.Network()
    n.set_snapshots([0])
    n.add("Bus", "el")
    n.add("Bus", "fuel")
    n.add("Bus", "co2 atmosphere")
    n.add("Generator", "fuel", bus="fuel", p_nom=10, marginal_cost=10)
    n.add("Link", "plant", bus0="fuel", bus1="el", bus2="co2 atmosphere",
          carrier="coal", efficiency=1.0, efficiency2=1.0, p_nom=10)
    n.add("Store", "co2 atmosphere", bus="co2 atmosphere", e_nom=100, e_min_pu=-1)
    n.add("Load", "load", bus="el", p_set=5)
    add_co2_price(n, 74)
    n.optimize(solver_name="highs", include_objective_constant=False)
    assert n.objective == pytest.approx(5 * (10 + 74))


def test_waste_to_energy_file():
    d = pd.read_csv("data/waste_to_energy_2023.csv", comment="#", index_col=0)
    assert list(d.columns) == ["waste to energy fuel", "waste to energy co2"]
    assert len(d) == 28 and (d >= 0).all().all()
    factor = (d["waste to energy co2"] / d["waste to energy fuel"]).dropna()
    # between the municipal (91.7 t/TJ) and industrial (143 t/TJ) IPCC factors
    assert factor.between(0.329, 0.517).all()  # rounding of small values


def test_replace_heating_rows():
    from scripts._existing_only import replace_heating_rows

    existing = pd.DataFrame(
        {"gas boiler": [10.0, 0.0], "air heat pump": [1.0, 2.0]}, index=["DE", "NO"]
    )
    out = replace_heating_rows(existing, pd.DataFrame({"gas boiler": [0.5]}, index=["NO"]))
    assert out.loc["NO"].tolist() == [0.5, 0.0]
    assert out.loc["DE"].tolist() == [10.0, 1.0]
    out = replace_heating_rows(existing, pd.DataFrame({"x": [1.0]}, index=["CH"]).iloc[:, :0])
    assert out.loc["CH"].tolist() == [0.0, 0.0]  # new country
    with pytest.raises(ValueError):
        replace_heating_rows(existing, pd.DataFrame({"heat": [1.0]}, index=["NO"]))


def test_plant_efficiencies():
    from scripts._existing_only import plant_efficiencies

    df = pd.DataFrame(
        {
            "Fueltype": ["lignite", "lignite", "lignite", "coal", "nuclear"],
            "Capacity": [1000.0, 500.0, 300.0, 200.0, 1000.0],
            "Efficiency": [0.43, None, 0.35, None, 0.33],
            "grouping_year": [2020, 2020, 2020, 2020, 2020],
            "resource_class": [0, 0, 0, 0, 0],
            "bus": ["DE0", "DE0", "PL0", "DE0", "DE0"],
        }
    )
    eff = plant_efficiencies(df, pd.Series({"lignite": 0.33, "coal": 0.356}))
    assert eff.loc[(2020, "lignite", 0), "DE0"] == pytest.approx((430 + 165) / 1500)
    assert eff.loc[(2020, "lignite", 0), "PL0"] == pytest.approx(0.35)
    assert eff.loc[(2020, "coal", 0), "DE0"] == pytest.approx(0.356)
    assert "nuclear" not in eff.index.get_level_values("Fueltype")


def test_fuel_price_by_country():
    from scripts._existing_only import add_fuel_price_by_country

    n = pypsa.Network()
    n.set_snapshots([0])
    n.add("Bus", "EU lignite", carrier="lignite")
    n.add("Bus", "DE0", carrier="AC", country="DE")
    n.add("Bus", "CZ0", carrier="AC", country="CZ")
    n.add("Generator", "EU lignite", bus="EU lignite", carrier="lignite",
          marginal_cost=8.6)
    n.add("Link", "DE lig", bus0="EU lignite", bus1="DE0", carrier="lignite",
          marginal_cost=1.0)
    n.add("Link", "CZ lig", bus0="EU lignite", bus1="CZ0", carrier="lignite",
          marginal_cost=1.0)
    add_fuel_price_by_country(n, {"lignite": {"CZ": 6.7}})
    assert n.links.at["CZ lig", "marginal_cost"] == pytest.approx(1.0 - 1.9)
    assert n.links.at["DE lig", "marginal_cost"] == 1.0
    with pytest.raises(ValueError):
        add_fuel_price_by_country(n, {"coal": {"PL": 12.0}})
