# SPDX-License-Identifier: MIT
"""
PatEx soft-link: fuel mix of international shipping from an external pathway
(``patex.shipping_override``).

PatEx keeps its energy per country (international marine bunkers, all fuels); only
the split between fuels is replaced, by shares of final energy interpolated linearly
between anchor years (e.g. IEA Net Zero Roadmap 2023, 2050 milestones). Oil is the
residual. Domestic navigation keeps PatEx's split.
"""

import numpy as np
import pandas as pd

#: fuels the override sets; oil takes the rest
OVERRIDE_FUELS = ("ammonia", "gas", "methanol")
#: load columns of add_shipping (final energy, no efficiency conversion)
SHIPPING_FUELS = ("hydrogen", "methanol", "oil", "ammonia", "gas")


def override_shares(anchors: dict, year: int) -> pd.Series:
    """Shares of international shipping final energy at ``year``.

    ``anchors``: {fuel: {year: share}} for ``OVERRIDE_FUELS``; linear between the
    anchor years, constant outside. Oil = 1 - the others.
    """
    unknown = set(anchors) - set(OVERRIDE_FUELS)
    if unknown:
        raise ValueError(
            f"patex.shipping_override.shares: unknown fuel(s) {sorted(unknown)} "
            f"(allowed: {OVERRIDE_FUELS}; oil is the residual)"
        )
    shares = {}
    for fuel in OVERRIDE_FUELS:
        points = {int(y): float(v) for y, v in (anchors.get(fuel) or {}).items()}
        if not points:
            shares[fuel] = 0.0
            continue
        years = sorted(points)
        shares[fuel] = float(np.interp(year, years, [points[y] for y in years]))
    out = pd.Series(shares)
    if (out < 0).any() or out.sum() > 1 + 1e-9:
        raise ValueError(
            f"patex.shipping_override: shares at {year} must be >= 0 and sum to <= 1, "
            f"got {out.to_dict()}"
        )
    out["oil"] = max(0.0, 1.0 - out.sum())
    return out


def shipping_fuel_demand(
    domestic: pd.Series,
    international: pd.Series,
    country: pd.Series,
    totals: pd.DataFrame,
    shares: pd.Series,
) -> pd.DataFrame:
    """node × fuel demand (same unit as ``domestic`` / ``international``).

    ``domestic`` / ``international``: non-electric navigation per node (PatEx
    country totals spread over the nodes as in PyPSA-Eur). ``country``: node →
    country. ``totals``: PatEx energy totals per country with ``total domestic
    navigation``, ``total international navigation``, ``hydrogen navigation``,
    ``hydrogen international navigation``, ``electricity international navigation``.

    International: all fuels of the bunkers, electricity and hydrogen included
    (node share of the country = its share of the non-electric bunkers), split by
    ``shares``. Domestic: PatEx's hydrogen share, the rest oil.
    """
    ct = country.loc[domestic.index]

    def ratio(numerator: pd.Series, denominator: str) -> pd.Series:
        d = totals[denominator]
        r = (numerator / d.where(d > 0)).fillna(0.0)
        return ct.map(r).fillna(0.0)

    intl_total = international * (
        1.0 + ratio(totals["electricity international navigation"], "total international navigation")
    )
    domestic_h2 = (
        totals["hydrogen navigation"] - totals["hydrogen international navigation"]
    ).clip(lower=0.0)
    h2_dom = domestic * ratio(domestic_h2, "total domestic navigation").clip(upper=1.0)

    out = pd.DataFrame(0.0, index=domestic.index, columns=list(SHIPPING_FUELS))
    out["hydrogen"] = h2_dom
    for fuel in OVERRIDE_FUELS:
        out[fuel] = intl_total * shares[fuel]
    out["oil"] = domestic - h2_dom + intl_total * shares["oil"]
    return out
