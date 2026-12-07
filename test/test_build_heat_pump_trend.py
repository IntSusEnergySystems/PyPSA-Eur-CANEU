# SPDX-License-Identifier: MIT
"""Tests of scripts/build_heat_pump_trend.py (patex.heat_pump_cap_source: trend)."""

import numpy as np
import pandas as pd
import pytest

from scripts.build_heat_pump_trend import (
    decentral_useful_heat,
    eurostat_ambient_heat,
    logistic_rate,
    logistic_shares,
)


def test_ambient_heat_other_sectors_without_agriculture(tmp_path):
    f = tmp_path / "ra600.tsv"
    f.write_text(
        "freq,nrg_bal,siec,unit,geo\\TIME_PERIOD\t2023 \t2024 \n"
        "A,FC_OTH_E,RA600,GWH,EL\t1.0 \t3000.0 \n"
        "A,FC_OTH_AF_E,RA600,GWH,EL\t1.0 \t500.0 \n"
        "A,FC_OTH_FISH_E,RA600,GWH,EL\t: \t: \n"
        "A,FC_OTH_E,RA600,GWH,SE\t1.0 \t1000.0 e\n"
        "A,GAE,RA600,GWH,SE\t1.0 \t9999.0 \n"
    )
    a = eurostat_ambient_heat(str(f), 2024)
    assert a["GR"] == pytest.approx(2.5)  # EL -> GR, TWh, agriculture out
    assert a["SE"] == pytest.approx(1.0)  # flag 'e' dropped; GAE not used


def test_decentral_useful_heat():
    et = pd.DataFrame(
        {f"total {s} {u}": [10.0] for s in ("residential", "services")
         for u in ("space", "water")}, index=["AA"])
    eff = pd.DataFrame(
        {f"total {s} {u} efficiency": [0.5] for s in ("residential", "services")
         for u in ("space", "water")}, index=["AA"])
    d = decentral_useful_heat(et, eff, pd.Series({"AA": 0.25}))
    assert d["AA"] == pytest.approx(40 * 0.5 * 0.75)


def test_logistic_rate_recovers_slope():
    years = np.arange(2012, 2025)
    r, s_last = 0.12, 0.2
    logit = np.log(s_last / (1 - s_last)) + r * (years - 2024)
    share = 1 / (1 + np.exp(-logit))
    # stock ∝ share
    stock = pd.Series(share * 1e6, index=years)
    assert logistic_rate(stock, s_last) == pytest.approx(r)


def test_logistic_shares_bounded_and_monotone():
    s = logistic_shares(pd.Series({"AA": 0.1, "BB": 0.9}), 0.15, 2024, [2024, 2040, 2100])
    assert s.loc["AA", 2024] == pytest.approx(0.1)
    assert (s.diff(axis=1).iloc[:, 1:] > 0).all().all()
    assert (s < 1).all().all()
    # BB already near the ceiling grows less than AA
    assert s.loc["BB", 2040] - 0.9 < s.loc["AA", 2040] - 0.1


def test_resistive_electricity_minus_heat_pumps():
    from scripts.build_heat_pump_trend import resistive_electricity

    et = pd.DataFrame(
        {f"electricity {s} {u}": [10.0, 1.0] for s in ("residential", "services")
         for u in ("space", "water")}, index=["AA", "BB"])
    # ambient 30 TWh at SPF 3 -> 15 TWh of heat-pump electricity
    r = resistive_electricity(et, pd.Series({"AA": 30.0, "BB": 30.0}), 3.0)
    assert r["AA"] == pytest.approx(40.0 - 15.0)
    assert r["BB"] == 0.0  # floored
