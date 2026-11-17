# SPDX-License-Identifier: MIT
"""
Carbon in plastics counted as in the inventory (``patex.inventory_product_carbon``).

PyPSA-Eur pools fossil, bio and synthetic liquids on one oil bus. Bio (and captured)
carbon is credited where it enters the pool (negative CO2), every MWh burned from the
pool emits the oil CO2 factor f, and naphtha for plastics (``naphtha for industry``)
draws from the pool without CO2. When the non-fossil liquids exceed what is burned, the
excess ends up in plastics and the model counts it as a removal, which the UNFCCC
inventory (basis of the CO2 target) does not: biogenic carbon in products is no
removal (IPCC 2006: biomass CO2 is an information item, uptake is in AFOLU; harvested
wood products only), and captured fossil CO2 used in products counts where captured.

Correction, accounting only (no constraint on which liquid makes the plastics): a CO2
source on the atmosphere bus, ``bio carbon in products``, with, over the year,

    correction >= f × (naphtha drawn from the pool − fossil supply into the pool)

and correction >= 0. The pool being fungible, the model's total then equals the
inventory's: plastics count 0 whatever their origin, burned bio liquids 0, burned fossil
f. A tiny cost keeps the source at that minimum. Fossil supply: ``oil refining`` output
and fossil oil generators on the oil buses.
"""

import logging

import numpy as np
import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

LIMIT_TYPE = "product_carbon"
CARRIER = "bio carbon in products"
ATMOSPHERE = "co2 atmosphere"

#: fossil supply into the oil pool (component, carriers)
FOSSIL_SUPPLY = [("Link", ["oil refining"]), ("Generator", ["oil", "oil primary", "oil production"])]
#: feedstock drawn from the oil pool without CO2, its carbon kept in products
FEEDSTOCK = ["naphtha for industry"]


def add_product_carbon_correction(n: pypsa.Network, co2_intensity: float) -> None:
    """Correction source on the atmosphere bus and the ``GlobalConstraint`` marker
    (type ``product_carbon``, ``constant`` = oil CO2 factor [t/MWh]) that
    ``solve_network`` turns into the annual bound."""
    if not n.links.carrier.isin(FEEDSTOCK).any() or ATMOSPHERE not in n.buses.index:
        logger.info("Product carbon: no naphtha or no atmosphere bus, nothing added")
        return
    if CARRIER not in n.carriers.index:
        n.add("Carrier", CARRIER)
    n.add(
        "Generator",
        "EU " + CARRIER,
        bus=ATMOSPHERE,
        carrier=CARRIER,
        p_nom=correction_bound(n, co2_intensity),  # t CO2/h
        marginal_cost=1e-3,  # keeps the correction at its minimum
    )
    n.add(
        "GlobalConstraint",
        "product carbon oil",
        type=LIMIT_TYPE,
        carrier_attribute="oil",
        sense=">=",
        constant=co2_intensity,
    )
    logger.info(
        f"Product carbon: CO2 correction {co2_intensity:.4f} t/MWh × max(0, naphtha − "
        "fossil oil supply)"
    )


def correction_bound(n: pypsa.Network, co2_intensity: float) -> float:
    """Hourly bound of the correction [t CO2/h]: 2 × f × mean naphtha demand. The
    annual correction is at most f × annual naphtha, so it never binds; a realistic
    bound keeps the LP well scaled (a bound of 1e9 left the barrier solution loose,
    run 103752)."""
    naphtha = n.links.index[n.links.carrier.isin(FEEDSTOCK)]
    buses = n.links.loc[naphtha, "bus1"].unique()
    loads = n.loads.index[n.loads.bus.isin(buses)]
    if len(loads):
        p_set = n.get_switchable_as_dense("Load", "p_set")[loads]
        mean = float(p_set.sum(axis=1).mean())
    else:  # no naphtha load: the links' capacity
        mean = float(n.links.loc[naphtha, "p_nom"].sum())
    return max(2.0 * co2_intensity * mean, 1.0)


def add_product_carbon_constraints(n: pypsa.Network, sns: pd.Index) -> None:
    """Σ_t w correction >= f × Σ_t w (naphtha − fossil supply into the oil pool)."""
    w = n.snapshot_weightings.loc[sns, "generators"]
    oil_buses = n.buses.index[n.buses.carrier == "oil"]
    for name, glc in n.global_constraints[n.global_constraints.type == LIMIT_TYPE].iterrows():
        f = float(glc.constant)
        fossil = []
        for component, carriers in FOSSIL_SUPPLY:
            static = n.static(component)
            if component == "Link":
                idx = static.index[static.carrier.isin(carriers) & static.bus1.isin(oil_buses)]
                if len(idx):
                    p = n.model["Link-p"].loc[sns, idx] * static.loc[idx, "efficiency"]
                    fossil.append((p * w).sum())
            else:
                idx = static.index[static.carrier.isin(carriers) & static.bus.isin(oil_buses)]
                if len(idx):
                    fossil.append((n.model["Generator-p"].loc[sns, idx] * w).sum())
        naphtha = n.links.index[n.links.carrier.isin(FEEDSTOCK) & n.links.bus0.isin(oil_buses)]
        correction = n.generators.index[n.generators.carrier == CARRIER]
        lhs = (n.model["Generator-p"].loc[sns, correction] * w).sum()
        rhs = f * (n.model["Link-p"].loc[sns, naphtha] * w).sum()
        for term in fossil:
            rhs = rhs - f * term
        n.model.add_constraints(lhs - rhs >= 0, name=f"GlobalConstraint-{name}")


def oil_co2_intensity(n: pypsa.Network) -> float:
    """Oil CO2 factor [t/MWh]: the atmosphere efficiency of links burning from the oil
    pool (median), the same factor the combustion links use."""
    oil_buses = n.buses.index[n.buses.carrier == "oil"]
    values = []
    for k in range(2, 5):
        if f"bus{k}" in n.links:
            m = n.links.bus0.isin(oil_buses) & (n.links[f"bus{k}"] == ATMOSPHERE)
            values.append(n.links.loc[m, f"efficiency{k}"])
    values = pd.concat(values) if values else pd.Series(dtype=float)
    values = values[values > 0]
    return float(values.median()) if len(values) else np.nan
