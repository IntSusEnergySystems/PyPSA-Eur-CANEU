# SPDX-License-Identifier: MIT
"""Rooftop share of existing solar per country (audit #6,
``renewable_limits.existing_rooftop_share_file``)."""

from pathlib import Path

import pandas as pd
import pypsa
import pytest

from scripts.add_existing_baseyear import rooftop_ratio_per_bus

ROOT = Path(__file__).resolve().parents[1]


def network():
    n = pypsa.Network()
    n.add("Bus", ["BE0 0", "NL0 0", "LU0 0"], country=["BE", "NL", "LU"], carrier="AC")
    n.add("Bus", "BE0 0 low voltage", country="BE", carrier="low voltage")
    return n


def test_default_without_file():
    assert rooftop_ratio_per_bus(network(), 0.5, None) == 0.5


def test_per_country_with_default(tmp_path):
    fn = tmp_path / "share.csv"
    pd.DataFrame({"country": ["BE", "NL"], "rooftop_share": [0.9, 0.6]}).to_csv(fn)
    ratio = rooftop_ratio_per_bus(network(), 0.5, str(fn))
    # AC buses only; LU missing from the file -> default
    assert ratio.to_dict() == {"BE0 0": 0.9, "NL0 0": 0.6, "LU0 0": 0.5}


def test_share_out_of_range(tmp_path):
    fn = tmp_path / "share.csv"
    pd.DataFrame({"country": ["BE"], "rooftop_share": [1.2]}).to_csv(fn)
    with pytest.raises(ValueError):
        rooftop_ratio_per_bus(network(), 0.5, str(fn))


def test_data_file():
    fn = ROOT / "data" / "existing_rooftop_share.csv"
    if not fn.exists():
        pytest.skip("data file not written yet")
    df = pd.read_csv(fn)
    assert df.country.is_unique
    assert df.rooftop_share.between(0, 1).all()
    assert df.source.notna().all()
