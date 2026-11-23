# SPDX-License-Identifier: MIT
"""
Base-year dispatch run on existing capacities (``existing_only``, user 2026-11-23).

- ``override_irena``: renewable capacities of recent years (IRENA's latest
  edition) in place of powerplantmatching's IRENASTAT values;
- ``freeze_to_existing``: no new power, grid, electricity storage or heating
  capacity; other conversions stay optimised;
- ``add_co2_price``: the EU ETS price on the CO2 of the sectors it covers.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

ELECTRIC_BUS_CARRIERS = {"AC", "low voltage"}
#: extendable links kept extendable although their output is electricity or heat
KEEP_LINKS = {"electricity distribution grid", "waste CHP", "waste CHP CC"}
#: stores frozen (electricity and thermal storage)
STORE_KEYWORDS = ("battery", "water tanks", "water pits")


def read_capacity_overrides(path: str) -> pd.DataFrame:
    """CSV ``country, technology, year, capacity_mw`` (``#`` comments allowed)."""
    df = pd.read_csv(path, comment="#")
    missing = {"country", "technology", "year", "capacity_mw"} - set(df.columns)
    if missing:
        raise ValueError(f"{path}: missing columns {sorted(missing)}")
    return df


def override_irena(irena: pd.Series, overrides: pd.DataFrame) -> pd.Series:
    """IRENASTAT capacities (Technology, Country, Year) → MW with ``overrides``.

    For each (technology, country) of ``overrides`` its years replace IRENASTAT's;
    IRENASTAT may have several rows per technology (grid / off-grid): they are
    summed first, as ``add_existing_renewables`` does.
    """
    out = irena.groupby(level=["Technology", "Country", "Year"]).sum()
    new = overrides.set_index(["technology", "country", "year"])["capacity_mw"]
    new.index = new.index.set_names(["Technology", "Country", "Year"])
    out = out.drop(out.index.intersection(new.index))
    return pd.concat([out, new]).sort_index()


def freeze_to_existing(n: pypsa.Network) -> pd.Series:
    """Make power, grid, electricity / heat storage and heating non-extendable.

    Extendable assets keep their ``p_nom`` (existing vintage of the base year, 0
    otherwise). Reversed twins of bidirectional links get the forward capacity.
    Returns the number of frozen assets per component.
    """
    bus_carrier = n.buses.carrier

    def electric_or_heat(buses: pd.Series) -> pd.Series:
        c = buses.map(bus_carrier).fillna("")
        return c.isin(ELECTRIC_BUS_CARRIERS) | c.str.endswith("heat")

    counts = {}
    g = n.generators
    gen = (
        g.p_nom_extendable
        & electric_or_heat(g.bus)
        & ~g.carrier.str.contains("vent")
        & (g.carrier != "load")
    )
    n.generators.loc[gen, "p_nom_extendable"] = False
    counts["Generator"] = int(gen.sum())

    su = n.storage_units.p_nom_extendable
    n.storage_units.loc[su, "p_nom_extendable"] = False
    counts["StorageUnit"] = int(su.sum())

    s = n.stores
    st = s.e_nom_extendable & s.carrier.str.contains("|".join(STORE_KEYWORDS))
    n.stores.loc[st, "e_nom_extendable"] = False
    counts["Store"] = int(st.sum())

    lines = n.lines.s_nom_extendable
    n.lines.loc[lines, "s_nom_extendable"] = False
    counts["Line"] = int(lines.sum())

    links = n.links
    is_storage_link = links.carrier.str.contains("|".join(STORE_KEYWORDS))
    lk = links.p_nom_extendable & ~links.carrier.isin(KEEP_LINKS) & (
        (links.carrier == "DC") | electric_or_heat(links.bus1) | is_storage_link
    )
    n.links.loc[lk, "p_nom_extendable"] = False
    counts["Link"] = int(lk.sum())

    # reversed twins (lossy bidirectional DC links): same capacity as the forward
    if "reversed" in n.links:
        rev = n.links.index[lk & n.links.reversed.fillna(False).astype(bool)]
        fwd = rev.str.replace("-reversed", "", regex=False)
        known = fwd.isin(n.links.index)
        n.links.loc[rev[known], "p_nom"] = n.links.loc[fwd[known], "p_nom"].values

    # transmission volume / cost limit has no variable left
    limit = n.global_constraints.index[
        n.global_constraints.type.str.startswith("transmission_")
    ]
    n.remove("GlobalConstraint", limit)

    counts = pd.Series(counts)
    logger.info(f"existing_only: frozen extendable assets {counts.to_dict()}")
    return counts


def ets_share(carrier: str, shares: dict[str, float]) -> float:
    """Share of a carrier's CO2 under the EU ETS: the longest key of ``shares`` that
    starts the carrier name; 1 for any other emitter."""
    keys = [k for k in shares if carrier.startswith(k)]
    return float(shares[max(keys, key=len)]) if keys else 1.0


def add_co2_price(
    n: pypsa.Network, price: float, shares: dict[str, float] | None = None
) -> pd.Series:
    """EU ETS price [EUR/t] on the CO2 a link emits to ``co2 atmosphere``.

    Each link's positive efficiencies towards ``co2 atmosphere`` (t per MWh of
    ``p0``) times ``price`` times its ETS share (``ets_share``: 0 for sectors
    outside the ETS, a fraction for partly covered ones) are added to its marginal
    cost. Removals (negative ports) earn nothing, as in the ETS. Returns the share
    applied per carrier of the priced links.
    """
    shares = shares or {}
    links = n.links
    co2_per_mwh = pd.Series(0.0, index=links.index)
    for port in [c[3:] for c in links.columns if c.startswith("bus") and c[3:].isdigit()]:
        eff = "efficiency" if port == "1" else f"efficiency{port}"
        if eff not in links:
            continue
        on_atm = links[f"bus{port}"] == "co2 atmosphere"
        if port != "1" and f"{eff}" in n.links_t and not n.links_t[eff].empty:
            varying = n.links_t[eff].columns.intersection(links.index[on_atm])
            if len(varying):
                raise ValueError(
                    f"existing_only.co2_price: time-varying CO2 port on {list(varying)}"
                )
        co2_per_mwh += links[eff].where(on_atm, 0.0).clip(lower=0.0)
    emitting = co2_per_mwh > 0
    share = links.loc[emitting, "carrier"].map(lambda c: ets_share(c, shares))
    n.links.loc[emitting, "marginal_cost"] += float(price) * share * co2_per_mwh[emitting]
    applied = share.groupby(links.loc[emitting, "carrier"]).first().sort_index()
    logger.info(
        f"existing_only: CO2 price {price} EUR/t x ETS share per carrier "
        f"{applied.round(3).to_dict()}"
    )
    return applied
