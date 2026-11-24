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
        description="EU ETS price [EUR/t] added to the marginal cost of every link "
        "emitting to `co2 atmosphere`, times its `co2_price_shares` share.",
    )
    co2_price_shares: dict[str, float] = Field(
        default_factory=dict,
        description="{carrier prefix: share of its CO2 under the ETS}; longest prefix "
        "wins; emitters not listed: 1 (power, district heat, industry, refineries).",
    )
    fuel_prices_by_country: dict[str, dict[str, float]] = Field(
        default_factory=dict,
        description="{fuel carrier: {country: EUR/MWh_th}}: the power plants of that "
        "carrier in those countries pay this fuel price instead of the network's "
        "single one (difference added to the link marginal cost), e.g. lignite "
        "price groups.",
    )
    waste_to_energy_file: str | None = Field(
        None,
        description="CSV `country, waste to energy fuel [TWh], waste to energy co2 "
        "[Mt]`: non-renewable waste burned in power and heat plants, must-burn in "
        "waste CHPs (as `patex.waste_to_energy`, without PatEx); the rest of the "
        "naphtha carbon stays in products (no `HVC to air`). Needs "
        "`industry.waste_to_energy` and `sector.regional_oil_demand`.",
    )
    existing_heating_file: str | None = Field(
        None,
        description="CSV `country, gas boiler, coal boiler, oil boiler, resistive "
        "heater, air heat pump, ground heat pump, biomass boiler` [GW heat output]: "
        "replaces those countries' rows of upstream's building heating stock "
        "(`existing_heating_raw.csv`, EC study, 2012) in "
        "`build_existing_heating_distribution`.",
    )
    plant_efficiencies: bool = Field(
        False,
        description="Existing coal, lignite, CCGT, OCGT and oil plants take the "
        "capacity-weighted efficiency of their plants (powerplantmatching "
        "`Efficiency`) per node and vintage instead of the cost data's single "
        "value; plants without one count at the cost data's value.",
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
