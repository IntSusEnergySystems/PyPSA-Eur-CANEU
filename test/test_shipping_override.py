# SPDX-License-Identifier: MIT
"""International shipping fuel mix override (scripts/_shipping_override.py)."""

from types import SimpleNamespace

import pandas as pd
import pypsa
import pytest

from scripts._shipping_override import override_shares, shipping_fuel_demand

ANCHORS = {
    "ammonia": {2030: 0.0, 2040: 0.126, 2050: 0.63},
    "gas": {2025: 0.0, 2050: 0.15},
    "methanol": {2025: 0.0, 2050: 0.03},
}


@pytest.mark.parametrize(
    "year, ammonia, gas, methanol, oil",
    [
        (2030, 0.0, 0.03, 0.006, 0.964),
        (2040, 0.126, 0.09, 0.018, 0.766),
        (2045, 0.378, 0.12, 0.024, 0.478),
        (2050, 0.63, 0.15, 0.03, 0.19),
        (2060, 0.63, 0.15, 0.03, 0.19),  # constant after the last anchor
    ],
)
def test_override_shares(year, ammonia, gas, methanol, oil):
    s = override_shares(ANCHORS, year)
    assert s.to_dict() == pytest.approx(
        {"ammonia": ammonia, "gas": gas, "methanol": methanol, "oil": oil}
    )


def test_override_shares_rejects_bad_input():
    with pytest.raises(ValueError, match="unknown fuel"):
        override_shares({"hydrogen": {2050: 0.1}}, 2050)
    with pytest.raises(ValueError, match="sum to <= 1"):
        override_shares({"ammonia": {2050: 0.8}, "gas": {2050: 0.3}}, 2050)


def totals():
    return pd.DataFrame(
        {
            "total domestic navigation": [10.0],
            "total international navigation": [90.0],
            "hydrogen navigation": [3.0],
            "hydrogen international navigation": [2.0],
            "electricity navigation": [6.0],
            "electricity international navigation": [10.0 * 0.9],
        },
        index=["BE"],
    )


def test_shipping_fuel_demand_keeps_totals():
    nodes = pd.Index(["BE0 0", "BE0 1"])
    country = pd.Series("BE", index=nodes)
    domestic = pd.Series([6.0, 4.0], index=nodes)
    international = pd.Series([90.0, 0.0], index=nodes)  # one port
    shares = override_shares(ANCHORS, 2050)
    d = shipping_fuel_demand(domestic, international, country, totals(), shares)
    # international incl. its electricity (9) at the port node only
    intl = 99.0
    assert d.loc["BE0 0", "ammonia"] == pytest.approx(0.63 * intl)
    assert d.loc["BE0 1", ["ammonia", "gas", "methanol"]].sum() == 0
    # domestic hydrogen = 3 - 2, split like domestic navigation
    assert d["hydrogen"].sum() == pytest.approx(1.0)
    assert d.loc["BE0 0", "hydrogen"] == pytest.approx(0.6)
    # all fuels = domestic + international (incl. its electricity)
    assert d.sum().sum() == pytest.approx(10.0 + 99.0)
    assert d["oil"].sum() == pytest.approx(10.0 - 1.0 + 0.19 * intl)


def test_add_shipping_with_override(tmp_path):
    from scripts.prepare_sector_network import add_shipping

    nodes = pd.Index(["BE0 0", "BE0 1"])
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2013-01-01", periods=4, freq="h"))
    n.snapshot_weightings.loc[:, :] = 8760 / 4
    n.add("Bus", nodes, carrier="AC", location=nodes)
    n.add("Bus", nodes + " H2", carrier="H2", location=nodes)
    n.add("Bus", nodes + " NH3", carrier="NH3", location=nodes)
    n.add("Bus", nodes + " gas", carrier="gas", location=nodes)
    n.add("Bus", ["EU oil", "EU methanol", "co2 atmosphere"])
    shipping_demand = pd.Series([90.0, 0.0], index=nodes, name="shipping")
    pop_layout = pd.DataFrame({"ct": "BE", "fraction": [0.6, 0.4]}, index=nodes)
    energy = pd.DataFrame({"total domestic navigation": [6.0, 4.0]}, index=nodes)
    spatial = SimpleNamespace(
        oil=SimpleNamespace(
            shipping=["EU shipping oil"], demand_locations=["EU"], nodes=["EU oil"]
        ),
        methanol=SimpleNamespace(
            shipping=["EU shipping methanol"],
            demand_locations=["EU"],
            nodes=["EU methanol"],
        ),
        ammonia=SimpleNamespace(nodes=nodes + " NH3"),
        gas=SimpleNamespace(df=pd.DataFrame({"nodes": nodes + " gas"}, index=nodes)),
    )
    options = dict(
        shipping_hydrogen_share={2050: 0.0},
        shipping_methanol_share={2050: 0.0},
        shipping_oil_share={2050: 1.0},
        shipping_oil_efficiency=0.4,
        shipping_methanol_efficiency=0.46,
        shipping_hydrogen_liquefaction=False,
        methanol={"regional_methanol_demand": False},
        regional_oil_demand=False,
        ammonia="regional",
    )
    costs = pd.DataFrame(
        {"efficiency": [0.5, None, None, None], "CO2 intensity": [None, 0.27, 0.2, None],
         "carbondioxide-input": [None, None, None, 0.25]},
        index=["fuel cell", "oil", "gas", "methanolisation"],
    )
    fn = tmp_path / "shipping.csv"
    shipping_demand.to_csv(fn)
    add_shipping(
        n, costs, fn, pop_layout, energy, options, spatial, 2050,
        patex_totals=totals(),
        shipping_override={"enable": True, "shares": ANCHORS},
    )
    p = n.get_switchable_as_dense("Load", "p_set")
    twh = p.multiply(n.snapshot_weightings.generators, axis=0).sum() / 1e6
    by_carrier = twh.groupby(n.loads.carrier).sum()
    assert by_carrier["shipping ammonia"] == pytest.approx(0.63 * 99.0)
    assert by_carrier["shipping gas"] == pytest.approx(0.15 * 99.0)
    assert by_carrier["shipping methanol"] == pytest.approx(0.03 * 99.0)
    assert by_carrier["H2 for shipping"] == pytest.approx(1.0)
    assert by_carrier.sum() == pytest.approx(109.0)
    gas_link = n.links.loc["BE0 0 shipping gas"]
    assert gas_link.bus0 == "BE0 0 gas" and gas_link.efficiency2 == pytest.approx(0.2)
    assert n.loads.at["BE0 0 shipping ammonia", "bus"] == "BE0 0 NH3"
