# Base-year run 2025 on existing capacities (`existing_only`)

User request (2026-11-23): a 2025 run with **existing capacities only** and **official
demand** (not PatEx), as a reference for today's system. Config:
`config/config.existing2025.yaml` (alone, without `config.patex.yaml`; `patex.enable`
stays false). Code: `scripts/_existing_only.py`, `scripts/_existing_only_config.py`.

## Demand

Upstream PyPSA-Eur, no PatEx: energy totals of `energy.energy_totals_year: 2023` (the
last year in its Eurostat / JRC-IDEES build; 2025 is not available), measured electricity
load and weather of 2023 (cutout `europe-2023-sarah3-era5`). Great Britain's load is
scaled to DUKES "Electricity available" 2023 (`existing_only.gb_load_dukes`, as
`patex.gb_load_dukes`): upstream's NESO National Demand excludes embedded generation.
Sector shares of the 2025 horizon are upstream's defaults (e.g. land transport, heat).

## Supply: what exists

- **Renewables**: `add_existing_baseyear` bins IRENA statistics by installation year;
  powerplantmatching's IRENASTAT ends in 2024. `existing_only.renewable_capacities_file`
  (`data/renewable_capacities_2025.csv`) replaces its 2024 and 2025 values with **IRENA,
  Renewable Energy Statistics 2026 (July 2026)**, end-of-year MW: PV = total − off-grid,
  onshore, offshore wind, 28 countries. Rooftop / ground split of existing PV: audit #6
  (`data/existing_rooftop_share.csv`).
- **Conventional plants, hydro, pumped storage**: powerplantmatching (data archive
  0.8.1), lifetimes as upstream; nuclear from `data/nuclear_fleet.csv` (official per
  reactor, `nuclear_fleet`, as in the PatEx runs).
- **Building and district heating**: upstream's existing heating stock
  (`build_existing_heating_distribution`).
- **Grid**: as built (`electricity.transmission_limit: v1.0`).

## Freeze (`existing_only.enable`, `freeze_to_existing` in `compose_network`)

Made non-extendable: generators on electricity buses (AC, low voltage) and heat buses
(not vents, not load shedding), storage units, battery and thermal stores, AC lines,
DC links, links with electricity or heat output (power plants, CHPs, heat pumps,
boilers, resistive heaters) and storage chargers. An extendable asset keeps the existing
vintage of the base year (`p_nom`, from `add_existing_baseyear`), else 0. Reversed twins
of lossy DC links get the forward capacity; the transmission volume constraint is
removed.

Kept optimised: fuel supply, SMR, Haber-Bosch, electrolysis, methanolisation and other
conversions, hydrogen and gas pipelines, the electricity distribution grid. PyPSA-Eur has
no data on existing capacities for these; freezing them at 0 would make today's ammonia,
hydrogen and fuel demand infeasible.

Load shedding (`solving.load_shedding`, upstream default cost) on every bus catches any
demand the frozen stock cannot serve; it is reported, not expected.

## CO2

No cap (`co2_budget` null). Price **74 EUR/t** on every tonne entering `co2 atmosphere`
(`existing_only.co2_price`; marginal cost −74 on the atmosphere store, so emitting costs
and removals earn): the 2025 annual average EUA price, ESMA Market Report "EU carbon
markets 2026" (ESMA50-481369926-34622, 9 July 2026): "The annual average price of EU
emission allowances (EUAs) was EUR 74 per tonne of CO2-equivalent emissions in 2025".
Upstream's `costs.emission_prices` only prices generators, not the sector network's
links, hence the store. The price applies to every sector (the EU ETS covers power,
industry, aviation and, from 2024, maritime; ETS2 starts later); `sector.dac: false`.

## Why

- **Official demand**: the run checks the model against today's system; PatEx's 2025
  is a scenario value (user, 2026-11-23).
- **Freeze scope**: power, grid and heating have official stock data; the others do not.
- **EU ETS price, no cap**: a dispatch run with fixed capacities reproduces today's
  merit order (coal vs gas) with the price actually paid; a cap could be infeasible.
