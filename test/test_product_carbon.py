# SPDX-License-Identifier: MIT
"""Carbon in products as in the inventory (scripts/_product_carbon.py, audit #7)."""

import pandas as pd
import pypsa

from scripts._product_carbon import (
    add_product_carbon_constraints,
    add_product_carbon_markers,
)


def network():
    """Oil pool fed by fossil refining (dear) and a bio liquid (cheap); 10 MW of
    naphtha feedstock and 5 MW burned; a gas pool with 3 MW of feedstock load."""
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2040-01-01", periods=2, freq="h"))
    for b, c in [("EU oil primary", "oil primary"), ("EU oil", "oil"), ("bio", "bio"),
                 ("naphtha", "naphtha for industry"), ("el", "AC"), ("gas", "gas")]:
        n.add("Bus", b, carrier=c)
    n.add("Generator", "crude", bus="EU oil primary", carrier="oil primary",
          p_nom=100, marginal_cost=10)
    n.add("Link", "refining", bus0="EU oil primary", bus1="EU oil",
          carrier="oil refining", p_nom=100, efficiency=1.0)
    n.add("Generator", "bio supply", bus="bio", carrier="bio", p_nom=100, marginal_cost=1)
    n.add("Link", "bio to oil", bus0="bio", bus1="EU oil", carrier="electrobiofuels",
          p_nom=100)
    n.add("Link", "naphtha for industry", bus0="EU oil", bus1="naphtha",
          carrier="naphtha for industry", p_nom=100)
    n.add("Load", "naphtha load", bus="naphtha", p_set=10)
    n.add("Link", "oil burner", bus0="EU oil", bus1="el", carrier="oil", p_nom=100)
    n.add("Load", "el load", bus="el", p_set=5)
    n.add("Generator", "gas entry", bus="gas", carrier="gas", p_nom=100, marginal_cost=5)
    n.add("Generator", "biogas", bus="gas", carrier="biogas", p_nom=100, marginal_cost=1)
    n.add("Load", "gas feedstock", bus="gas", carrier="gas feedstock for industry",
          p_set=3)
    return n


def test_markers():
    n = network()
    add_product_carbon_markers(n)
    gc = n.global_constraints
    assert set(gc.carrier_attribute) == {"oil", "gas"}
    assert (gc.type == "product_carbon").all()


def test_fossil_covers_feedstock():
    n = network()
    n.optimize(solver_name="highs")
    # without the rule the cheap bio liquid supplies everything
    assert n.generators_t.p["crude"].sum() == 0
    n = network()
    add_product_carbon_markers(n)
    n.optimize(
        solver_name="highs",
        extra_functionality=lambda n, sns: add_product_carbon_constraints(n, sns),
    )
    # fossil covers the naphtha (2 h × 10 MW), bio covers what is burned
    assert abs(n.generators_t.p["crude"].sum() - 20) < 1e-6
    assert abs(n.generators_t.p["bio supply"].sum() - 10) < 1e-6
    # gas: fossil entries cover the feedstock (2 h × 3 MW)
    assert abs(n.generators_t.p["gas entry"].sum() - 6) < 1e-6
