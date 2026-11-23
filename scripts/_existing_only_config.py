# SPDX-License-Identifier: MIT
"""`existing_only:` config section: base-year dispatch run on existing capacities."""

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class ExistingOnlyConfig(BaseModel):
    """Base-year run (e.g. 2025) with today's capacities only (user, 2026-11-23)."""

    enable: bool = Field(
        False,
        description="Freeze the power sector, the electricity grid and building / "
        "district heating at their existing capacities in the first planning horizon "
        "(`scripts/_existing_only.py`): no new generators on electricity buses, power "
        "links (bus1 electricity), electricity and heat storage, heat supply links, AC "
        "lines or DC links; the transmission volume constraint is dropped. Other "
        "conversions (SMR, Haber-Bosch, electrolysis, fuel supply, distribution grid) "
        "stay optimised. Myopic, one horizon.",
    )
    renewable_capacities_file: str | None = Field(
        None,
        description="CSV `country, technology (PV, Onshore, Offshore), year, "
        "capacity_mw`: replaces powerplantmatching's IRENASTAT values for those years "
        "in `add_existing_baseyear` (IRENASTAT ends one year before the base year).",
    )
    co2_price: float | None = Field(
        None,
        description="CO2 price [EUR/t] on every tonne entering `co2 atmosphere` "
        "(marginal cost of the atmosphere store), e.g. the EU ETS annual average.",
    )
    gb_load_dukes: bool = Field(
        False,
        description="Same as `patex.gb_load_dukes` without `patex.enable`: Great "
        "Britain's load scaled to DUKES 'Electricity available' of the weather year.",
    )


class ExistingOnlyConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            existing_only=(ExistingOnlyConfig, Field(default_factory=ExistingOnlyConfig)),
        )
