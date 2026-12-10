# PatEx → PyPSA-Eur soft-link: data flow

How the outputs of PatEx (Climact's Pathways Explorer) enter this fork, sector by sector.
The link code outside this repository is the package `patex_pypsa`
([IntSusEnergySystems/PatEx-PyPSA](https://github.com/IntSusEnergySystems/PatEx-PyPSA));
the reasons behind each choice are in the "Why" section of each sector file and in its
`MODEL_CHANGES.md`, open questions in its `OPEN_QUESTIONS.md` (`Qn`), work items in its
`TODO.md` (`Tn`).

| Sector | File |
|---|---|
| Buildings (heat, electricity, cooking, district heating) | [buildings.md](buildings.md) |
| Transport (road, rail, aviation, navigation, EV fleet) | [transport.md](transport.md) |
| Industry (carriers, feedstock, process emissions, plastics) | [industry.md](industry.md) |
| Agriculture | [agriculture.md](agriculture.md) |
| EU-level PatEx runs split over countries (S2, S2-enhanced): method, inputs, checks | [downscaling.md](downscaling.md) |
| Same, variant with the shares of a sister scenario's country runs (under comparison) | [downscaling_pac.md](downscaling_pac.md) |
| S2, S2-enhanced as PatEx country runs with fitted country levers (under comparison) | [lever_fit.md](lever_fit.md) |
| Base-year run 2025 on existing capacities, official demand, no PatEx (`existing_only`) | [existing_2025.md](existing_2025.md) |
| Energy system (base load, CO2 intensities, CO2 budget, power, imports, nuclear, existing batteries, wind and solar limits, cross-border transmission, CO2 storage, waste) | [energy.md](energy.md) |

## Rule of the link

PatEx sets **what has to be served**: annual demand per country, carrier and horizon,
plus a few parameters (district heating share, EV fleet, process emissions, CO2 factors).
PyPSA-Eur decides **how**: capacities, dispatch, fuel origin (fossil / bio / synthetic),
CCS, trade, costs. Each country keeps PyPSA-Eur's split over its nodes and its hourly
profiles; only the annual total is PatEx's. No annual demand comes from PyPSA-Eur,
except for the countries without PatEx data (`patex.fallback_countries`).

CO2: process emissions come from PatEx; all other emissions are computed by PyPSA-Eur from
the fuels it supplies, with PatEx's CO2 factors ([energy.md](energy.md)).

## Pipeline

```
patex run ... -o run.pkl                       PatEx (uv env, pandas 2.2)
  └─ patex-pypsa export-coupling               rules data/extraction_rules.csv (+ checks)
       └─ <coupling_dir>/pypsa_inputs/         the "bundle", CSV only
            patex_energy_totals_{h}.csv        country × energy_totals columns [TWh]
            patex_industry_{h}.csv             country × industrial demand columns [TWh, MtCO2]
            patex_parameters_{h}.csv           district heat share, DH loss, number bev / phev,
                                               co2 stored [Mt/a]
            patex_co2_intensity_{h}.csv        gas / oil / coal, oil refining [tCO2/MWh]
            manifest.json                      checksums, horizons, countries
rule build_patex_demands (rules/patex.smk)     copies one horizon into resources/, fails if
                                               a modelled country is neither in the bundle
                                               nor in patex.fallback_countries
hooks (behind patex.enable, see sector files)  build_industrial_energy_demand_per_node,
                                               build_district_heat_share, compose_network,
                                               prepare_sector_network
```

Extraction rules: one signed term per row, rows with the same `category` are summed;
`target = ignore` declares a slice left out on purpose. The export fails if a PatEx demand
row is neither exported nor ignored (`coverage.csv`), if a demand is negative, or if a
horizon is missing (no interpolation).

## Common mechanism: country totals onto nodes

`patex_pypsa.override_country_totals(nodal, country_totals, node_country, fallback)`:
for each country in the bundle and each column, node value = PyPSA-Eur node value /
PyPSA-Eur country sum × PatEx country total. Where PyPSA-Eur has zero for the whole
country, the population fraction of the node is used. Countries absent from the bundle
keep PyPSA-Eur's values.

## Configuration (`patex:` section, `scripts/_patex_config.py`)

| Key | Default | Effect |
|---|---|---|
| `enable` | false | every hook below; without it the fork behaves as upstream |
| `coupling_dir` | — | bundle directory (`.../runs/<scenario>`) |
| `fallback_countries` | AL BA CH GB ME MK NO RS XK | countries without PatEx data |
| `fallback_demand` | `pypsa` (`eu_trend` in config.patex.yaml) | their demand: PyPSA-Eur's own, or their base-year data on PatEx's EU trend ([energy.md](energy.md)) |
| `fallback_import_caps` | `eu_per_capita` | their import caps: EU cap per person × population, or today's Eurostat imports |
| `energy_totals` | true | buildings, transport, agriculture totals |
| `industry` | true | industry carriers, feedstock gas, process emissions |
| `co2_intensity` | true | CO2 intensity of gas / oil / coal, refinery CO2 |
| `district_heating` | true | district heating share |
| `heating_efficiencies` | true | PatEx's final-to-useful heat efficiencies: heat demand = PatEx useful heat ([buildings.md](buildings.md)) |
| `heat_pump_cap` | false (true in `config.patex.yaml`) | decentral heat-pump heat per country ≤ PatEx's (bundle `heat pump heat`) ([buildings.md](buildings.md)) |
| `heat_pump_profile` | false (true in `config.patex.yaml`) | decentral heat pumps follow their bus heat load (output ≤ p_nom × load / peak) ([buildings.md](buildings.md)) |
| `heat_pump_cap_source` | `patex` | level of `heat_pump_cap`: `patex` (bundle `heat pump heat`) or `trend` (logistic market trend of the heat-pump share × decentral heat demand, rule `build_heat_pump_trend`) ([buildings.md](buildings.md)) |
| `heat_pump_trend_spf` | 3.0 | SPF turning Eurostat ambient heat into heat-pump heat for `heat_pump_cap_source: trend` |
| `heat_pump_trend_floor_countries`, `heat_pump_trend_floor_quantile` | `[]`, 0.25 | countries whose 2024 trend share is raised to at least that quantile of the other countries' shares |
| `resistive_heat_cap` | false | decentral resistive heater electricity per country ≤ today's (2023 building heating electricity minus heat-pump electricity), with `heat_pump_cap_source: trend` ([buildings.md](buildings.md)) |
| `heat_electricity_cap` | false (true in `config.patex.yaml`) | decentral heat-pump + resistive heater electricity per country ≤ PatEx's space and water heating electricity (bundle `electricity {residential,services} {space,water}`) ([buildings.md](buildings.md)) |
| `base_load` | true | residual electricity load (required by `energy_totals`) |
| `cooling` | true (false by default) | PatEx residential and services electric cooling as its own load with the Hotmaps cooling profiles, today's (JRC-IDEES) out of the measured load (audit #5b) |
| `data_centers` | enable false; eu_total {2024: 68, 2030: 114}, tyndp_scenario NT, share_year 2040, in_patex_base_load false | data-centre electricity as a flat load of its own (EU27) on top of PatEx's base load, today's (JRC 2022, IE CSO) out of the measured load's shape; Commission / IEA EU total, TYNDP 2026 growth and country shares ([energy.md](energy.md)) |
| `gb_load_dukes` | true (false by default) | GB load of the weather year scaled to DUKES "electricity available" ([energy.md](energy.md)) |
| `temperature_shift` | {} (run 24h-2023-shift: {2030: 0.3, 2040: 0.7}) | °C added to the weather year's temperature per horizon for heat demand, cooling, COPs and DH temperatures ([energy.md](energy.md)) |
| `co2_sequestration` | true | total CO2 sequestration cap = PatEx CO2 stored ([energy.md](energy.md)) |
| `plastics_eol_co2` | false | CO2 of plastics not burned for energy (false = PatEx convention) |
| `waste_to_energy` | false (true in config.patex.yaml) | PatEx's non-renewable waste-to-energy burned in waste CHPs as a must-burn ([industry.md](industry.md)) |
| `non_modelled_emissions` | false (true in config.patex.yaml) | CO2 of the 1990 baseline scope without a flow in the model (CRF 1.A.1.c, 1.B, 3.G/H) as fixed emissions, no capture ([energy.md](energy.md), audit #10) |
| `shipping_override` | enable false (true in config.patex.yaml) | fuel mix of international shipping from `shares` (IEA NZE 2023: ammonia, gas, methanol; oil the rest), PatEx energy kept ([transport.md](transport.md)) |
| `import_limits` | true | with `import_limits.enable`: import caps per fuel = PatEx imports of the modelled countries, except the fuels in `import_limits.uncapped_imports` (gas, oil, coal in `config.patex.yaml`); domestic caps of the PatEx countries from PatEx or, with `import_limits.patex_domestic: eurostat`, Eurostat × official projections ([energy.md](energy.md), "Fossil fuels without import caps") |
| `bioenergy` | `patex_imports` (`self_sufficient` in the `-bio` runs) | bio imports capped at PatEx's; `self_sufficient`: no bio imports, domestic supply ≤ min(PyPSA-Eur potential, PatEx production + imports); `pypsa_potentials`: no bio imports, PyPSA-Eur's potentials only ([energy.md](energy.md), "Bioenergy supply") |
| `unsustainable_bio_use` | `fixed` | with `bioenergy: self_sufficient` / `pypsa_potentials`: PyPSA-Eur's "unsustainable" (today's, phased-out) bioenergy used in full as upstream (`fixed`), or only an upper bound (`upper_bound`, runs before 2026-12-10) ([energy.md](energy.md), "Bioenergy supply") |
| `bio_phaseout_base_year` | null | Eurostat year of PyPSA-Eur's "unsustainable" (today's) bioenergy, GB scaled by DUKES; null = upstream (2019 with GB) ([energy.md](energy.md)) |
| `biogas_costs` | `technology_data` | `dea_v0015`: biogas feedstock = manure (ENSPRESO), plant and upgrading costs from the Danish Energy Agency catalogue v0015 (`data/biogas_costs_dea_v0015.csv`) ([energy.md](energy.md), "Biogas costs") |
| `phev_fleet_factor` | 0 | weight of a plug-in hybrid in the EV fleet (chargers, EV batteries) |

Run configs: `config/config.patex.yaml` (settings common to every PatEx run) plus overlays
in `config/patex/`: region and bundle (`levers2-nwe-bz.yaml`), CO2 cap and resolution
(`co2-cap-90-2040-24h.yaml`), then a run overlay (run name and run-specific settings, e.g.
`24h-2023-shift.yaml`). On the cluster only, Lemaitre4 since 2026-12-01 (`CLUSTER_NIC6.md`):
`pixi run snakemake --configfile config/config.patex.yaml config/patex/levers2-nwe-bz.yaml config/patex/co2-cap-90-2040-24h.yaml config/patex/24h-2023-shift.yaml`.

## Checks

- `scripts/co2_by_sector.py` (PatEx-PyPSA): CO2 to the atmosphere per country and sector
  of a solved network, bio credits on their consumers ([energy.md](energy.md)).
- `scripts/check_network_ledger.py` (PatEx-PyPSA): loads of a composed or solved network
  per carrier and country against the bundle (ratio 1 expected, known exceptions listed
  in the sector files).
- Rule `build_patex_report`: Sankey of every PatEx demand row from fuel to PyPSA-Eur input,
  with a reconciliation table (`results/<run>/patex_report/`).
