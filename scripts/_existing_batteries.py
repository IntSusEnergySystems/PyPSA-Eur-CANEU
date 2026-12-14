# SPDX-License-Identifier: MIT
"""
PyPSA-Eur-CANEU `existing_batteries`: the stationary battery fleet of end 2025 as a
fixed vintage in the first horizon (`add_existing_baseyear`).

Upstream adds no existing battery (powerplantmatching's ``Battery`` rows are dropped).
The fleet per country and segment comes from
``data/existing_batteries/existing_batteries_2025.csv`` (built by
``scripts/build_existing_batteries.py``; sources in its README and in
``docs/energy.md``, "Existing batteries"). Columns: ``country``, ``carrier``
(``battery`` = utility-scale on the AC bus, ``home battery`` = residential and
commercial on the low-voltage bus), ``e_nom_mwh`` (energy), ``p_nom_mw`` (power on
the AC side).

Each country's fleet is split over its nodes by population (``pop_layout.csv``,
``fraction``). Per node and carrier, the extendable store, charger and discharger of
the base year are copied (costs, efficiencies, buses) into a non-extendable
``-<build_year>`` vintage: store ``e_nom`` = energy, charger ``p_nom`` = power (AC
input), discharger ``p_nom`` = power / its efficiency (so that it delivers the power on
the AC side, the ratio `add_battery_constraints` imposes on new batteries). All three
share one build year and lifetime, so the fleet retires as one block.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

CARRIERS = ("battery", "home battery")


def read_existing_batteries(fn) -> pd.DataFrame:
    df = pd.read_csv(fn, comment="#")
    missing = {"country", "carrier", "e_nom_mwh", "p_nom_mw"} - set(df.columns)
    if missing:
        raise ValueError(f"existing_batteries: {fn} lacks columns {sorted(missing)}")
    unknown = set(df.carrier) - set(CARRIERS)
    if unknown:
        raise ValueError(f"existing_batteries: unknown carriers {sorted(unknown)}")
    return df


def _copy(c, template: str, name: str, attr: str, value: float, build_year, lifetime):
    row = c.static.loc[template].copy()
    row[attr] = value
    row[f"{attr}_extendable"] = False
    row["build_year"] = build_year
    row["lifetime"] = lifetime
    c.static.loc[name] = row


def add_existing_batteries(
    n: pypsa.Network,
    batteries: pd.DataFrame,
    pop_layout: pd.DataFrame,
    baseyear: int,
    build_year: int,
    lifetime: float,
) -> None:
    """Add the fleet of `batteries` as fixed stores and links (see module docstring)."""
    fraction = pop_layout["fraction"]
    country = pop_layout["ct"]
    totals = {}
    for (ct, carrier), row in batteries.groupby(["country", "carrier"]).sum(
        numeric_only=True
    ).iterrows():
        nodes = fraction.index[country == ct]
        if nodes.empty or row.e_nom_mwh <= 0:
            continue
        for node in nodes:
            stem = f"{node} {carrier}"
            templates = {
                "Store": f"{stem}-{baseyear}",
                "charger": f"{stem} charger-{baseyear}",
                "discharger": f"{stem} discharger-{baseyear}",
            }
            if templates["Store"] not in n.stores.index:
                raise KeyError(
                    f"existing_batteries: no extendable store {templates['Store']}"
                )
            share = fraction[node]
            e_nom = row.e_nom_mwh * share
            p_nom = row.p_nom_mw * share
            stores, links = n.components["Store"], n.components["Link"]
            _copy(stores, templates["Store"], f"{stem}-{build_year}", "e_nom",
                  e_nom, build_year, lifetime)
            _copy(links, templates["charger"], f"{stem} charger-{build_year}",
                  "p_nom", p_nom, build_year, lifetime)
            eff = n.links.at[templates["discharger"], "efficiency"]
            _copy(links, templates["discharger"], f"{stem} discharger-{build_year}",
                  "p_nom", p_nom / eff, build_year, lifetime)
        t = totals.setdefault(carrier, [0.0, 0.0])
        t[0] += row.e_nom_mwh
        t[1] += row.p_nom_mw
    for carrier, (e, p) in totals.items():
        logger.info(
            f"existing_batteries: {carrier} {e / 1e3:.1f} GWh / {p / 1e3:.1f} GW, "
            f"build year {build_year}, lifetime {lifetime:g} a"
        )
