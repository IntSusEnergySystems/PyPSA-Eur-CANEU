# SPDX-License-Identifier: MIT
"""
Base-year dispatch run on existing capacities (``existing_only``, user 2026-11-23).

- ``override_irena``: renewable capacities of recent years (IRENA's latest
  edition) in place of powerplantmatching's IRENASTAT values;
- ``freeze_to_existing``: no new power, grid, electricity storage or heating
  capacity; other conversions stay optimised;
- ``add_co2_price``: a CO2 price on every tonne emitted to the atmosphere.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

ELECTRIC_BUS_CARRIERS = {"AC", "low voltage"}
#: extendable links kept extendable although their output is electricity or heat
KEEP_LINKS = {"electricity distribution grid"}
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


def add_co2_price(n: pypsa.Network, price: float) -> None:
    """CO2 price [EUR/t] on emissions: marginal cost of the atmosphere store.

    A store's dispatch p is negative while it fills, so a marginal cost of
    -price costs +price per tonne emitted (and credits removals).
    """
    atm = n.stores.index[n.stores.bus == "co2 atmosphere"]
    if atm.empty:
        raise ValueError("existing_only.co2_price: no store on 'co2 atmosphere'")
    n.stores.loc[atm, "marginal_cost"] = -float(price)
    logger.info(f"existing_only: CO2 price {price} EUR/t on {list(atm)}")
