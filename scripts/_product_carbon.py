# SPDX-License-Identifier: MIT
"""
Carbon in products as in the inventory (``patex.inventory_product_carbon``).

Feedstock drawn from a pooled fuel bus without CO2 (naphtha for plastics from the oil
pool; gas feedstock from the gas buses, whose CO2 is in PatEx's process emissions)
keeps its carbon in products. PyPSA-Eur pools fossil, bio and synthetic fuels and
credits bio carbon where it enters the pool, so non-fossil carbon reaching feedstock
would count as a removal. The UNFCCC inventory (basis of the CO2 target) counts no
removal for biogenic carbon in products (IPCC 2006: biomass CO2 is an information
item, net uptake is in AFOLU; harvested wood products only) and counts captured fossil
CO2 used in products where it was captured. Per pool, over the year:

    fossil supply into the pool >= feedstock drawn from it

so that, the pool being fungible, all feedstock carbon can be fossil and all
non-fossil carbon is burned: model total = inventory total. Fossil supply: oil
refining output and fossil oil generators on the oil buses; gas generators (LNG and
pipeline entries, domestic production) on the gas buses.
"""

import logging

import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

LIMIT_TYPE = "product_carbon"

#: pool bus carrier → fossil supply components (component, carriers)
FOSSIL_SUPPLY = {
    "oil": [("Link", ["oil refining"]), ("Generator", ["oil", "oil primary", "oil production"])],
    "gas": [("Generator", ["gas", "gas production"])],
}
#: pool bus carrier → feedstock drawn without CO2 (component, carriers)
FEEDSTOCK = {
    "oil": ("Link", ["naphtha for industry"]),
    "gas": ("Load", ["gas feedstock for industry"]),
}


def add_product_carbon_markers(n: pypsa.Network) -> None:
    """One ``GlobalConstraint`` per pool with feedstock (type ``product_carbon``);
    ``solve_network`` writes the constraint, its dual goes to ``mu``."""
    for pool, (component, carriers) in FEEDSTOCK.items():
        static = n.static(component)
        if not static.carrier.isin(carriers).any():
            continue
        n.add(
            "GlobalConstraint",
            f"product carbon {pool}",
            type=LIMIT_TYPE,
            carrier_attribute=pool,
            sense=">=",
            constant=0.0,
        )
        logger.info(f"Product carbon ({pool}): fossil supply >= feedstock {carriers}")


def add_product_carbon_constraints(n: pypsa.Network, sns: pd.Index) -> None:
    """Σ_t w (fossil supply into the pool − feedstock drawn from it) >= 0 per pool."""
    w = n.snapshot_weightings.loc[sns, "generators"]
    pool_of_bus = n.buses.carrier
    glcs = n.global_constraints[n.global_constraints.type == LIMIT_TYPE]
    for name, glc in glcs.iterrows():
        pool = glc.carrier_attribute
        pool_buses = pool_of_bus.index[pool_of_bus == pool]
        supply = []
        for component, carriers in FOSSIL_SUPPLY[pool]:
            static = n.static(component)
            if component == "Link":
                idx = static.index[static.carrier.isin(carriers) & static.bus1.isin(pool_buses)]
                if len(idx):
                    p = n.model["Link-p"].loc[sns, idx] * static.loc[idx, "efficiency"]
                    supply.append((p * w).sum())
            else:
                idx = static.index[static.carrier.isin(carriers) & static.bus.isin(pool_buses)]
                if len(idx):
                    supply.append((n.model["Generator-p"].loc[sns, idx] * w).sum())
        component, carriers = FEEDSTOCK[pool]
        static = n.static(component)
        if component == "Link":
            idx = static.index[static.carrier.isin(carriers) & static.bus0.isin(pool_buses)]
            lhs = sum(supply) - (n.model["Link-p"].loc[sns, idx] * w).sum()
            rhs = 0.0
        else:  # loads are fixed: their annual sum is a constant
            idx = static.index[static.carrier.isin(carriers) & static.bus.isin(pool_buses)]
            p_set = n.get_switchable_as_dense("Load", "p_set", sns)[idx]
            lhs = sum(supply)
            rhs = float(p_set.mul(w, axis=0).sum().sum())
        if not supply:
            logger.warning(f"{name}: no fossil supply into the {pool} pool")
            continue
        n.model.add_constraints(lhs >= rhs, name=f"GlobalConstraint-{name}")
