# SPDX-License-Identifier: MIT
"""Cross-border capacity per border (scripts/_interconnection_limits.py, T30)."""

from pathlib import Path

import pandas as pd
import pypsa
import pytest

from scripts._interconnection_limits import (
    add_interconnection_constraints,
    apply_interconnection_limits,
    factor_at,
    project_increase,
)

ROOT = Path(__file__).resolve().parents[1]
CFG = {"direction": "max", "factor": {2030: 1.0, 2040: 1.5}, "project_statuses": [2, 3, 4],
       "in_grid_until": 2025}


def projects():
    rows = [
        # id, c0, c1, 0to1, 1to0, year, status, already in PyPSA-Eur
        (1, "BE", "NL", 1000, 600, 2028, 4, False),   # counted from 2030
        (2, "BE", "NL", 500, 500, 2036, 2, False),    # counted from 2040
        (3, "NL", "BE", 700, 700, 2029, 3, True),     # already a PyPSA-Eur line
        (4, "BE", "NL", 900, 900, 2024, 4, False),    # already in the OSM grid
        (5, "BE", "NL", 2000, 2000, 2035, 1, False),  # under consideration
        (6, "BE", "BE", 800, 800, 2028, 4, False),    # inside one country
    ]
    df = pd.DataFrame(rows, columns=["project_id", "country0", "country1", "mw_0to1",
                                     "mw_1to0", "commissioning_year", "status_id",
                                     "in_pypsa_eur_tyndp2020"])
    df["internal"] = False
    # an internal line TYNDP books on the BE-NL border (as SuedLink on DE-NL)
    df.loc[len(df)] = [7, "BE", "NL", 3000, 3000, 2028, 3, False, True]
    return df


def test_project_increase_by_horizon():
    assert project_increase(projects(), 2030, CFG).to_dict() == {"BE-NL": 1000}
    assert project_increase(projects(), 2040, CFG).to_dict() == {"BE-NL": 1500}
    assert factor_at(CFG["factor"], 2050) == 1.5
    with pytest.raises(ValueError):
        factor_at(CFG["factor"], 2025)


def network(existing_ac=1000.0):
    """BE exports cheap power to NL over an AC line (s_max_pu 0.7) and a DC candidate."""
    n = pypsa.Network()
    n.set_snapshots(pd.date_range("2030-01-01", periods=2, freq="h"))
    for b, ct in (("BE0 0", "BE"), ("NL0 0", "NL")):
        n.add("Bus", b, country=ct, carrier="AC")
    n.add("Generator", "cheap", bus="BE0 0", p_nom=1e5, marginal_cost=1.0)
    n.add("Generator", "dear", bus="NL0 0", p_nom=1e5, marginal_cost=1e3)
    n.add("Load", "load", bus="NL0 0", p_set=2e4)
    n.add("Line", "ac", bus0="BE0 0", bus1="NL0 0", x=0.1, r=0.01, s_nom=existing_ac,
          s_nom_min=existing_ac, s_nom_extendable=True, s_nom_max=1e5, s_max_pu=0.7,
          capital_cost=1.0)
    n.add("Link", "dc", bus0="BE0 0", bus1="NL0 0", carrier="DC", p_nom=0,
          p_nom_extendable=True, p_nom_max=1e5, p_min_pu=-1, capital_cost=1.0)
    return n


def test_reversed_dc_copy_counted_once():
    """transmission_efficiency splits a DC link into a forward and a "-reversed" link
    of the same capacity: the border's capacity is the forward one."""
    from scripts._interconnection_limits import base_capacity

    n = network(existing_ac=0.0)
    n.links["reversed"] = False
    n.add("Link", "nemo", bus0="BE0 0", bus1="NL0 0", carrier="DC", p_nom=1000.0)
    n.add("Link", "nemo-reversed", bus0="NL0 0", bus1="BE0 0", carrier="DC",
          p_nom=1000.0)
    n.links.loc["nemo-reversed", "reversed"] = True  # other links: NaN, read as False
    assert base_capacity(n)["BE-NL"] == pytest.approx(1000.0)


def solve(n):
    n.optimize(solver_name="highs", include_objective_constant=False,
               extra_functionality=lambda n, sns: add_interconnection_constraints(n))
    return n.lines.s_nom_opt["ac"] * 0.7 + n.links.p_nom_opt["dc"]


@pytest.mark.parametrize(
    "horizon, usable",
    [
        (2030, 700 + 1000),            # grid (1000 MW x 0.7) + project 1
        (2040, 1.5 * (700 + 1500)),    # 1.5 x (grid + projects 1 and 2)
    ],
)
def test_usable_capacity_capped(horizon, usable):
    n = network()
    table = apply_interconnection_limits(n, horizon, CFG, projects())
    assert table.loc["BE-NL", "base"] == pytest.approx(700)
    assert solve(n) == pytest.approx(usable)


def test_northern_ireland_on_the_irish_side():
    """GB buses AC-connected to IE (Northern Ireland) count as IE: Moyle is the GB-IE
    border, the North-South AC line is internal."""
    from scripts._interconnection_limits import base_capacity, border_country

    n = pypsa.Network()
    for b, ct in (("GB00", "GB"), ("GBNI", "GB"), ("IE00", "IE"), ("FR00", "FR")):
        n.add("Bus", b, country=ct, carrier="AC")
    n.add("Line", "north-south", bus0="GBNI", bus1="IE00", x=0.1, s_nom=1000,
          s_max_pu=0.7)
    n.add("Line", "ifa", bus0="GB00", bus1="FR00", x=0.1, s_nom=1000, s_max_pu=0.7)
    n.add("Link", "moyle", bus0="GBNI", bus1="GB00", carrier="DC", p_nom=500)
    n.add("Link", "ewic", bus0="GB00", bus1="IE00", carrier="DC", p_nom=500)
    assert border_country(n).to_dict() == {
        "GB00": "GB", "GBNI": "IE", "IE00": "IE", "FR00": "FR"}
    assert base_capacity(n).to_dict() == pytest.approx({"FR-GB": 700.0, "GB-IE": 1000.0})


def test_in_service_link_restored():
    from scripts._interconnection_limits import restore_in_service_links

    n = network(existing_ac=0.0)
    n.add("Link", "greenlink", bus0="BE0 0", bus1="NL0 0", carrier="DC", p_nom=0.0)
    n.add("Link", "greenlink-reversed", bus0="NL0 0", bus1="BE0 0", carrier="DC",
          p_nom=0.0)
    restore_in_service_links(n, {"greenlink": 500.0, "missing": 100.0})
    assert n.links.loc[["greenlink", "greenlink-reversed"], "p_nom"].tolist() == [500, 500]


def test_project_files_in_the_repository():
    p = pd.read_csv(ROOT / "data" / "interconnection_projects_tyndp2024.csv")
    assert p["source"].notna().all() and p["in_pypsa_eur_tyndp2020"].any()
    # internal reinforcements flagged, Northern Ireland on the Irish side
    internal = p[p["internal"]]
    assert {132, 235, 1034, 1219, 1229} <= set(internal["project_id"])
    assert (p.loc[p["zone0"].eq("UKNI") | p["zone1"].eq("UKNI"), ["country0", "country1"]]
            .isin(["IE", "GB"]).all().all())
    assert not p["zone0"].isin(["OBZ", "BolEnergy"]).any()
    assert not p["zone1"].isin(["OBZ", "BolEnergy"]).any()
    t = pd.read_csv(ROOT / "data" / "interconnection_ntc_2030.csv")
    assert (t["country0"] < t["country1"]).all()


def needs():
    """ENTSO-E needs over the 2030 grid: BE-NL 400 MW in 2040, 800 MW in 2050."""
    return pd.DataFrame({"country0": ["BE", "BE"], "country1": ["NL", "NL"],
                         "year": [2040, 2050], "need_mw": [400.0, 800.0]})


def test_needs_linear_from_the_base_year():
    from scripts._interconnection_limits import needs_at

    assert needs_at(needs(), 2035, 2030)["BE-NL"] == pytest.approx(200)
    assert needs_at(needs(), 2045, 2030)["BE-NL"] == pytest.approx(600)
    assert needs_at(needs(), 2060, 2030)["BE-NL"] == pytest.approx(800)


NEEDS_CFG = {**CFG, "factor": {2030: 1.0}, "needs_base_year": 2030,
             "border_multiplier": 2.5, "budget_multiplier": 1.5}


@pytest.mark.parametrize(
    "horizon, cap",
    [
        (2030, 700 + 1000),                     # planned grid (factor 1.0)
        (2040, max(700 + 1500, 1700 + 2.5 * 400)),  # 2030 cap + 2.5 x need
        (2050, 1700 + 2.5 * 800),
    ],
)
def test_needs_rule_border_cap(horizon, cap):
    n = network()
    table = apply_interconnection_limits(n, horizon, NEEDS_CFG, projects(), needs=needs())
    assert table.loc["BE-NL", "cap"] == pytest.approx(cap)


def test_needs_rule_keeps_planned_projects():
    """With a small need the planned grid (project 2, 2036) stays buildable."""
    small = needs().assign(need_mw=[10.0, 10.0])
    table = apply_interconnection_limits(network(), 2040, NEEDS_CFG, projects(),
                                         needs=small)
    assert table.loc["BE-NL", "cap"] == pytest.approx(700 + 1500)


def test_needs_rule_budget_binds():
    """One border: the budget (2030 cap + 1.5 x need) is below the border cap
    (2030 cap + 2.5 x need), so the solve stops at the budget."""
    n = network()
    apply_interconnection_limits(n, 2040, NEEDS_CFG, projects(), needs=needs())
    budget = n.global_constraints.loc["interconnection budget", "constant"]
    assert budget == pytest.approx(1700 + 1.5 * 400)
    assert solve(n) == pytest.approx(budget)


def test_border_without_need_takes_the_mean():
    n = network()
    n.add("Bus", "DE0 0", country="DE", carrier="AC")
    n.add("Line", "be-de", bus0="BE0 0", bus1="DE0 0", x=0.1, s_nom=1000,
          s_max_pu=0.7, s_nom_extendable=True, s_nom_min=1000)
    table = apply_interconnection_limits(n, 2040, NEEDS_CFG, projects(), needs=needs())
    assert table.loc["BE-DE", "cap"] == pytest.approx(700 + 2.5 * 400)
    assert table.loc["BE-DE", "need"] == 0


def test_needs_parsed_from_the_map_tooltips():
    from scripts.update_interconnection_needs import needs as parse

    tip = "Link: {}<br>Range: {}\n"
    text = "".join(tip.format(l, r) for l, r in [
        ("FR-GB", ">5000 MW"), ("GB-FR", "1001-2000 MW"),   # larger direction kept
        ("BE-NLNO", "501-1000 MW"),                          # offshore node -> NL
        ("DKE-DKW", "1-500 MW"),                             # inside DK: dropped
        ("NI-IE", "1-500 MW"),                               # Northern Ireland -> IE
        ("LVBO", "Offshore node")])
    t = parse(text, total=10000).set_index(["country0", "country1"])["need_mw"]
    assert t.to_dict() == {("FR", "GB"): 10000 - 750 - 250 - 250, ("BE", "NL"): 750}


def test_needs_file_in_the_repository():
    t = pd.read_csv(ROOT / "data" / "interconnection_needs_tyndp2024.csv")
    assert set(t["year"]) == {2030, 2040, 2050}
    assert (t["country0"] < t["country1"]).all() and (t["need_mw"] > 0).all()
