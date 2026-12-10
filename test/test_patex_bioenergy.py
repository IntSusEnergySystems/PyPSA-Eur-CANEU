# SPDX-License-Identifier: MIT
"""Bioenergy self-sufficiency (patex.bioenergy: self_sufficient, audit #7) and
patex.unsustainable_bio_use."""

import pandas as pd
import pypsa

from scripts.prepare_sector_network import patex_bio_limits, relax_unsustainable_biomass


def network():
    n = pypsa.Network()
    n.add("Bus", ["BE0 0", "NL0 0", "GB0 0"], country=["BE", "NL", "GB"], carrier="AC")
    return n


def files(tmp_path):
    pot = pd.DataFrame(  # MWh/a per node
        {"solid biomass": [10e6, 20e6, 5e6], "unsustainable solid biomass": [5e6, 0, 0],
         "biogas": [2e6, 3e6, 1e6], "unsustainable biogas": [0, 0, 0],
         "unsustainable bioliquids": [1e6, 1e6, 0]},
        index=["BE0 0", "NL0 0", "GB0 0"],
    )
    supply = pd.DataFrame(  # TWh/a per PatEx country: domestic production + imports
        {"solid biomass production": [10.0, 5.0], "solid biomass": [5.0, 5.0],
         "biogas production": [10.0, 10.0], "biogas": [0.0, 0.0],
         "bioliquids production": [0.5, 0.5], "bioliquids": [0.0, 0.5]},
        index=["BE", "NL"],
    )
    pot.to_csv(tmp_path / "pot.csv")
    supply.to_csv(tmp_path / "supply.csv")
    return str(tmp_path / "pot.csv"), str(tmp_path / "supply.csv")


def test_min_over_region(tmp_path):
    pot, supply = files(tmp_path)
    caps = patex_bio_limits(network(), pot, supply, ["GB"])
    # solid: PyPSA 40; PatEx BE+NL 25 + GB's PyPSA 5 = 30 -> capped
    assert caps["solid biomass"] == 30.0
    # biogas: PyPSA 6; PatEx 20 + 1 -> PyPSA's potential kept
    assert caps["biogas"] is None
    # bioliquids: PyPSA 2; PatEx 1.5 + 0 -> capped
    assert caps["bioliquids"] == 1.5


def test_relax_unsustainable(tmp_path):
    n = network()
    n.add("Generator", "BE0 0 unsustainable biogas", bus="BE0 0",
          carrier="unsustainable biogas", e_sum_min=5.0, e_sum_max=5.0)
    n.add("Generator", "BE0 0 biogas", bus="BE0 0", carrier="biogas", e_sum_max=5.0)
    n.add("GlobalConstraint", "unsustainable biomass limit", sense="==", constant=1.0,
          type="operational_limit", carrier_attribute="unsustainable solid biomass")
    relax_unsustainable_biomass(n)
    assert n.generators.at["BE0 0 unsustainable biogas", "e_sum_min"] == 0.0
    assert n.generators.at["BE0 0 unsustainable biogas", "e_sum_max"] == 5.0
    assert n.global_constraints.at["unsustainable biomass limit", "sense"] == "<="


def test_fixed_unsustainable_fits_under_cap(tmp_path):
    # patex.unsustainable_bio_use: fixed; solid: forced 5 <= cap 30, bioliquids: 2 > 1.5
    pot, supply = files(tmp_path)
    import pytest

    with pytest.raises(ValueError, match="bioliquids"):
        patex_bio_limits(network(), pot, supply, ["GB"], fixed_unsustainable=True)
    caps = patex_bio_limits(network(), pot, supply, ["GB"], fixed_unsustainable=False)
    assert caps["bioliquids"] == 1.5
