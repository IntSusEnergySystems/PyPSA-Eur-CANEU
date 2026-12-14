# SPDX-License-Identifier: MIT
"""
`interconnection_limits:` config section (T30); the rules are in
``scripts/_interconnection_limits.py``.

Registered in ``scripts/lib/validation/config_updates.py`` like ``patex:``.
"""

from typing import Literal

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class InterconnectionLimitsConfig(BaseModel):
    """Cross-border transmission capacity per border (T30)."""

    enable: bool = Field(
        False,
        description="Cap the usable capacity of each border (AC lines × s_max_pu + DC "
        "links, existing and new) at factor[horizon] × (usable capacity of PyPSA-Eur's "
        "grid + transfer-capacity increase of the TYNDP projects commissioned up to "
        "the horizon).",
    )
    projects_file: str = Field(
        "data/interconnection_projects_tyndp2024.csv",
        description="TYNDP 2024 transmission projects per border "
        "(`scripts/update_interconnection_projects.py`).",
    )
    project_statuses: list[int] = Field(
        default_factory=lambda: [2, 3, 4],
        description="TYNDP status IDs counted: 1 under consideration, 2 in planning, "
        "3 in permitting, 4 under construction.",
    )
    in_grid_until: int = Field(
        2025,
        description="Projects commissioned up to this year are taken as already in "
        "PyPSA-Eur's grid (OSM data) and not added.",
    )
    direction: Literal["max", "min", "mean"] = Field(
        "max",
        description="How the two directions of a project's transfer-capacity increase "
        "become one value (PyPSA lines and links are symmetric).",
    )
    factor: dict[int, float] = Field(
        default_factory=lambda: {2030: 1.0, 2035: 1.5, 2040: 1.5, 2045: 1.5, 2050: 1.5},
        description="Cap multiplier per planning horizon (a horizon without an entry "
        "takes the latest earlier one).",
    )
    needs_file: str | None = Field(
        "data/interconnection_needs_tyndp2024.csv",
        description="ENTSO-E TYNDP 2024 system needs per border "
        "(`scripts/update_interconnection_needs.py`): cross-border capacity increases "
        "additional to the 2030 grid, 2040 and 2050. Horizons after `needs_base_year` "
        "follow the needs rule instead of `factor` (empty: `factor` at every horizon).",
    )
    needs_base_year: int = Field(
        2030,
        description="Grid the needs are counted from (ENTSO-E: the 2030 grid); the needs "
        "are linear from 0 in this year to their 2040 and 2050 values.",
    )
    budget_multiplier: float = Field(
        1.5,
        description="New usable capacity over all modelled borders, above their "
        "`needs_base_year` cap, <= this × the sum of ENTSO-E's needs on those borders.",
    )
    border_multiplier: float = Field(
        2.5,
        description="Per border: cap = max(planned grid of the horizon, cap of "
        "`needs_base_year` + this × ENTSO-E's need on the border); borders without a need "
        "(zero or not on ENTSO-E's maps) take the mean need of the modelled borders.",
    )
    in_service_links: dict[str, float] = Field(
        default_factory=lambda: {"TYNDP2022_286": 500.0},
        description="DC links in service that upstream adds at zero capacity "
        "(`transmission_projects.new_link_capacity: zero`) and the OSM grid lacks: "
        "name → rating [MW], given before the base is taken (Greenlink IE–GB, "
        "500 MW, in service 2025).",
    )
    ntc_file: str | None = Field(
        "data/interconnection_ntc_2030.csv",
        description="TYNDP 2026 reference-grid NTC 2030, logged next to each cap for "
        "comparison only (empty: no comparison).",
    )


class InterconnectionLimitsConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            interconnection_limits=(
                InterconnectionLimitsConfig,
                Field(default_factory=InterconnectionLimitsConfig),
            ),
        )
