# SPDX-License-Identifier: MIT
"""Fossil supply without import caps (import_limits.uncapped_imports, patex_domestic:
eurostat, domestic_production_discount; user, 2026-12-03)."""

import pandas as pd
import pypsa
import pytest

from scripts.prepare_sector_network import (
    add_outside_production_discount,
    patex_supply_limits,
    production_projection_factors,
)


def _balances():
    rows = []
    for year in (2019, 2023):
        rows += [("PPRD", "G3000", "NL", year, 100.0), ("PPRD", "G3000", "BE", year, 0.0),
                 ("PPRD", "O4000XBIO", "NL", year, 10.0),
                 ("PPRD", "O4000XBIO", "BE", year, 0.0),
                 ("PPRD", "C0000X0350-0370", "NL", year, 0.0),
                 ("PPRD", "C0000X0350-0370", "BE", year, 5.0),
                 ("PPRD", "G3000", "GB", year, 200.0)]
    return pd.DataFrame(rows, columns=["nrg_bal", "siec", "country", "year", "value"])


def _projections(path):
    pd.DataFrame(
        [("EU27", "gas", 2022, 400.0), ("EU27", "gas", 2030, 160.0),
         ("EU27", "gas", 2040, 100.0),
         ("GB", "gas", 2023, 50.0), ("GB", "gas", 2030, 25.0), ("GB", "gas", 2040, 10.0)],
        columns=["country", "fuel", "year", "value"],
    ).to_csv(path, index=False)


def _inputs(tmp_path):
    pd.DataFrame(
        {"gas": [100.0, 50.0], "gas production": [0.0, 20.0], "oil": [300.0, 10.0],
         "oil production": [0.0, 1.0], "coal production": [0.0, 0.0]},
        index=["BE", "NL"],
    ).to_csv(tmp_path / "supply.csv")
    _balances().to_csv(tmp_path / "eurostat.csv", index=False)
    _projections(tmp_path / "proj.csv")


def test_eu27_rows_are_the_default_trajectory(tmp_path):
    _projections(tmp_path / "proj.csv")
    f = production_projection_factors(
        tmp_path / "proj.csv", ["NL", "GB"], {"NL": 2023, "GB": 2023}, 2030,
        default="EU27",
    )
    # NL: EU27 2023 = 400 - 240 / 8 = 370 (linear 2022-2030) -> 160 / 370
    assert f.at["NL", "gas"] == pytest.approx(160.0 / 370.0)
    assert f.at["GB", "gas"] == pytest.approx(0.5)  # own rows win
    # without default: no factor for NL
    f = production_projection_factors(
        tmp_path / "proj.csv", ["NL"], {"NL": 2023}, 2030
    )
    assert f["gas"].isna().all() if "gas" in f else True


def test_patex_domestic_eurostat(tmp_path):
    _inputs(tmp_path)
    out = patex_supply_limits(
        tmp_path / "supply.csv", ["BE", "NL", "GB"], tmp_path / "eurostat.csv", 2023,
        ["GB"], projections_fn=tmp_path / "proj.csv", horizon=2030,
        domestic_source="eurostat",
    )
    dom = out["domestic"]
    # gas per country: Eurostat x EU27 trajectory (not PatEx's 20 TWh for NL)
    assert dom["gas"]["NL"] == pytest.approx(100.0 * 160.0 / 370.0)
    assert dom["gas"]["BE"] == 0.0
    assert dom["gas"]["GB"] == pytest.approx(200.0 * 0.5)  # own projection, unchanged
    # oil and coal: Eurostat over the PatEx region (no projection rows: flat)
    assert dom["oil"]["EU:BE,NL"] == pytest.approx(10.0)
    assert dom["coal"]["EU:BE,NL"] == pytest.approx(5.0)
    # default: PatEx's min(production, Eurostat), summed
    out = patex_supply_limits(
        tmp_path / "supply.csv", ["BE", "NL", "GB"], tmp_path / "eurostat.csv", 2023,
        ["GB"], projections_fn=tmp_path / "proj.csv", horizon=2030,
    )
    assert out["domestic"]["gas"]["EU:BE,NL"] == pytest.approx(20.0)
    with pytest.raises(ValueError, match="unknown"):
        patex_supply_limits(
            tmp_path / "supply.csv", ["BE", "NL"], tmp_path / "eurostat.csv", 2023,
            domestic_source="other",
        )


def test_domestic_fields_come_first():
    """NL field, GB field and BE LNG at the same price: with the discounts the NL
    field produces first, then GB's, then LNG."""
    n = pypsa.Network()
    n.set_snapshots(pd.RangeIndex(2))
    for ct in ["NL", "GB", "BE"]:
        n.add("Bus", f"{ct}0 0 gas", carrier="gas", location=f"{ct}0 0", country=ct)
        n.add("Bus", f"{ct}0 0", carrier="AC", location=f"{ct}0 0", country=ct)
    n.add("Generator", "NL0 0 gas production", bus="NL0 0 gas",
          carrier="gas production", p_nom=60.0, marginal_cost=1.0)
    n.add("Generator", "GB0 0 gas production", bus="GB0 0 gas",
          carrier="gas production", p_nom=30.0, marginal_cost=1.0)
    n.add("Generator", "BE0 0 gas", bus="BE0 0 gas", carrier="gas", p_nom=1e3,
          marginal_cost=1.0)
    for ct in ["NL", "GB"]:
        n.add("Link", f"{ct} -> BE", bus0=f"{ct}0 0 gas", bus1="BE0 0 gas",
              carrier="gas pipeline", p_nom=1e3)
    n.add("Load", "BE gas", bus="BE0 0 gas", p_set=100.0)
    add_outside_production_discount(n, ["GB"], 0.1)
    add_outside_production_discount(n, ["NL", "BE"], 0.2, unlocated=True)
    assert n.generators.at["NL0 0 gas production", "marginal_cost"] == pytest.approx(0.8)
    assert n.generators.at["BE0 0 gas", "marginal_cost"] == 1.0  # not production
    n.optimize(solver_name="highs", include_objective_constant=False)
    p = n.generators_t.p.sum()
    assert p["NL0 0 gas production"] == pytest.approx(120.0)
    assert p["GB0 0 gas production"] == pytest.approx(60.0)
    assert p["BE0 0 gas"] == pytest.approx(20.0)


def test_projection_files_are_concatenated(tmp_path):
    """import_limits.production_projections as a list (oil file next to the gas one)."""
    _projections(tmp_path / "proj.csv")
    pd.DataFrame(
        [("EU27", "oil", 2023, 1.0), ("EU27", "oil", 2030, 0.5),
         ("NL", "oil", 2023, 10.0), ("NL", "oil", 2030, 2.0)],
        columns=["country", "fuel", "year", "value"],
    ).to_csv(tmp_path / "oil.csv", index=False)
    f = production_projection_factors(
        [tmp_path / "proj.csv", tmp_path / "oil.csv"], ["NL", "BE"],
        {"NL": 2023, "BE": 2023}, 2030, default="EU27",
    )
    assert f.at["NL", "oil"] == pytest.approx(0.2)  # own rows
    assert f.at["BE", "oil"] == pytest.approx(0.5)  # pooled EU27 rows
    assert f.at["BE", "gas"] == pytest.approx(160.0 / 370.0)
    # the same (country, fuel, year) in two files is an error
    with pytest.raises(ValueError, match="duplicate"):
        production_projection_factors(
            [tmp_path / "oil.csv", tmp_path / "oil.csv"], ["NL"], {"NL": 2023}, 2030
        )
