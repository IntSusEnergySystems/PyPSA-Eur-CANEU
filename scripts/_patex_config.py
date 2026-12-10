# SPDX-License-Identifier: MIT
"""
`patex:` config section for the PatEx soft-link.

Registered in ``scripts/lib/validation/config_updates.py`` (PyPSA-Eur's
soft-fork extension point, see doc/validation_dev.md). ``name`` is empty so that
``pixi run generate-config`` writes the section into ``config.default.yaml``,
which is where Snakemake reads the defaults from.
"""

from typing import Literal

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema


class PatexShippingOverride(BaseModel):
    """Fuel mix of international shipping from an external pathway."""

    enable: bool = Field(
        False,
        description="Replace PatEx's fuel split of international shipping (marine "
        "bunkers, all fuels incl. electricity and hydrogen) in the PatEx countries by "
        "`shares`; PatEx's energy per country is kept, domestic navigation keeps "
        "PatEx's split. Ammonia: load on the NH3 bus; gas: load on the gas bus with "
        "combustion CO2; methanol: PyPSA-Eur's shipping methanol; oil: the residual. "
        "Final energy, no efficiency conversion. Needs a bundle with `hydrogen / "
        "electricity international navigation`.",
    )
    shares: dict[str, dict[int, float]] = Field(
        default_factory=dict,
        description="{ammonia|gas|methanol: {year: share of final energy}}, linear "
        "between the years, constant outside; oil = 1 - their sum.",
    )
    source: str = Field("", description="Source of the shares (documentation only).")


class PatexDataCenters(BaseModel):
    """Data-centre electricity as its own flat load (docs/energy.md)."""

    enable: bool = Field(
        False,
        description="Data centres as a flat load `<node> data centres` in the EU27 PatEx "
        "countries: today's (2022, JRC EUR 31841 Figure 2; IE: CSO metered, "
        "`data/data_centres_today.csv`) taken out of the measured load (and of PatEx's "
        "base load with `in_patex_base_load`), the horizon's added: EU27 total from "
        "`eu_total`, then the relative "
        "growth of the TYNDP 2026 EU27 sum (`data/data_centres_tyndp2026.csv`), split "
        "with the TYNDP shares of `share_year`, no country below today's level. Split "
        "over a country's nodes like its measured load. Needs `base_load`.",
    )
    eu_total: dict[int, float] = Field(
        default_factory=lambda: {2024: 68.0, 2030: 114.0},
        description="EU27 data-centre electricity [TWh/a] per year, linear between the "
        "years (Commission COM(2026) 500, from IEA 2025: 68 TWh in 2024, 114 TWh in "
        "2030); after the last year, the relative growth of the TYNDP EU27 sum.",
    )
    tyndp_scenario: Literal["NT", "HEV", "LEV"] = Field(
        "NT",
        description="TYNDP 2026 scenario of the growth after `eu_total` and of the "
        "country shares (HEV / LEV have 2035 and 2040 only; other years from NT).",
    )
    in_patex_base_load: bool = Field(
        False,
        description="Whether PatEx's `electricity base load` holds today's data centres. "
        "False (user, 2026-12-01: PatEx has no data-centre electricity): today's are "
        "taken out of the measured load only (its shape), demand = PatEx base load + "
        "horizon's data centres. True: also taken out of PatEx's base load.",
    )
    share_year: int = Field(
        2040,
        description="TYNDP year whose country shares split the EU27 total (2040: the "
        "2030 values hold inconsistencies, e.g. IE below today's metered level).",
    )


class PatexConfig(BaseModel):
    """PatEx → PyPSA-Eur demand soft-link."""

    enable: bool = Field(
        False, description="Use PatEx demands for the countries of the run."
    )
    coupling_dir: str | None = Field(
        None,
        description="Bundle written by `patex-pypsa export-coupling` (holds pypsa_inputs/).",
    )
    fallback_countries: list[str] = Field(
        default_factory=lambda: ["AL", "BA", "CH", "GB", "ME", "MK", "NO", "RS", "XK"],
        description="Countries without PatEx data: they keep the PyPSA-Eur preprocessed "
        "demands. Any other modelled country missing from the PatEx bundle is an error.",
    )
    fallback_demand: Literal["pypsa", "eu_trend"] = Field(
        "pypsa",
        description="Demand of the modelled `fallback_countries`: `pypsa` = PyPSA-Eur's "
        "own pathways; `eu_trend` = the country's own base-year data (PyPSA-Eur energy "
        "totals; Eurostat and UNFCCC relative to the PatEx countries for industry) on "
        "the relative trend of the sum over the PatEx countries, fuel shares following "
        "the EU's relative change (patex_pypsa.fallback; user, 2026-11-12). Their rows "
        "are added to the PatEx tables, so every soft-link hook applies to them; import "
        "caps and CO2 storage still treat them as fallback countries.",
    )
    energy_totals: bool = Field(
        True,
        description="Override buildings, transport and agriculture annual totals per country.",
    )
    industry: bool = Field(
        True,
        description="Override industrial final energy per carrier and process emissions.",
    )
    co2_intensity: bool = Field(
        True,
        description="CO2 intensity of gas, oil and coal from PatEx's emission factors.",
    )
    district_heating: bool = Field(
        True,
        description="District heating share of heat demand per country from PatEx.",
    )
    heating_efficiencies: bool = Field(
        True,
        description="Final-to-useful building heat conversion of the PatEx countries with "
        "PatEx's own efficiencies (bundle `total {sector} {use} efficiency` = PatEx "
        "useful heat / final heat, technology mix of the horizon; audit #4) instead of "
        "`heating_efficiencies.csv` (today's mix): heat demand = PatEx's useful heat. The "
        "bundle's district heat share is on this useful heat. Fallback countries keep "
        "PyPSA-Eur's efficiencies.",
    )
    heat_pump_cap: bool = Field(
        False,
        description="Annual heat of the decentral heat pumps (rural, urban decentral) of "
        "each PatEx country at most PatEx's heat-pump useful heat of the horizon (bundle "
        "`heat pump heat`: electricity + ambient heat of the building heat pumps), one "
        "`heat_pump_limit` global constraint per country. District heating heat pumps "
        "are not capped; fallback countries neither.",
    )
    heat_pump_cap_source: Literal["patex", "trend"] = Field(
        "patex",
        description="Level of `heat_pump_cap`. 'patex': the bundle's `heat pump heat`. "
        "'trend': share of the decentral heat demand of the horizon on a logistic "
        "diffusion trend (rule `build_heat_pump_trend`: 2024 share from Eurostat ambient "
        "heat, one EU rate from the EHPA stock 2012-2024, ceiling = all decentral heat), "
        "times the decentral heat load of the network.",
    )
    heat_pump_trend_spf: float = Field(
        3.0,
        description="Seasonal performance factor turning Eurostat's ambient heat into "
        "heat-pump heat (heat = ambient / (1 - 1/SPF)), for `heat_pump_cap_source: "
        "trend`.",
    )
    heat_pump_trend_floor_countries: list[str] = Field(
        [],
        description="Countries whose 2024 heat-pump share (Eurostat ambient heat) is "
        "judged under-reported: their starting share is at least "
        "`heat_pump_trend_floor_quantile` of the other countries' starting shares.",
    )
    heat_pump_trend_floor_quantile: float = Field(
        0.25,
        description="Quantile of the other countries' 2024 heat-pump shares used as the "
        "floor of `heat_pump_trend_floor_countries`.",
    )
    resistive_heat_cap: bool = Field(
        False,
        description="Annual electricity of the decentral resistive heaters (rural, urban "
        "decentral; existing and new) of each PatEx country at most today's: "
        "`energy_totals` electricity for building space and water heating of "
        "`energy_totals_year` minus the heat pumps' (Eurostat ambient heat / (SPF - 1)), "
        "rule `build_heat_pump_trend`; one `resistive_heat_limit` global constraint per "
        "country. Goes with `heat_pump_cap_source: trend` (method B).",
    )
    heat_electricity_cap: bool = Field(
        False,
        description="Annual electricity of the decentral heat pumps and decentral "
        "resistive heaters (rural, urban decentral) of each PatEx country at most "
        "PatEx's electricity for building space and water heating of the horizon "
        "(bundle `electricity {residential,services} {space,water}`: heat-pump plus "
        "direct electric), one `heat_electricity_limit` global constraint per country. "
        "With `heat_pump_cap` it keeps the heat PatEx leaves on boilers from moving to "
        "resistive heaters. District heating and fallback countries are not capped.",
    )
    heat_pump_profile: bool = Field(
        False,
        description="Decentral heat pumps follow the heat demand they serve: in each "
        "snapshot their heat output is at most p_nom × (heat load of their bus / its "
        "peak), as a building heat pump sized on its building's demand; without it the "
        "aggregated node runs them as base load and boilers take the peaks. Applies to "
        "all countries.",
    )
    base_load: bool = Field(
        True,
        description="Rescale the residual electricity load per country to the PatEx value.",
    )
    cooling: bool = Field(
        False,
        description="PatEx's electric space cooling (bundle `electricity {residential,"
        "services} space cooling`) as its own load per node, with the Hotmaps "
        "residential and tertiary cooling profiles applied to the weather year, instead "
        "of inside the rescaled base load; today's electric cooling (JRC-IDEES, weather "
        "year) is taken out of the measured load with the same profiles (audit #5b). "
        "Fallback countries keep cooling in their base load. Needs `base_load`.",
    )
    data_centers: PatexDataCenters = Field(
        default_factory=PatexDataCenters,
        description="Data-centre electricity as its own flat load, today's taken out "
        "of the measured load's shape.",
    )
    gb_load_dukes: bool = Field(
        False,
        description="Scale Great Britain's measured load of the weather year to DUKES "
        "'Electricity available' (UK consumption + losses, DUKES 5.1.2, "
        "`data/dukes_electricity_available.csv`): upstream's NESO National Demand "
        "excludes embedded wind and solar (2013: -13 %, 2023: -25 %). Hourly shape kept.",
    )
    temperature_shift: dict[int, float] = Field(
        default_factory=dict,
        description="Uniform shift [°C] added, per planning horizon, to the weather year's "
        "outdoor temperature for the heat demand profile, the cooling profiles "
        "(`patex.cooling`), heat-pump COPs (air and ground sources) and district heating "
        "forward temperatures: the climate trend between the weather year and the "
        "horizon (audit #5b; user, 2026-11-16: weather year 2023, +0.3 °C in 2030, "
        "+0.7 °C in 2040, 0.4 °C per decade). Annual totals are unchanged (PatEx's); "
        "what today's measured load holds (electric heating, today's cooling) keeps "
        "the unshifted profiles. Horizons not listed: no shift.",
    )
    phev_fleet_factor: float = Field(
        0.0,
        description="Weight of a plug-in hybrid in the EV fleet that sizes chargers and EV "
        "batteries (PatEx `number bev` + factor × `number phev`; T16: 0, PHEVs count as "
        "combustion cars, their electric km stay in the load).",
    )
    import_limits: bool = Field(
        True,
        description="With `import_limits.enable`: caps on gross imports per fuel = PatEx "
        "imports summed over the modelled countries (replace `import_limits.limits`).",
    )
    fallback_import_caps: Literal["eu_per_capita", "eurostat"] = Field(
        "eu_per_capita",
        description="Import caps of the modelled countries without PatEx data (GB, NO, "
        "CH...), per fuel: `eu_per_capita` = EU import cap per person (PatEx caps of "
        "every country of the bundle / their population, JRC ARDECO) x the country's "
        "population (user, 2026-11-10); `eurostat` = its own Eurostat imports today.",
    )
    bioenergy: Literal["patex_imports", "self_sufficient", "pypsa_potentials"] = Field(
        "patex_imports",
        description="Bioenergy supply (needs `import_limits`). `patex_imports`: imports "
        "of solid biomass, biogas and bioliquids capped at PatEx's, domestic supply = "
        "PyPSA-Eur's potentials. `self_sufficient` (audit #7, user 2026-11-17): no bio "
        "imports into the modelled region; domestic supply per carrier, summed over all "
        "modelled countries, <= min(PyPSA-Eur's potential, PatEx domestic production + "
        "imports of the PatEx countries + PyPSA-Eur's potential of the other countries); "
        "PyPSA-Eur's 'unsustainable' biomass (today's production, phased out by 2040) "
        "as set by `unsustainable_bio_use`. `pypsa_potentials` (user, "
        "2026-12-09): as `self_sufficient` without the PatEx cap: domestic supply = "
        "PyPSA-Eur's potentials (ENSPRESO residues of `biomass.scenario`, no stemwood or "
        "energy crops) plus the phased-out 'unsustainable' part.",
    )
    unsustainable_bio_use: Literal["fixed", "upper_bound"] = Field(
        "fixed",
        description="PyPSA-Eur's 'unsustainable' biomass (today's production x "
        "`biomass.share_unsustainable_use_retained`) with `bioenergy: self_sufficient` "
        "or `pypsa_potentials`. `fixed` (user, 2026-12-10): used in full, as upstream "
        "(`e_sum_min = e_sum_max`, `==` global constraint), so 2030 keeps today's "
        "bioenergy whatever its price. `upper_bound` (audit #7, 2026-11-17 to "
        "2026-12-10): `e_sum_min = 0`, global constraint `<=`.",
    )
    bio_phaseout_base_year: int | None = Field(
        None,
        description="Base year of PyPSA-Eur's 'unsustainable' bioenergy (today's primary "
        "production of solid biofuels, biogas and liquid biofuels, phased out with "
        "`biomass.share_unsustainable_use_retained`): Eurostat `nrg_bal_c` PPRD of this "
        "year per country (latest earlier year where missing); GB (no Eurostat data "
        "after 2019): its 2019 Eurostat value x DUKES Table 1.1 bioenergy & waste "
        "production of this year / 2019 (`data/gb_bioenergy_production_dukes.csv`). "
        "None: upstream's year (2019 with GB modelled, else 2021).",
    )
    biogas_costs: Literal["technology_data", "dea_v0015"] = Field(
        "technology_data",
        description="Biogas cost assumptions. `technology_data`: upstream's (fuel 'biogas' "
        "from 'JRC and Zappa', plant and upgrading from an earlier Danish Energy Agency "
        "edition). `dea_v0015` (user, 2026-12-09): feedstock = technology-data's "
        "'biogas manure' fuel (JRC ENSPRESO) and the plant and upgrading investment, "
        "fixed and variable O&M of the Danish Energy Agency's catalogue 'Renewable "
        "fuels' version 0015 (sheets 81 and 91, small plants; "
        "`data/biogas_costs_dea_v0015.csv`).",
    )
    inventory_product_carbon: bool = Field(
        False,
        description="Carbon in plastics counted as in the UNFCCC inventory (audit #7): "
        "when bio or synthetic liquids end in naphtha (more naphtha than fossil oil "
        "supply into the pool), a CO2 correction of oil factor x the excess cancels the "
        "removal the model would otherwise count; plastics can be made from any liquid "
        "(`scripts/_product_carbon.py`).",
    )
    co2_sequestration: bool = Field(
        True,
        description="Total CO2 sequestration cap of each horizon = PatEx's CO2 stored "
        "summed over the modelled countries (replaces `sector.co2_sequestration_"
        "potential`; T32). Fallback countries have no PatEx figure and share it.",
    )
    plastics_eol_co2: bool = Field(
        False,
        description="CO2 of plastics (HVC) that are not burned for energy. False = PatEx / "
        "inventory convention: only waste-to-energy plants emit (`industry: "
        "waste_to_energy`); True = PyPSA-Eur default, all of it goes to the air.",
    )
    waste_to_energy: bool = Field(
        False,
        description="Plastics end of life as in PatEx and the 1990 inventory (audit #2): "
        "the non-renewable waste PatEx burns in power and heat plants (bundle "
        "`waste to energy fuel` / `co2`) must be burned in waste CHPs within the year, at "
        "PatEx's CO2 factor; the rest of the naphtha carbon stays in products (no "
        "`HVC to air`). Needs `industry: waste_to_energy` and `plastics_eol_co2: false`.",
    )
    non_modelled_emissions: bool = Field(
        False,
        description="CO2 of the 1990 inventory scope without a flow in the model "
        "(audit #10): coke ovens and other energy industries (CRF 1.A.1.c), fugitive "
        "emissions (1.B), agricultural liming and urea (3.G, 3.H), from the bundle's "
        "`non-modelled co2 *` columns (PatEx; fallback countries on the EU trend of "
        "their UNFCCC share), added as fixed emissions to `co2 atmosphere` without a "
        "capture option, so that the model's total covers the cap's baseline scope.",
    )
    renewable_waste: bool = Field(
        False,
        description="Renewable (biogenic) waste PatEx burns in power and heat plants "
        "(bundle `waste to energy renewable fuel`), capped per country at the ENSPRESO "
        "municipal waste potential, must-burn in `renewable waste CHP` (no CO2) or, with "
        "`industry: waste_to_energy_cc`, `renewable waste CHP CC` (biogenic CO2 captured: "
        "BECCS or e-fuels). Needs `waste_to_energy` (audit #7).",
    )


    shipping_override: PatexShippingOverride = Field(
        default_factory=PatexShippingOverride,
        description="Fuel mix of international shipping from an external pathway "
        "(e.g. IEA NZE) instead of PatEx's.",
    )


class PatexConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            patex=(PatexConfig, Field(default_factory=PatexConfig)),
        )
