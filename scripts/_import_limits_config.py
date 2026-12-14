# SPDX-License-Identifier: MIT
"""
`import_limits:` config section: caps on gross imports per fuel for the whole
optimised region (self-sufficiency scenarios).

Standalone (no PatEx needed). Registered in
``scripts/lib/validation/config_updates.py`` like ``patex:``; with
``patex.import_limits`` the caps come from the PatEx bundle instead.
"""

from typing import Literal

from pydantic import BaseModel, Field

from scripts.lib.validation.config._base import ConfigUpdater
from scripts.lib.validation.config._schema import ConfigSchema

#: fuel → (component, carriers) whose supply counts as import of that fuel.
#: Links count their output (p × efficiency), generators their dispatch.
IMPORT_FUELS = {
    # fossil: LNG and pipeline entries (domestic production is split off as
    # `gas production` when the limits are enabled and the gas network is on)
    "gas": ("Generator", ["gas"]),
    "oil": ("Generator", ["oil primary", "oil"]),
    # PyPSA-Eur has no domestic hard coal; lignite is domestic
    "coal": ("Generator", ["coal"]),
    "H2": ("Generator", ["import H2"]),
    "NH3": ("Generator", ["import NH3"]),
    # carbon-neutral imports (`sector.imports`, `sector.solid_biomass_import`,
    # `import_limits.bio_imports`)
    "synthetic gas": ("Link", ["import gas"]),
    "synthetic oil": ("Link", ["import oil"]),
    "methanol": ("Link", ["import methanol"]),
    "solid biomass": ("Link", ["solid biomass import"]),
    "biogas": ("Link", ["import biogas"]),
    "bioliquids": ("Link", ["import bioliquids"]),
}

#: fuel → domestic supply components (``import_limits.domestic``). Generators
#: added by ``add_domestic_supply`` (gas: the split-off production generators);
#: lignite counts as domestic coal.
DOMESTIC_FUELS = {
    "gas": ("Generator", ["gas production"]),
    "oil": ("Generator", ["oil production"]),
    "coal": ("Generator", ["coal production", "lignite"]),
    # bioenergy (`patex.bioenergy: self_sufficient`): PyPSA-Eur's domestic potentials,
    # sustainable and "unsustainable" (today's production), incl. transported biomass
    "solid biomass": ("Generator", ["solid biomass", "unsustainable solid biomass"]),
    "biogas": ("Generator", ["biogas", "unsustainable biogas"]),
    "bioliquids": ("Generator", ["unsustainable bioliquids"]),
}


#: fuel → links carrying it between countries: their gross inflow into a region counts
#: as an import of that region (pipelines are one-way link pairs in PyPSA-Eur)
PIPELINES = {
    "gas": ["gas pipeline", "gas pipeline new"],
    "H2": ["H2 pipeline", "H2 pipeline retrofitted"],
}

#: fuels supplied on an EU-wide bus ("pool"): bus carriers of the pool. Countries outside
#: the PatEx region get their own copy of the pool's import / production components;
#: their net annual flow into the pool counts as an import of the EU (and their net draw
#: from it as their own import), in the cap of ``POOL_FLOW_FUEL``
POOLS = {
    "oil": ["oil primary", "oil"],
    "coal": ["coal", "lignite"],
    "methanol": ["methanol"],
    "NH3": ["NH3"],
}
#: fuel → pool it is supplied into
POOL_OF = {"oil": "oil", "synthetic oil": "oil", "bioliquids": "oil", "coal": "coal",
           "methanol": "methanol", "NH3": "NH3"}
#: pool → fuel whose cap counts the net flows (liquids of any origin count as oil)
POOL_FLOW_FUEL = {"oil": "oil", "coal": "coal", "methanol": "methanol", "NH3": "NH3"}

#: supply of non-fossil liquids into the oil pool (``export_shares``: not limited)
GREEN_LIQUIDS = {
    "Link": ["Fischer-Tropsch", "electrobiofuels", "biomass to liquid",
             "biomass to liquid CC", "import oil", "import bioliquids"],
    "Generator": ["unsustainable bioliquids"],
}

#: Eurostat SIEC of the imports and domestic production of countries without PatEx data
#: (`patex.fallback_countries`, e.g. GB, NO); a fuel without code: no import today, cap 0
EUROSTAT_IMPORTS = {
    "gas": ["G3000"],
    "oil": ["O4000XBIO"],
    "coal": ["C0000X0350-0370"],
    "solid biomass": ["R5110-5150_W6000RI"],
    "biogas": ["R5300"],
    "bioliquids": ["R5210P", "R5220P", "R5230P", "R5290"],
}


class ImportLimitsConfig(BaseModel):
    """Caps on gross imports per fuel, summed over all modelled countries."""

    enable: bool = Field(
        False,
        description="Add one global constraint per capped fuel (type `import_limit`).",
    )
    limits: dict[str, float | dict[int, float]] = Field(
        default_factory=dict,
        description="Fuel → cap [TWh/a] for the whole optimised region, a number or "
        "{planning horizon: number}. Fuels: " + ", ".join(IMPORT_FUELS) + ".",
    )
    domestic: dict[str, float | dict[int, float]] = Field(
        default_factory=dict,
        description="Fuel → cap on domestic production [TWh/a], whole region (fuels: "
        + ", ".join(DOMESTIC_FUELS)
        + "). Adds a domestic generator for oil and coal (PyPSA-Eur has none: "
        "without it all their supply counts as import); lignite counts as coal.",
    )
    uncapped_imports: list[str] = Field(
        default_factory=list,
        description="Fuels whose import caps are dropped in every region (PatEx region "
        "and modelled non-PatEx countries), e.g. [gas, oil, coal]: fossil supply is then "
        "set by the CO2 cap and prices, not by an import volume. Their domestic caps stay "
        "(see `patex_domestic`).",
    )
    patex_domestic: Literal["patex", "eurostat"] = Field(
        "patex",
        description="Domestic gas, oil and coal cap of the PatEx countries (with "
        "`patex.import_limits`). `patex`: min(PatEx production, Eurostat production), "
        "summed over the PatEx region. `eurostat`: Eurostat production (latest year "
        "<= energy_totals_year) x the official trajectory of `production_projections` "
        "where the file has rows for the country and fuel (flat otherwise); gas per "
        "country (fields per node), oil and coal summed (EU-wide bus). Needs gas, oil "
        "and coal in `uncapped_imports` (PatEx's import caps assume PatEx's production).",
    )
    domestic_production_discount: float = Field(
        0.0,
        description="Tie-break [EUR/MWh] subtracted from the fuel cost of the gas, oil "
        "and coal production of the PatEx countries, so that their fields produce "
        "before the non-PatEx countries' and before supply from outside the model at "
        "the same price. Must exceed `outside_production_discount`. Not a cost "
        "estimate.",
    )
    domestic_gas_capacity_fit: bool = Field(
        False,
        description="Raise the gas field capacity of each PatEx country to at least its "
        "domestic gas cap produced flat over the year (cap / 8760 h); add a field on "
        "the country's gas bus where PyPSA-Eur has none. PyPSA-Eur's capacities come "
        "from GEM, which lists only the large fields (e.g. Hungary 156 MW against an "
        "Eurostat production of about 15 TWh/year; Croatia none), so the caps could not "
        "bind. Never lowers a capacity.",
    )
    domestic_gas_netback: float = Field(
        0.0,
        description="Import costs avoided by the gas fields of the PatEx countries "
        "[EUR/MWh], subtracted from their fuel cost on top of "
        "`domestic_production_discount` (gas only). The fuel price is a delivered hub "
        "price (TTF-based), which includes what importers pay to bring gas into the EU "
        "grid (LNG regasification, entry tariffs); a domestic field avoids those costs, "
        "so its value to the system is the hub price minus them (netback). 0: off.",
    )
    transit_penalty: float = Field(
        0.01,
        description="Tie-break [EUR/MWh] on fuel flows between the PatEx region and a "
        "modelled non-PatEx country (net flows into or out of the EU-wide pools; gas and "
        "H2 pipelines crossing that boundary). Trade costs the same as importing from "
        "abroad; without it the solver is indifferent and may route one side's imports "
        "through the other. Not a cost estimate.",
    )
    uncapped_pool_tie_break: bool = Field(
        False,
        description="Apply `transit_penalty` also to the pool flows (oil, coal) of the "
        "fuels in `uncapped_imports`. Without a cap the regions' world-market import "
        "copies on the EU-wide bus are identical and the solver picks one arbitrarily "
        "(e.g. all of Europe's oil through CH); with it each region imports for itself.",
    )
    outside_production_discount: float = Field(
        0.0,
        description="Tie-break [EUR/MWh] subtracted from the fuel cost of the gas, oil "
        "and coal production of the modelled non-PatEx countries (e.g. GB, NO), so that "
        "their own production is used before supply from outside the model (LNG, "
        "pipeline entries, world oil) at the same price. Must exceed "
        "`transit_penalty`. Not a cost estimate.",
    )
    production_projections: str | list[str] | None = Field(
        None,
        description="CSV (or list of CSVs, concatenated) of official production "
        "projections (country, fuel, year, value): the domestic gas / oil / coal cap of "
        "a modelled non-PatEx country = its Eurostat production × projection(horizon) / "
        "projection(Eurostat year), linear between the listed years. Fuels without rows "
        "keep Eurostat's value.",
    )
    norway_gas_hub: bool = Field(
        False,
        description="Norway's gas fields on one offshore bus (the Gassled system), with "
        "the Norwegian export pipelines to their landing points (SciGRID_gas entries "
        "from Norway: Emden, Dornum, Dunkirk, Zeebrugge, Easington, St Fergus) instead "
        "of pipeline entries from outside the model. Needs the gas network, "
        "`import_limits.enable` and Norway in the model.",
    )
    trade_outside_caps: list[str] = Field(
        default_factory=list,
        description="Fuels whose exchanges between the PatEx region and a modelled "
        "non-PatEx country (pipelines, net pool flows) do not count in either side's "
        "import cap; imports from outside the model still do. For fuels made in the "
        "model (H2, methanol, NH3). The flows stay in the reports.",
    )
    import_prices: str | None = Field(
        None,
        description="CSV (carrier, year, price [EUR/MWh in the currency year of the cost "
        "data], source): prices of the world-market imports of `sector.imports` per "
        "horizon (linear between the years given, flat outside), replacing "
        "`sector.imports.price` for the carriers listed (e.g. H2, NH3, methanol).",
    )
    export_shares: str | None = Field(
        None,
        description="CSV (country, fuel, share): a modelled non-PatEx country's net "
        "flow of fossil oil into the EU-wide oil pool (net flow minus its own green "
        "liquids) <= share x its oil production; the rest of its production goes to the "
        "world market. Only `oil` (gas exports stay within the modelled countries).",
    )
    export_share_basis: Literal["production", "cap", "surplus"] = Field(
        "production",
        description="What `export_shares` multiplies. `production`: the country's oil "
        "production in the solution (then the share of its crude sold to the world "
        "market has no outlet in the model: the country produces only what it burns "
        "itself plus the share, so its exports follow its own oil use). `cap`: its "
        "domestic production cap of the horizon (`domestic limit oil <country>`): a "
        "fixed limit on the net flow, whatever it produces. `surplus`: its potential "
        "surplus, cap - its own fossil oil use (net flow <= share x (cap - own use), "
        "written as a limit on its production so that a net importer is not forced to "
        "draw from the pool), plus the `cap` limit; the share is then the part of the "
        "country's oil exports that goes to the EU.",
    )
    bio_imports: list[str] = Field(
        default_factory=list,
        description="Add carbon-neutral imports of `biogas` (into the gas buses) and/or "
        "`bioliquids` (into the oil bus), priced like PyPSA-Eur's domestic biogas and "
        "bioliquids (technology-data `biogas` and `biodiesel crops` fuel costs).",
    )


class ImportLimitsConfigUpdater(ConfigUpdater):
    name: str = ""
    docs_url: str | None = None

    def update(self) -> type[ConfigSchema]:
        return self._apply_updates(
            import_limits=(ImportLimitsConfig, Field(default_factory=ImportLimitsConfig)),
        )
