# SPDX-License-Identifier: MIT
"""`existing_lifetime`: closure age of existing plants without a reported DateOut."""

import pandas as pd

from scripts.add_existing_baseyear import estimate_date_out


def _plants():
    return pd.DataFrame(
        {
            "Fueltype": ["CCGT", "CCGT", "OCGT", "coal", "oil"],
            "DateIn": [1995.0, 2000.0, 1990.0, 1985.0, 1980.0],
            "DateOut": [float("nan"), 2030.0, float("nan"), float("nan"), float("nan")],
            "Capacity": [400.0, 800.0, 100.0, 500.0, 50.0],
        }
    )


COSTS = pd.Series({"CCGT": 25.0, "OCGT": 25.0, "coal": 40.0})


def test_upstream_rule_without_overrides():
    out = estimate_date_out(_plants(), COSTS)
    # cost lifetime where DateOut is missing, 30 years without a cost entry
    assert out.tolist() == [2020.0, 2030.0, 2015.0, 2025.0, 2010.0]


def test_overrides_replace_cost_lifetime_only_where_dateout_missing():
    out = estimate_date_out(_plants(), COSTS, {"CCGT": 37.0, "OCGT": 37.0})
    # reported DateOut kept; coal and oil unchanged
    assert out.tolist() == [2032.0, 2030.0, 2027.0, 2025.0, 2010.0]


def test_default_config_is_off_with_observed_gas_age():
    import yaml

    with open("config/config.default.yaml") as f:
        cfg = yaml.safe_load(f)["existing_lifetime"]
    assert cfg["enable"] is False
    assert cfg["lifetime"] == {"CCGT": 37.0, "OCGT": 37.0}
