# SPDX-License-Identifier: MIT
"""Carbon in plastics counted as in the inventory (scripts/_product_carbon.py, audit #7)."""

import pandas as pd
import pypsa

from scripts._product_carbon import (
    add_product_carbon_constraints,
    add_product_carbon_correction,
    oil_co2_intensity,
)

F = 0.27  # t CO2 / MWh oil


def network(bio_cost=1.0, cap=None):
    """Oil pool fed by fossil refining (cost 10) and a bio liquid whose carbon is
    credited at entry; 10 MW of naphtha (no CO2), 5 MW burned (F t/MWh). CO2 store on
    the atmosphere bus, optional cap on its final level."""
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2040-01-01", periods=2, freq="h"))
    for b, c in [("EU oil primary", "oil primary"), ("EU oil", "oil"), ("bio", "bio"),
                 ("naphtha", "naphtha for industry"), ("el", "AC"),
                 ("co2 atmosphere", "co2")]:
        n.add("Bus", b, carrier=c)
    # CO2 to the atmosphere: store level; with `cap` its level stays <= cap
    n.add("Store", "co2 atmosphere", bus="co2 atmosphere", e_nom=1e6, e_min_pu=-1,
          e_max_pu=1.0 if cap is None else cap / 1e6)
    n.add("Generator", "crude", bus="EU oil primary", carrier="oil primary",
          p_nom=100, marginal_cost=10)
    n.add("Link", "refining", bus0="EU oil primary", bus1="EU oil",
          carrier="oil refining", p_nom=100)
    n.add("Generator", "bio supply", bus="bio", carrier="bio", p_nom=100,
          marginal_cost=bio_cost)
    n.add("Link", "bio to oil", bus0="bio", bus1="EU oil", bus2="co2 atmosphere",
          carrier="electrobiofuels", p_nom=100, efficiency2=-F)
    n.add("Link", "naphtha for industry", bus0="EU oil", bus1="naphtha",
          carrier="naphtha for industry", p_nom=100)
    n.add("Load", "naphtha load", bus="naphtha", p_set=10)
    n.add("Link", "oil burner", bus0="EU oil", bus1="el", bus2="co2 atmosphere",
          carrier="oil", p_nom=100, efficiency2=F)
    n.add("Load", "el load", bus="el", p_set=5)
    return n


def solve(n):
    add_product_carbon_correction(n, oil_co2_intensity(n))
    n.optimize(
        solver_name="highs",
        extra_functionality=lambda n, sns: add_product_carbon_constraints(n, sns),
    )
    return n


def co2(n):
    return n.stores_t.e["co2 atmosphere"].iloc[-1]


def test_intensity():
    assert abs(oil_co2_intensity(network()) - F) < 1e-9


def test_bound():
    n = network()
    add_product_carbon_correction(n, F)
    # 2 × F × 10 MW of naphtha
    assert abs(n.generators.at["EU bio carbon in products", "p_nom"] - 2 * F * 10) < 1e-9


def test_bio_plastics_allowed_and_count_zero():
    # cheap bio liquid supplies everything (2 h × 15 MW), plastics included: allowed
    n = solve(network(bio_cost=1.0))
    assert abs(n.generators_t.p["bio supply"].sum() - 30) < 1e-6
    assert n.generators_t.p["crude"].sum() < 1e-6
    # inventory: bio burned 0, bio in plastics 0 -> total 0 (model alone: -20 × F)
    assert abs(co2(n)) < 1e-6
    assert abs(n.generators_t.p["EU bio carbon in products"].sum() - 20 * F) < 1e-6


def test_fossil_plastics_no_correction():
    # fossil is cheap: it supplies everything, burned fossil counts, no correction
    n = solve(network(bio_cost=100.0))
    assert abs(co2(n) - 10 * F) < 1e-6
    assert n.generators_t.p["EU bio carbon in products"].sum() < 1e-6


def test_no_removal_through_plastics_under_a_cap():
    # with a cap below what fossil burning emits, bio covers the burned part; making
    # plastics from bio gives no extra room (no removal), fossil plastics stay possible
    n = solve(network(bio_cost=100.0, cap=0.0))
    burned_fossil = max(0.0, n.generators_t.p["crude"].sum() - 20)
    assert burned_fossil < 1e-6
    assert co2(n) <= 1e-6
