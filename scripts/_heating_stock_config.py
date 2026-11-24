# SPDX-License-Identifier: MIT
"""`heating_stock:` config section: existing building heating sized on the peak load."""

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class HeatingStockConfig(BaseModel):
    """Existing decentral heating stock of the first horizon (user, 2026-11-24)."""

    enable: bool = Field(
        False,
        description="Replace upstream's existing building heating stock (EC study, "
        "2012, distributed by population) in `add_existing_baseyear`: each "
        "residential / services rural and urban decentral heat bus gets "
        "`peak_multiplier` x its peak heat load, split by its country's technology "
        "shares (`shares_file`); ground heat pumps go to rural buses first, urban "
        "decentral heat pumps are air-sourced. Urban central (district heating) is "
        "unchanged (none, as upstream). `scripts/_heating_stock.py`.",
    )
    shares_file: str = Field(
        "data/heating_stock_shares_2023.csv",
        description="CSV `country, gas boiler, coal boiler, oil boiler, resistive "
        "heater, air heat pump, ground heat pump, biomass boiler, coal boiler "
        "efficiency`: share of useful heat by technology (built by "
        "`scripts/build_heating_stock_shares.py`, JRC-IDEES 2023).",
    )
    peak_multiplier: float = Field(
        1.65,
        description="Installed heat output / peak heat load of the bus. 1.65: median "
        "ratio of upstream's 2012 stock to the peak decentral heat load over the 26 "
        "countries of the EC study (`scripts/build_existing_heating_ch_no.py`).",
    )
    coal_boilers: bool = Field(
        True,
        description="Keep solid-fuel boilers as coal boilers (`EU coal` bus, coal CO2, "
        "efficiency from `shares_file`, decentral oil boiler costs and lifetime); "
        "false: merged into oil boilers as upstream.",
    )


class HeatingStockConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            heating_stock=(HeatingStockConfig, Field(default_factory=HeatingStockConfig)),
        )
