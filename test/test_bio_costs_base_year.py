# SPDX-License-Identifier: MIT
"""Biogas costs from the Danish Energy Agency (patex.biogas_costs: dea_v0015) and the
Eurostat base year of the 'unsustainable' bioenergy (patex.bio_phaseout_base_year);
user, 2026-12-09."""

import pandas as pd
import pytest

from scripts.process_cost_data import apply_biogas_costs


def _costs():
    idx = ["biogas", "biogas CC", "biogas upgrading", "biogas manure"]
    return pd.DataFrame(
        {"investment": [1.2e6, 1.2e6, 2.1e5, 0.0], "FOM": [7.8, 7.8, 17.0, 0.0],
         "VOM": [0.0, 0.0, 4.6, 0.0], "lifetime": [20.0, 20.0, 20.0, 25.0],
         "fuel": [78.8, 0.0, 0.0, 25.2]},
        index=idx,
    )


def test_dea_biogas_costs():
    costs = apply_biogas_costs(_costs(), "data/biogas_costs_dea_v0015.csv", "2035")
    # linear between 2030 (1100.97) and 2040 (1063.00) EUR2025/kW -> EUR/MW
    assert costs.at["biogas", "investment"] == pytest.approx((1100.97 + 1063.00) / 2 * 1e3)
    assert costs.at["biogas CC", "investment"] == costs.at["biogas", "investment"]
    assert costs.at["biogas upgrading", "VOM"] == pytest.approx((3.98 + 3.54) / 2)
    assert costs.at["biogas", "fuel"] == 25.2  # manure feedstock, not "JRC and Zappa"
    assert costs.at["biogas CC", "fuel"] == 0.0
    with pytest.raises(ValueError, match="no data around"):
        apply_biogas_costs(_costs(), "data/biogas_costs_dea_v0015.csv", "2060")


def test_eurostat_bio_base_year(tmp_path, monkeypatch):
    import scripts.build_biomass_potentials as bbp

    rows = [("PPRD", s, ct, y, v)
            for s in ("R5110-5150_W6000RI", "R5300")
            for ct, y, v in [("DE", 2019, 100.0), ("DE", 2023, 90.0), ("DE", 2024, 80.0),
                             ("GB", 2019, 50.0), ("NO", 2021, 10.0)]]
    rows.append(("PPRD", "R5300", "GB", 2023, float("nan")))
    pd.DataFrame(rows, columns=["nrg_bal", "siec", "country", "year", "value"]).to_csv(
        tmp_path / "eurostat.csv", index=False
    )
    (tmp_path / "dukes.csv").write_text("# x\nyear,ktoe\n2019,100\n2023,120\n")
    out = bbp.eurostat_bio_production(
        str(tmp_path / "eurostat.csv"), 2023, str(tmp_path / "dukes.csv")
    )
    assert out.at["DE", "R5300"] == 90.0  # the base year, not 2024
    assert out.at["GB", "R5110-5150_W6000RI"] == pytest.approx(60.0)  # 2019 x 1.2
    assert out.at["NO", "R5300"] == 10.0  # latest earlier year, unscaled
    out = bbp.eurostat_bio_production(str(tmp_path / "eurostat.csv"), 2023)
    assert out.at["GB", "R5300"] == 50.0  # no DUKES file: 2019 as it is
