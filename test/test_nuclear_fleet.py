# SPDX-License-Identifier: MIT
"""Nuclear fleet rules (scripts/_nuclear_fleet.py, T34)."""

import pandas as pd
import pypsa
import pytest

from scripts._nuclear_fleet import apply_nuclear_fleet, fleet_at_horizon


def fleet():
    return pd.DataFrame(
        {
            "country": ["BE", "BE", "BE", "BE", "BE"],
            "reactor": ["old", "official", "extended", "new", "late"],
            "lat": 50.8,
            "lon": 4.4,
            "net_mw": [1000.0, 1000.0, 1000.0, 1000.0, 1000.0],
            "commissioning_year": [1985, 1980, 1980, 2000, 2032],
            "retirement_year": [None, 2040, 2035, None, None],
            "end_date_includes_extension": [False, False, True, False, False],
            "lifetime": [None, None, None, None, None],
        }
    ).set_index("reactor")


@pytest.mark.parametrize(
    "horizon, usable, extension",
    [
        # old: 1985 + 50 = 2035, extended 2045; official 2040 → 2050;
        # extended: 2035 final; new: 2050 → 2060; late: from 2032.
        # Used if the end after extension is more than 4 years after the horizon.
        (2030, ["old", "official", "extended", "new"], []),
        (2040, ["old", "official", "new", "late"], ["old", "official"]),
        (2050, ["new", "late"], ["new"]),
    ],
)
def test_fleet_at_horizon(horizon, usable, extension):
    out = fleet_at_horizon(fleet(), horizon, 50, 10, 4)
    assert sorted(out.index) == sorted(usable)
    assert sorted(out.index[out.extension]) == sorted(extension)


@pytest.mark.parametrize(
    "horizon, usable, extension",
    [
        # min_remaining_years 0 (config.patex.yaml, 2026-11-23): every reactor that
        # still runs after the horizon year. extended ends 2035: in at 2032 and 2034
        # (left out with 4 years); old ends 2045 after extension: in at 2042 and 2044.
        (2032, ["old", "official", "extended", "new", "late"], []),
        (2035, ["old", "official", "new", "late"], ["old"]),
        (2044, ["old", "official", "new", "late"], ["old", "official"]),
        (2045, ["official", "new", "late"], ["official"]),
    ],
)
def test_fleet_at_horizon_without_minimum_remaining(horizon, usable, extension):
    out = fleet_at_horizon(fleet(), horizon, 50, 10, 0)
    assert sorted(out.index) == sorted(usable)
    assert sorted(out.index[out.extension]) == sorted(extension)
    with_rule = fleet_at_horizon(fleet(), horizon, 50, 10, 4)
    assert set(with_rule.index) <= set(out.index)


def network():
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2013-01-01", periods=2, freq="h"))
    n.add("Bus", "BE0 0", carrier="AC", country="BE", x=4.4, y=50.8)
    n.add("Bus", "co2 atmosphere", carrier="co2")
    n.add("Generator", "BE0 0 nuclear", bus="BE0 0", carrier="nuclear", p_nom=5000)
    return n


def costs():
    return pd.DataFrame(
        {
            "efficiency": [0.33, None],
            "VOM": [4.0, None],
            "FOM": [1.0, None],
            "investment": [1e7, None],
            "lifetime": [40.0, None],
            "fuel": [None, 7.5],
            "CO2 intensity": [None, 0.0],
        },
        index=["nuclear", "uranium"],
    )


def test_apply_replaces_generators_and_drops_declined_extension(tmp_path):
    fn = tmp_path / "fleet.csv"
    fleet().reset_index().assign(country="BE").to_csv(fn, index=False)
    options = dict(
        fleet_file=fn,
        default_lifetime=50,
        extension_years=10,
        min_remaining_years=4,
        optional_extension=True,
        must_run_margin=0.1,
    )
    n = network()
    apply_nuclear_fleet(n, None, costs(), 2030, options, None)
    assert not (n.generators.carrier == "nuclear").any()
    links = n.links[n.links.carrier == "nuclear"]
    assert sorted(links.index) == [
        "BE0 0 nuclear extended", "BE0 0 nuclear new", "BE0 0 nuclear official", "BE0 0 nuclear old"
    ]
    assert not links.p_nom_extendable.any()  # nobody in its extension in 2030
    assert links.at["BE0 0 nuclear new", "p_nom"] == pytest.approx(1000 / 0.33)
    assert links.p_min_pu.eq(0.9).all()

    # 2040: "official" is in its extension; if it was declined before (as an
    # extendable link kept at 0), it cannot come back
    n.links.loc["BE0 0 nuclear official", ["p_nom_extendable", "p_nom_opt"]] = [True, 0.0]
    n_next = network()
    apply_nuclear_fleet(n_next, n, costs(), 2040, options, None)
    assert n_next.links.at["BE0 0 nuclear official", "p_nom_max"] == 0.0
    assert n_next.links.at["BE0 0 nuclear late", "p_nom"] > 0


def test_apply_without_usable_reactor(tmp_path):
    """A horizon after every end date: PyPSA-Eur's nuclear removed, nothing added."""
    fn = tmp_path / "fleet.csv"
    fleet().reset_index().to_csv(fn, index=False)
    options = dict(
        fleet_file=fn,
        default_lifetime=50,
        extension_years=10,
        min_remaining_years=4,
        optional_extension=True,
        must_run_margin=0.1,
    )
    n = network()
    apply_nuclear_fleet(n, None, costs(), 2100, options, None)
    assert not (n.generators.carrier == "nuclear").any()
    assert not (n.links.carrier == "nuclear").any()


def test_reactor_goes_to_the_zone_whose_region_contains_it(tmp_path):
    """A coastal site nearer to an island zone's bus point than to the mainland's
    (Tarragona vs Mallorca) belongs to the mainland zone that contains it; a site
    outside every region keeps the nearest bus of its country."""
    import geopandas as gpd
    from shapely.geometry import box

    from scripts._nuclear_fleet import nearest_bus

    buses = pd.DataFrame(
        {"x": [-3.7, 2.9], "y": [40.4, 39.6], "country": ["ES", "ES"]},
        index=["ES00AC", "ESMAAC"],
    )
    regions = gpd.GeoDataFrame(
        {"name": ["ES00AC", "ESMAAC"]},
        geometry=[box(-9.0, 36.0, 3.3, 43.8), box(1.2, 38.6, 4.4, 40.1)],
        crs=4326,
    )
    path = tmp_path / "regions.geojson"
    regions.to_file(path)
    fleet = pd.DataFrame(
        {"country": ["ES", "ES"], "lat": [41.2, 37.0], "lon": [0.57, 5.0]},
        index=["ES ASCO-1", "ES OFFSHORE-TEST"],
    )
    assert nearest_bus(fleet, buses).loc["ES ASCO-1"] == "ESMAAC"  # the old rule
    bus = nearest_bus(fleet, buses, str(path))
    assert bus.loc["ES ASCO-1"] == "ES00AC"
    assert bus.loc["ES OFFSHORE-TEST"] == "ESMAAC"  # outside: nearest bus


def test_kept_extension_pays_the_annualised_extension_investment(tmp_path):
    """optional_extension: false keeps reactors in their extension at full capacity
    (fixed); they pay the fixed O&M plus the extension investment annualised over
    extension_years, the others the fixed O&M only."""
    from scripts.add_electricity import calculate_annuity

    fn = tmp_path / "fleet.csv"
    fleet().reset_index().to_csv(fn, index=False)
    options = dict(
        fleet_file=fn,
        default_lifetime=50,
        extension_years=10,
        min_remaining_years=4,
        optional_extension=False,
        extension_investment=1000.0,  # EUR/kW_e
        must_run_margin=None,
    )
    c = costs().assign(**{"discount rate": [0.07, 0.07]})
    n = network()
    apply_nuclear_fleet(n, None, c, 2040, options, None)
    links = n.links[n.links.carrier == "nuclear"]
    assert not links.p_nom_extendable.any()
    assert links.at["BE0 0 nuclear old", "p_nom"] == pytest.approx(1000 / 0.33)
    fom = 0.33 * 1.0 / 100 * 1e7
    lto = 0.33 * 1e6 * calculate_annuity(10, 0.07)
    assert links.at["BE0 0 nuclear new", "capital_cost"] == pytest.approx(fom)
    assert links.at["BE0 0 nuclear old", "capital_cost"] == pytest.approx(fom + lto)
    assert links.at["BE0 0 nuclear official", "capital_cost"] == pytest.approx(fom + lto)
