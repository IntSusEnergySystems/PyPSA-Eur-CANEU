# SPDX-License-Identifier: MIT
"""`existing_batteries:` config section: stationary battery fleet of end 2025."""

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class ExistingBatteriesConfig(BaseModel):
    """Battery fleet of end 2025 as a fixed vintage of the first horizon (myopic)."""

    enable: bool = Field(
        False,
        description="Upstream adds no existing battery. With `enable`, "
        "`add_existing_baseyear` adds the fleet of `file` per country (split over the "
        "nodes by population) as non-extendable stores, chargers and dischargers of "
        "`battery` (utility-scale) and `home battery` (residential and commercial). "
        "See docs/energy.md, 'Existing batteries'.",
    )
    file: str = Field(
        "data/existing_batteries/existing_batteries_2025.csv",
        description="CSV with columns country, carrier (`battery`, `home battery`), "
        "e_nom_mwh, p_nom_mw (AC side); built by scripts/build_existing_batteries.py.",
    )
    build_year: int = Field(
        2025, description="Build year of the whole fleet (most of it built 2022-2025)."
    )
    lifetime: float = Field(
        15.0,
        description="Years, store and inverter alike (typical Li-ion warranty). "
        "technology-data has 25 years for the store and 10 for the inverter, which "
        "would leave stores without inverters from 2035.",
    )


class ExistingBatteriesConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            existing_batteries=(
                ExistingBatteriesConfig, Field(default_factory=ExistingBatteriesConfig)
            ),
        )
