# SPDX-License-Identifier: MIT
"""Data-centre electricity as its own flat load (patex.data_centers)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pypsa
import pytest

from scripts._patex_data_centres import (
    add_data_centre_load,
    data_centre_demand,
    eu_total,
    eu_trend,
    flat_load,
    node_split,
    split_with_floor,
)

DATA = Path(__file__).parent.parent / "data"
ANCHORS = {2024: 68.0, 2030: 114.0}


def test_split_with_floor():
    share = pd.Series({"A": 0.5, "B": 0.3, "C": 0.2})
    floor = pd.Series({"A": 1.0, "B": 1.0, "C": 0.0})
    # no floor binding: proportional
    np.testing.assert_allclose(split_with_floor(10, share, floor), [5, 3, 2])
    # B's part (1.5) below its floor 4: B = 4, the rest (1) split 5:2 over A and C
    floor = pd.Series({"A": 0.0, "B": 4.0, "C": 0.0})
    out = split_with_floor(5, share, floor)
    np.testing.assert_allclose(out, [5 / 7, 4, 2 / 7])
    assert out.sum() == pytest.approx(5)
    # floors above the total: the floors
    np.testing.assert_allclose(split_with_floor(1, share, floor), [0, 4, 0])
    # country without share (CY in TYNDP): its floor
    share = pd.Series({"A": 1.0, "B": 0.0})
    out = split_with_floor(3, share, pd.Series({"A": 1.0, "B": 0.5}))
    np.testing.assert_allclose(out, [2.5, 0.5])


def test_eu_total_anchors_then_trend():
    trend = pd.Series({2030: 200.0, 2040: 300.0, 2050: 400.0})
    assert eu_total(ANCHORS, trend, 2020) == pytest.approx(68)
    assert eu_total(ANCHORS, trend, 2027) == pytest.approx(91)
    assert eu_total(ANCHORS, trend, 2030) == pytest.approx(114)
    assert eu_total(ANCHORS, trend, 2035) == pytest.approx(114 * 250 / 200)
    assert eu_total(ANCHORS, trend, 2060) == pytest.approx(114 * 2)


def test_eu_trend_variant_years_from_nt():
    tyndp = pd.DataFrame(
        {
            "country": ["A", "A", "A", "B", "B", "CH"],
            "scenario": ["NT", "NT", "LEV", "NT", "NT", "NT"],
            "year": [2030, 2035, 2035, 2030, 2035, 2030],
            "twh": [1.0, 2.0, 1.5, 3.0, 4.0, 9.0],
        }
    )
    trend = eu_trend(tyndp, "LEV", pd.Index(["A", "B"]))
    assert trend.to_dict() == {2030: 4.0, 2035: 1.5}  # LEV 2035 has only A here
    assert eu_trend(tyndp, "NT", pd.Index(["A", "B"])).to_dict() == {2030: 4.0, 2035: 6.0}


@pytest.fixture(scope="module")
def tables():
    tyndp = pd.read_csv(DATA / "data_centres_tyndp2026.csv")
    today = pd.read_csv(DATA / "data_centres_today.csv", index_col=0)["twh"]
    return tyndp, today


def test_tables(tables):
    tyndp, today = tables
    assert len(today) == 27 and "CH" not in today.index  # EU27
    assert 45 <= today.sum() <= 65  # JRC range 2022
    assert today["IE"] == pytest.approx(5.27)  # CSO metered 2022
    assert set(tyndp.scenario) == {"NT", "HEV", "LEV"}
    assert not tyndp.duplicated(["country", "scenario", "year"]).any()


@pytest.mark.parametrize("horizon,total", [(2030, 114.0), (2040, 190.0)])
def test_demand_eu_total_and_floor(tables, horizon, total):
    tyndp, today = tables
    out = data_centre_demand(tyndp, today, ANCHORS, horizon)
    assert out["horizon"].sum() == pytest.approx(total, rel=1e-3)
    assert (out["horizon"] >= out["today"] - 1e-9).all()
    assert out["today"].equals(today)


def test_demand_ireland_held_at_today_in_2030(tables):
    # TYNDP 2040 share of IE (4.3 %) × 114 TWh < today's 5.27 TWh: floor
    tyndp, today = tables
    out = data_centre_demand(tyndp, today, ANCHORS, 2030)
    assert out.at["IE", "horizon"] == pytest.approx(today["IE"])


def test_flat_load_energy_and_split():
    snapshots = pd.date_range("2023-01-01", periods=4, freq="3h")
    weights = pd.Series(3.0, index=snapshots)
    measured = pd.DataFrame({"BE0 0": [1.0, 3.0, 1.0, 3.0], "BE0 1": [1.0, 1.0, 1.0, 1.0]},
                            index=snapshots)
    split = node_split(measured, weights)
    np.testing.assert_allclose(split, [2 / 3, 1 / 3])
    p = flat_load(1200.0, split, weights)
    assert p.multiply(weights, axis=0).sum().sum() == pytest.approx(1200)
    assert (p.nunique() == 1).all()  # flat
    np.testing.assert_allclose(p.iloc[0], [1200 / 12 * 2 / 3, 1200 / 12 / 3])


@pytest.mark.parametrize("in_patex", [False, True])
def test_base_load_plus_data_centres_sum(in_patex):
    """Measured − today (shape), rescaled to PatEx (− today if in_patex), + horizon."""
    snapshots = pd.date_range("2023-01-01", periods=4, freq="h")
    weights = pd.Series(1.0, index=snapshots)
    n = pypsa.Network()
    n.set_snapshots(snapshots)
    n.add("Bus", ["BE0 0", "BE0 1"])
    measured = pd.DataFrame({"BE0 0": [10.0, 20, 10, 20], "BE0 1": [5.0, 5, 5, 5]},
                            index=snapshots)
    n.add("Load", measured.columns, bus=measured.columns, carrier="electricity",
          p_set=measured)
    loads_i = n.loads.index
    patex, today, horizon = 200.0, 20.0, 50.0  # MWh over the period
    split = node_split(n.loads_t.p_set[loads_i], weights)
    n.loads_t.p_set[loads_i] -= flat_load(today, split, weights)
    # the flat block is out of the shape: peak / off-peak ratio of BE0 0 grows
    shape = n.loads_t.p_set["BE0 0"]
    assert shape.max() / shape.min() > 20 / 10
    target = patex - today if in_patex else patex
    current = n.loads_t.p_set[loads_i].multiply(weights, axis=0).sum().sum()
    n.loads_t.p_set[loads_i] *= target / current
    add_data_centre_load(n, loads_i, flat_load(horizon, split, weights))
    energy = n.loads_t.p_set.multiply(weights, axis=0).sum()
    assert energy.sum() == pytest.approx(target + horizon)
    dc = n.loads.index[n.loads.carrier == "data centres"]
    assert list(dc) == ["BE0 0 data centres", "BE0 1 data centres"]
    assert energy[dc].sum() == pytest.approx(horizon)
    assert (n.loads.loc[dc, "bus"].values == ["BE0 0", "BE0 1"]).all()
