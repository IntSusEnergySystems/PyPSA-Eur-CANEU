# SPDX-License-Identifier: MIT
"""Tests of scripts/_heating_stock.py (heating_stock config section)."""

import pandas as pd
import pypsa
import pytest

from scripts._heating_stock import DECENTRAL, TECHS, heating_stock_by_peak, read_shares


def _network():
    n = pypsa.Network()
    n.set_snapshots(pd.RangeIndex(3))
    nodes = ["AA0", "AA1", "BB0"]
    loads = {}
    for i, node in enumerate(nodes):
        for h in DECENTRAL:
            bus = f"{node} {h} heat"
            n.add("Bus", bus)
            base = 10.0 * (i + 1) * (2 if "rural" in h else 1)
            loads[bus] = [base, 2 * base, base]  # peak = 2 x base
    for bus, p in loads.items():
        n.add("Load", bus, bus=bus, p_set=pd.Series(p, index=n.snapshots))
    cols = pd.MultiIndex.from_product(
        [["urban central"] + DECENTRAL, [t for t in TECHS if t != "coal boiler"]],
        names=["heat name", "technology"],
    )
    existing = pd.DataFrame(1.0, index=pd.Index(nodes), columns=cols)
    return n, existing


def _shares():
    s = pd.DataFrame(0.0, index=["AA", "BB"], columns=TECHS)
    s.loc["AA", ["gas boiler", "coal boiler", "air heat pump", "ground heat pump"]] = [
        0.5, 0.1, 0.2, 0.2]
    s.loc["BB", ["oil boiler", "resistive heater"]] = [0.6, 0.4]
    s["coal boiler efficiency"] = 0.7
    return s


def test_heating_stock_by_peak():
    n, existing = _network()
    out = heating_stock_by_peak(n, existing, _shares(), 1.5, coal_boilers=True)
    # each decentral bus: 1.5 x peak, split by shares
    for node, i in [("AA0", 0), ("AA1", 1), ("BB0", 2)]:
        for h in DECENTRAL:
            peak = 2 * 10.0 * (i + 1) * (2 if "rural" in h else 1)
            assert out.loc[node, h].sum() == pytest.approx(1.5 * peak)
    assert out.loc["AA0", ("residential rural", "coal boiler")] == pytest.approx(
        0.1 * 1.5 * 40)
    # urban decentral heat pumps are air-sourced
    for h in ["residential urban decentral", "services urban decentral"]:
        assert (out.loc[:, (h, "ground heat pump")] == 0).all()
    # AA: ground = 0.2 x all AA capacity <= rural heat pumps (0.4 x rural):
    # all ground heat pumps of AA on its rural buses
    aa = ["AA0", "AA1"]
    ground = sum(out.loc[aa, (h, "ground heat pump")].sum() for h in DECENTRAL)
    total = sum(out.loc[aa, h].sum().sum() for h in DECENTRAL)
    assert ground == pytest.approx(0.2 * total)
    # urban central untouched
    assert (out["urban central"] == 1.0).all().all()


def test_heating_stock_coal_merged_into_oil():
    n, existing = _network()
    out = heating_stock_by_peak(n, existing, _shares(), 1.0, coal_boilers=False)
    assert ("residential rural", "coal boiler") not in out.columns
    assert out.loc["AA0", ("residential rural", "oil boiler")] == pytest.approx(0.1 * 40)


def test_heating_stock_missing_country():
    n, existing = _network()
    with pytest.raises(ValueError, match="BB"):
        heating_stock_by_peak(n, existing, _shares().drop("BB"), 1.0, True)


def test_read_shares(tmp_path):
    fn = tmp_path / "s.csv"
    _shares().to_csv(fn)
    assert read_shares(fn).shape == (2, 8)
    bad = _shares()
    bad.loc["AA", "gas boiler"] = 0.9
    bad.to_csv(fn)
    with pytest.raises(ValueError, match="sum to 1"):
        read_shares(fn)
