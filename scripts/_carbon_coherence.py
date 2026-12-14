# SPDX-License-Identifier: MIT
"""
One CO2 intensity per fuel on every link (``patex.co2_intensity``).

``compose_network`` writes PatEx's CO2 intensities of gas, oil and coal into the cost
table, and every link PyPSA-Eur builds from that table follows. Two kinds of link did
not, so the carbon a fuel carried in did not equal what it carried out:

- **Earlier vintages**: a link brought over by brownfield keeps the CO2 efficiencies of
  the horizon that built it, and PatEx's intensities change from horizon to horizon.
- **Fuels made from biogenic or captured carbon whose carbon uptake is not written from
  the fuel's intensity**: electrobiofuels and biomass-to-liquid take technology-data's
  oil content (0.2571 tCO2/MWh) out of the atmosphere while every MWh of oil burns at
  PatEx's: the model created CO2 that never entered it.

Two rules restore the balance, on the composed network (all vintages):

1. A link burning a fuel (``bus0`` on a fuel bus, every other carbon port a CO2 bus,
   CO2 out > 0) gets CO2 ports that add up to the fuel's intensity, the split between
   emitted and captured CO2 kept.
2. A link making a fuel from a carrier whose carbon the model does not track (biomass,
   biogas, hydrogen) and taking its carbon from one CO2 bus (atmosphere or CO2 stored)
   takes exactly the carbon of its outputs: fuel output x the fuel's intensity plus the
   CO2 it captures or emits.

Bio and synthetic fuels are then carbon-neutral as ``docs/energy.md`` states, at
PatEx's intensities.
"""

import logging

import numpy as np
import pandas as pd
import pypsa

logger = logging.getLogger(__name__)

#: buses carrying CO2 itself (t)
CO2_CARRIERS = ("co2", "co2 stored")
#: fuels whose CO2 intensity is set from the cost table
FUELS = ("gas", "oil", "coal", "lignite", "methanol")
#: other buses holding carbon the rules must not touch
OTHER_CARBON = (
    "process emissions",
    "industry waste fuel emissions",
    "non-sequestered HVC",
    "oil primary",
    "co2 sequestered",
)


def _ports(links: pd.DataFrame) -> list[tuple[str, str]]:
    """(bus column, efficiency column) of the output ports 1..N."""
    out = []
    for col in links.columns:
        if col.startswith("bus") and col[3:].isdigit() and int(col[3:]) >= 1:
            i = int(col[3:])
            out.append((col, "efficiency" if i == 1 else f"efficiency{i}"))
    return sorted(out, key=lambda p: int(p[0][3:]))


def make_carbon_coherent(n: pypsa.Network, intensity: dict[str, float]) -> pd.DataFrame:
    """Apply the two rules to ``n.links`` in place; return what changed.

    ``intensity``: tCO2/MWh per fuel carrier (keys among :data:`FUELS`). Returns one
    row per (carrier, rule) with the number of links and the largest change of a CO2
    efficiency.
    """
    intensity = {k: float(v) for k, v in intensity.items() if k in FUELS and np.isfinite(v)}
    links = n.links
    if links.empty or not intensity:
        return pd.DataFrame(columns=["carrier", "rule", "links", "max_change"])
    carrier_of = n.buses["carrier"]
    ports = _ports(links)
    bus0 = links["bus0"].map(carrier_of).fillna("")
    port_carrier = {b: links[b].map(carrier_of).fillna("") for b, _ in ports}
    changes = []

    for name in links.index:
        c0 = bus0[name]
        co2_ports, fuel_ports, other = [], [], False
        for b, e in ports:
            c = port_carrier[b][name]
            if not c:
                continue
            if c in CO2_CARRIERS:
                co2_ports.append(e)
            elif c in intensity:
                fuel_ports.append((e, c))
            elif c in OTHER_CARBON:
                other = True
        if other or not co2_ports:
            continue
        eff = links.loc[name, co2_ports].astype(float)

        # rule 1: fossil combustion at the fuel's intensity
        if c0 in intensity and not fuel_ports and (eff >= 0).all() and eff.sum() > 0:
            new = eff * (intensity[c0] / eff.sum())
            rule = "combustion"
        # rule 2: fuel from untracked carbon, uptake = carbon of the outputs
        elif c0 not in intensity and c0 not in CO2_CARRIERS and c0 not in OTHER_CARBON \
                and fuel_ports and (eff < 0).sum() == 1:
            source = eff.index[eff < 0][0]
            products = sum(float(links.at[name, e]) * intensity[c] for e, c in fuel_ports)
            emitted = float(eff[eff > 0].sum())
            new = eff.copy()
            new[source] = -(products + emitted)
            rule = "fuel synthesis"
        else:
            continue
        delta = (new - eff).abs().max()
        if delta > 1e-9:
            links.loc[name, co2_ports] = new.to_numpy()
            changes.append((links.at[name, "carrier"], rule, delta))

    table = pd.DataFrame(changes, columns=["carrier", "rule", "change"])
    if table.empty:
        return pd.DataFrame(columns=["carrier", "rule", "links", "max_change"])
    summary = table.groupby(["carrier", "rule"]).agg(
        links=("change", "size"), max_change=("change", "max")
    ).reset_index()
    for row in summary.itertuples(index=False):
        logger.info(
            "Carbon coherence (%s): %s, %d link(s), CO2 efficiency changed by up to "
            "%.4f t/MWh",
            row.rule, row.carrier, row.links, row.max_change,
        )
    return summary
