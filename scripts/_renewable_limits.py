# SPDX-License-Identifier: MIT
"""
Capacity limits per country for wind and solar (``renewable_limits``, T31).

- Offshore wind: each country's goal is its ceiling at every horizon (the goal of
  ``offshore_goal_year``; up to ``planned_until`` the planned capacity of that year).
  PyPSA-Eur's per-class potentials (2 MW/km² of eligible sea) are kept. Where the
  country's cap is above its total potential (BE, DE, NL: upstream's potential is
  below national plans), every class potential of the country is multiplied by
  cap / total potential, i.e. a higher build density on the same sea area: the classes
  keep their shares and the solver cannot put the whole goal in the best class
  (``scale_offshore_potentials``, before brownfield subtracts existing capacity per
  class).
- Up to ``planned_until`` (2030): onshore wind, offshore wind and solar capped at the
  capacity planned for that year (``planned_file``: TYNDP 2026 National Trends+; solar
  of AT, CH, HU, EE, NO: IRENA 2023-2025 trend); a country without a planned value
  keeps no cap (offshore: its goal of that year). Ceilings only: the model may build
  less (audit #8).
- Ground-mounted PV (utility + single-axis tracking), every horizon: the country
  potential of ``ground_pv_file`` (farmland share from national rules + other eligible
  land; ``scripts/update_ground_pv_potential.py``), on top of PyPSA-Eur's per-node
  potentials.
- Onshore wind after ``planned_until``: the country potential of
  ``onshore_potential_file`` (config.patex: the national-law variant v12 of
  ``workflow_onwind_eu``; earlier JRC ENSPRESO "Reference - Large turbines", CH: BFE
  2022, NO: proxy SE, audit #15); per-node potentials scaled down to it
  (``scale_onshore_potentials``); countries not in the file keep PyPSA-Eur's.
- Other horizons and other resources: PyPSA-Eur's potentials, no build rate.

Each cap counts existing and new capacity of the group in the country. Written as
``GlobalConstraint`` rows (type ``renewable_limit``, ``carrier_attribute`` =
"<country> <group>", ``constant`` in MW) by ``compose_network``, solved by
``add_renewable_limit_constraints``. Config: ``scripts/_renewable_limits_config.py``;
reasons: ``docs/energy.md``.
"""

import logging

import numpy as np
import pandas as pd
import pypsa
import xarray as xr

logger = logging.getLogger(__name__)

LIMIT_TYPE = "renewable_limit"
GROUPS = {
    "onwind": ["onwind"],
    "offwind": ["offwind-ac", "offwind-dc", "offwind-float"],
    "solar": ["solar", "solar-hsat", "solar rooftop"],
    # ground-mounted PV (utility and single-axis tracking), ``ground_pv_file``
    "solar ground": ["solar", "solar-hsat"],
}


def country_caps(
    horizon: int, cfg: dict, goals: pd.DataFrame, planned: pd.DataFrame | None,
    ground_pv: pd.DataFrame | None = None, onshore: pd.DataFrame | None = None,
) -> dict[str, pd.Series]:
    """Group → cap per country [MW] at ``horizon``."""
    until = cfg.get("planned_until")
    early = until is not None and horizon <= until
    year = until if early else cfg["offshore_goal_year"]
    column = f"gw_{year}"
    if column not in goals:
        raise ValueError(f"renewable_limits: no column {column} in the offshore goals")
    caps = {"offwind": goals.set_index("country")[column].astype(float) * 1e3}
    if early and planned is not None:
        # planned capacity of that year, offshore included (overrides the goal)
        planned = planned.set_index("country")
        for group in ("onwind", "offwind", "solar"):
            if group in planned:
                values = planned[group].dropna().astype(float) * 1e3
                caps[group] = (
                    values.combine_first(caps[group]) if group == "offwind" else values
                )
    if not early and onshore is not None:
        # after the planned year: ENSPRESO reference potential (audit #15)
        caps["onwind"] = onshore.set_index("country")["cap_gw"].astype(float) * 1e3
    if ground_pv is not None:
        caps["solar ground"] = ground_pv.set_index("country")["cap_gw"].astype(float) * 1e3
    return caps


def scale_offshore_potentials(
    n: pypsa.Network, horizon: int, cfg: dict, goals: pd.DataFrame,
    planned: pd.DataFrame | None,
) -> pd.Series:
    """
    Where a country's offshore cap at ``horizon`` is above the sum of its per-class
    potentials (``p_nom_max`` of the extendable offwind generators of the horizon),
    multiply each of those potentials by cap / sum. Call before existing capacity is
    subtracted per class (``adjust_renewable_capacity_limits``, brownfield): the room
    left, sum of max(scaled potential - existing, 0), is then at least cap - existing,
    so the national cap binds and the class shares stay those of PyPSA-Eur. Returns
    the factor per scaled country.
    """
    caps = country_caps(horizon, cfg, goals, planned)["offwind"]
    country = n.generators.bus.map(n.buses.country)
    offwind = n.generators.carrier.isin(GROUPS["offwind"])
    ext = offwind & n.generators.p_nom_extendable
    missing = sorted(set(country[offwind]) - set(caps.index))
    if missing:
        logger.warning(
            f"renewable_limits: no offshore goal for {missing}, PyPSA-Eur's potential "
            "kept, no cap"
        )
    potential = n.generators.loc[ext, "p_nom_max"].groupby(country[ext]).sum()
    if not np.isfinite(potential).all():
        raise ValueError(f"renewable_limits: infinite offshore potential in {potential}")
    factors = (caps.reindex(potential.index) / potential).where(lambda f: f > 1).dropna()
    for ct, f in factors.items():
        n.generators.loc[ext & (country == ct), "p_nom_max"] *= f
    logger.info(
        f"renewable_limits {horizon} offwind: potential [GW] "
        + ", ".join(f"{c} {v / 1e3:.1f}" for c, v in potential.items())
        + "; scaled to the cap: "
        + (", ".join(f"{c} x{f:.2f}" for c, f in factors.items()) or "none")
    )
    return factors


def scale_onshore_potentials(
    n: pypsa.Network, horizon: int, cfg: dict, onshore: pd.DataFrame | None,
) -> pd.Series:
    """
    After ``planned_until``, where a country's onshore cap (``onshore_potential_file``,
    JRC ENSPRESO reference) is below the sum of its per-node, per-class potentials
    (``p_nom_max`` of the extendable onwind generators of the horizon), multiply each
    of them by cap / sum (audit #15): the national potential is the cap, spread over
    the nodes and resource classes in PyPSA-Eur's proportions, so the solver cannot
    put the whole cap in the best classes. Call before existing capacity is
    subtracted per class (as ``scale_offshore_potentials``); the country cap stays as
    a backstop. Returns the factor per scaled country.
    """
    until = cfg.get("planned_until")
    if onshore is None or (until is not None and horizon <= until):
        return pd.Series(dtype=float)
    caps = onshore.set_index("country")["cap_gw"].astype(float) * 1e3
    country = n.generators.bus.map(n.buses.country)
    ext = (n.generators.carrier == "onwind") & n.generators.p_nom_extendable
    potential = n.generators.loc[ext, "p_nom_max"].groupby(country[ext]).sum()
    if not np.isfinite(potential).all():
        raise ValueError(f"renewable_limits: infinite onshore potential in {potential}")
    factors = (caps.reindex(potential.index) / potential).where(lambda f: f < 1).dropna()
    for ct, f in factors.items():
        n.generators.loc[ext & (country == ct), "p_nom_max"] *= f
    missing = sorted(set(potential.index) - set(caps.index))
    logger.info(
        f"renewable_limits {horizon} onwind: potential [GW] "
        + ", ".join(f"{c} {v / 1e3:.1f}" for c, v in potential.items())
        + "; scaled to the cap: "
        + (", ".join(f"{c} x{f:.3f}" for c, f in factors.items()) or "none")
        + (f"; no cap (PyPSA-Eur potential kept): {missing}" if missing else "")
    )
    return factors


def apply_renewable_limits(
    n: pypsa.Network, horizon: int, cfg: dict, goals: pd.DataFrame,
    planned: pd.DataFrame | None, ground_pv: pd.DataFrame | None = None,
    onshore: pd.DataFrame | None = None,
) -> None:
    """Write the caps per country and group (offshore potentials: see
    ``scale_offshore_potentials``, called earlier)."""
    modelled = set(n.buses.country.dropna()) - {""}
    caps_by_group = country_caps(horizon, cfg, goals, planned, ground_pv, onshore)
    for group, caps in caps_by_group.items():
        if group != "offwind":
            missing = sorted(modelled - set(caps.index))
            if missing:
                logger.warning(f"renewable_limits {horizon}: no {group} cap for {missing}")
        for ct, cap in caps.items():
            if ct not in modelled:
                continue
            n.add(
                "GlobalConstraint",
                f"renewable limit {ct} {group}",
                type=LIMIT_TYPE,
                carrier_attribute=f"{ct} {group}",
                sense="<=",
                constant=cap,
            )
        logger.info(
            f"renewable_limits {horizon} {group} [GW]: "
            + ", ".join(f"{c} {v / 1e3:.1f}" for c, v in caps.items() if c in modelled)
        )


# groups whose cap is land (converted at fixed-tilt density): carriers weighted by
# their land per MW (``land_factors``); the other groups are capacity plans (1:1)
LAND_GROUPS = {"solar ground"}


def add_renewable_limit_constraints(
    n: pypsa.Network, land_factors: dict | None = None
) -> None:
    """
    Per country and group: new capacity (extendable generators) ≤ cap − existing
    capacity (non-extendable generators still in the network). Existing above the cap
    is logged and allows no new build. Named ``GlobalConstraint-<name>`` (dual in ``mu``).
    In a land group (``solar ground``) each carrier counts × its ``land_factors``
    entry (single-axis tracking PV needs more land per MW than fixed tilt; audit #19).
    """
    land_factors = land_factors or {}
    glcs = n.global_constraints[n.global_constraints.type == LIMIT_TYPE]
    if glcs.empty:
        return
    country = n.generators.bus.map(n.buses.country)
    p_nom = n.model["Generator-p_nom"]
    for name, glc in glcs.iterrows():
        ct, group = glc.carrier_attribute.split(" ", 1)
        gens = n.generators.index[
            n.generators.carrier.isin(GROUPS[group]) & (country == ct)
        ]
        ext = gens[n.generators.loc[gens, "p_nom_extendable"]]
        weight = pd.Series(1.0, index=gens)
        if group in LAND_GROUPS:
            weight = n.generators.loc[gens, "carrier"].map(land_factors).fillna(1.0)
        fixed = gens.difference(ext)
        existing = (n.generators.loc[fixed, "p_nom"] * weight[fixed]).sum()
        rhs = glc.constant - existing
        if rhs < 0:
            logger.warning(
                f"{name}: existing {existing / 1e3:.2f} GW above the cap "
                f"{glc.constant / 1e3:.2f} GW, no new build"
            )
            rhs = 0.0
        if ext.empty:
            continue
        dim = p_nom.dims[0]
        coeff = xr.DataArray(weight[ext].to_numpy(), coords={dim: ext})
        lhs = (coeff * p_nom.sel({dim: ext})).sum()
        n.model.add_constraints(lhs, "<=", rhs, name=f"GlobalConstraint-{name}")
