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
No vehicle-to-grid and no smart charging in 2025 (`sector.v2g: false`, `bev_dsm: false`;
user, 2026-11-24): upstream's defaults would give 82 GW of V2G.

## Supply: what exists

- **Renewables**: `add_existing_baseyear` bins IRENA statistics by installation year;
  powerplantmatching's IRENASTAT ends in 2024. `existing_only.renewable_capacities_file`
  (`data/renewable_capacities_2025.csv`) replaces its 2024 and 2025 values with **IRENA,
  Renewable Energy Statistics 2026 (July 2026)**, end-of-year MW: PV = total − off-grid,
  onshore, offshore wind, 28 countries. Rooftop / ground split of existing PV: audit #6
  (`data/existing_rooftop_share.csv`).
- **Conventional plants, hydro, pumped storage**: powerplantmatching (data archive
  0.8.1), lifetimes as upstream except gas units without closure year, retired at 37
  years (`existing_lifetime`, 2026-12-02, [energy.md](energy.md); runs 1-3 used 25);
  nuclear from `data/nuclear_fleet.csv` (official per
  reactor, `nuclear_fleet`, as in the PatEx runs).
- **Plant efficiencies** (`existing_only.plant_efficiencies`): upstream gives every
  existing coal, lignite, CCGT, OCGT and oil plant technology-data's single efficiency
  (lignite 0.33, coal 0.356). In a dispatch run that makes each fleet one price step:
  with these values lignite came out dearer than hard coal everywhere at 74 EUR/t (first
  solve, 2026-11-24). Each node and vintage now takes the capacity-weighted efficiency
  of its plants (powerplantmatching `Efficiency`, net; plants without one count at
  technology-data's value), `plant_efficiencies` in `scripts/_existing_only.py`.
- **Fuel prices 2025** (`costs.custom_cost_fn: data/custom_costs_existing2025.csv`,
  replacing technology-data's TYNDP 2024 projections for 2025):
  | Fuel | EUR/MWh_th | Source |
  |---|---|---|
  | Gas | 36.0 | European Commission DG ENER, Quarterly Report on European Gas Markets Q4 2025: 2025 average TTF day-ahead (World Bank Pink Sheet: 36.1) |
  | Hard coal | 12.47 | DG ENER, Quarterly Report on European Electricity Markets Q4 2025: 2025 spot CIF ARA 87 EUR/t, at 25.12 GJ/t (6000 kcal/kg NAR) |
  | Oil | 36.18 | World Bank Pink Sheet (annual, 6 January 2026): Brent 69.04 USD/bbl, ECB 2025 average 1.1300 USD/EUR, technology-data's conversion (0.564 bbl/MWh, +5 % heavy oil) |
  | Lignite | 6.70 / 8.60 / 11.34 / 14.83 | ENTSO-E ERAA 2025, Annex 1, Table 8 (ACER Decision 06/2026, Annex Ib): groups 1 (BG, CZ), 2 (DE, PL, SK, IE; the network price), 3 (SI, RO, HU), 4 (GR), 1.86 / 2.39 / 3.15 / 4.12 EUR2024/GJ, constant 2028–2035; no earlier year is published, so the 2028 value is used |

  Lignite has one EU supply bus: the other groups pay the difference on their plants'
  marginal cost (`existing_only.fuel_prices_by_country`, `add_fuel_price_by_country`).
- **Building and district heating**: upstream's existing heating stock
  (`build_existing_heating_distribution`; EC study "Mapping and analyses of the current
  and future heating/cooling fuel deployment", 2016, stock of 2012, EU28). It has no
  boilers or direct electric heaters for CH and NO: in the first solve their heat went
  unserved (33 TWh CH, 8 TWh NO). `existing_only.existing_heating_file`
  (`data/existing_heating_2025_ch_no.csv`, built by
  `scripts/build_existing_heating_ch_no.py`) replaces their rows: capacity per
  technology = m × peak × share, with
  - share = heat delivered per technology in buildings (district heat and solar
    thermal excluded), fuel use × technology-data boiler efficiencies:
    - CH: **BFE, Analyse des schweizerischen Energieverbrauchs 2000–2024 nach
      Verwendungszwecken (Prognos/TEP/Infras, October 2025)**, 2024, households by
      heating system (Tab. 20, 22) and all buildings (Tab. 45, 46); the rest of the
      buildings (services, industry buildings) has no split by system and takes the
      households' heat-pump ratio of ambient heat to electricity. Air / ground split:
      upstream's CH proportion;
    - NO: heat pumps 21.9 TWh heat from 9.5 TWh electricity in 2024 (**NVE estimate,
      Energifakta Norge "Varmeforsyning", Ministry of Energy, updated 16.09.2025**);
      direct electric heating = the run's electricity for space heating and hot water
      (`energy_totals.csv`) minus those 9.5 TWh; fuels from **SSB table 11561 (energy
      balance), 2023**, households and services; air / ground split from installed
      capacity in **NVE Rapport 60/2016**;
  - peak = the country's peak decentral heat load in the run (weather 2023);
  - m = 1.65, the median ratio of upstream's stock to that peak over the 26 countries
    the EC study covers (most lie between 1.2 and 2.1).

  Check: CH heat pumps 5.4 GW against 6.68 GW of installed heating power (BFE,
  Schweizerische Gesamtenergiestatistik 2024, Tab. 35).

  **Since `heating_stock` (all countries, 2026-11-24).** With the CH/NO rows alone,
  2.8 TWh of heat stayed unserved at peak hours (PL 1.0, CZ 0.4, SK 0.2 TWh, then
  IT, SE, LU, NL, IE...), almost all on rural buses, for two reasons: upstream splits
  the country stock between rural and urban decentral heat by the urban population
  share without removing the district-heated part of the towns (PL at peak: rural
  short by 7.3 GW, urban decentral 8.1 GW spare; NL 1.6 / 24.6 GW), and some 2012
  totals are below today's peak (CZ, SK, IE, LU). The 2012 mix is also out of date
  (JRC-IDEES, PL households: coal 5.4 → 3.1 million, heat pumps 0.15 → 0.96 million
  from 2012 to 2023), and upstream merges coal boilers into oil boilers.
  `heating_stock` (`scripts/_heating_stock.py`, in `add_existing_baseyear`) now
  sizes every residential / services rural and urban decentral heat bus at
  `peak_multiplier` (1.65, the m above) × its own peak heat load, split by its
  country's shares of useful heat (`data/heating_stock_shares_2023.csv`, built by
  `scripts/build_heating_stock_shares.py`):
  - EU27: **JRC-IDEES 2023 (v2023-1.00, JRC, CC BY 4.0)**, year 2023, thermal energy
    service of space and water heating, households (`RES_hh_tes`) + services
    (`SER_hh_tes`); district heat and solar excluded. Solids → coal boiler (efficiency
    = useful / final energy of solids, same sheets); LPG, diesel oil → oil boiler;
    natural gas (incl. gas heat pumps) → gas boiler; biomass → biomass boiler;
    geothermal → ground heat pump; advanced electric heating → heat pumps, split air /
    ground with the country's 2012 proportion (EC study; JRC-IDEES does not split);
    conventional electric heating and electric water heating → resistive heater;
  - CH, NO: the rows above, normalised; GB: EC study 2012, normalised.

  Heat pumps of urban decentral buses are air-sourced (upstream's sources); a
  country's ground heat pumps go to its rural buses. Solid-fuel boilers are coal
  boilers on the `EU coal` bus (coal CO2; decentral oil boiler costs and lifetime,
  technology-data has no coal boiler); `heating_stock.coal_boilers: false` merges
  them into oil as upstream. The capacity equals each technology's share of heat,
  i.e. the same full-load hours for all of them.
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
conversions, hydrogen and gas pipelines, the electricity distribution grid, the waste
CHPs (sized to the waste that must be burned, below). PyPSA-Eur has
no data on existing capacities for these; freezing them at 0 would make today's ammonia,
hydrogen and fuel demand infeasible.

Load shedding (`solving.load_shedding`, upstream default cost) on every bus catches any
demand the frozen stock cannot serve; it is reported, not expected.

## CO2: EU ETS price on the ETS sectors, no cap

No cap (`co2_budget` null): with fixed capacities the run is a dispatch, driven in 2025 by
the EU ETS price; the observed emissions are an outcome to compare with, not a
constraint (user, 2026-11-23, rather than a cap at 2025 emissions).

Price **74 EUR/t** (`existing_only.co2_price`): the 2025 annual average EUA price, ESMA
Market Report "EU carbon markets 2026" (ESMA50-481369926-34622, 9 July 2026): "The annual
average price of EU emission allowances (EUAs) was EUR 74 per tonne of CO2-equivalent
emissions in 2025". `add_co2_price` adds price × ETS share × CO2 per MWh (positive ports
to `co2 atmosphere`) to the marginal cost of every emitting link; removals earn nothing;
captured CO2 is not priced. Upstream's `costs.emission_prices` only prices generators.

ETS share per carrier (`existing_only.co2_price_shares`, longest prefix; 1 otherwise):

| Carriers | Share | Why |
|---|---|---|
| power plants, CHPs, district heating boilers, industry (combustion, process, steam crackers), refineries, SMR | 1 | EU ETS 1 |
| `residential`, `services`, `rural`, `urban decentral` (building heat), `land transport`, `agriculture` | 0 | not in the ETS in 2025 (ETS2 starts later) |
| `waste CHP`, `HVC to air` | 0 | municipal waste incineration excluded until 2028 |
| `kerosene for aviation` | 0.39 | ETS verified aviation CO2 2023 53.0 Mt (EASA, EU ETS page) / EU27 inventory 1.A.3.a + 1.D.1.a 2023 134.8 Mt (EU NID 2025, tables 3.57, 3.3): flights within the EEA and to CH / UK only |
| `shipping` | 0.45 | 70 % of 2025 emissions to surrender (Commission FAQ maritime ETS, 24 Nov 2025) × 64.7 % of the MRV CO2 in the ETS scope (2024: intra-EEA voyages and in port 29.4 % at 100 %, extra-EEA voyages 70.6 % at 50 %; Commission 7th MRV annual report, Council ST 8722/26 ADD 1, 29 April 2026) |

Approximations: industry counts as fully covered (small installations below 20 MW are
not); the bio share of the gas and oil pools is priced at combustion like fossil (the
ETS zero-rates sustainable biofuels; small in 2025); the aviation share uses 2023 on both
sides; the shipping scope share is the MRV boundary, applied to bunker sales.

## Plastics at end of life: waste burned for energy

Upstream sends the carbon of all plastics made in the year to the air (`HVC to air`);
the inventory counts only the fossil waste that is burned. As in the PatEx runs
(`patex.waste_to_energy`, audit #2), without PatEx: `existing_only.waste_to_energy_file`
(`data/waste_to_energy_2023.csv`, `scripts/build_existing_waste_to_energy.py`) sets
per country the non-renewable waste the waste CHPs must burn within the year and its
CO2; the rest of the naphtha carbon stays in products (no `HVC to air`). Waste CHPs keep
their capacity optimised (sized to that amount). 2023 (demand year), 28 countries:
138.6 TWh, 47.9 MtCO2.

- EU countries and NO: Eurostat energy balances, transformation input to electricity
  and heat (`TI_EHG_E`), industrial waste (W6100) at 143 t/TJ and non-renewable
  municipal waste (W6220) at 91.7 t/TJ (IPCC 2006 Guidelines, Vol. 2, Ch. 2, Table 2.2).
- GB: DESNZ DUKES 2024, Table 6.1, non-renewable waste, transformation input 2023
  1924.47 ktoe (22.4 TWh); CH: BFE, Schweizerische Statistik der erneuerbaren Energien,
  Ausgabe 2023 (18 Sept 2024), 50 % of the waste burned in KVA, 6428 GWh. Both at the
  municipal factor (composition not published).
- Renewable (biogenic) waste burned for energy is not modelled in this run.

## Validation

CO2 by sector, model (re-solve of 2026-11-24, fork `eea192e4`) against the 2024
inventory, the latest year published: **Eurostat `env_air_gge`** (EU UNFCCC submission,
updated 2 June 2026) for the 25 EU countries, CH and NO, and **DESNZ, Final UK greenhouse
gas emissions statistics 1990–2024** (5 February 2026, UNFCCC basis; international
bunkers from the UK basis). The EEA files (sdi.eea.europa.eu) could not be downloaded.

| Sector (CRF) | Model, Mt | Inventory 2024, Mt | |
|---|---|---|---|
| Public electricity and heat (1A1A) | 502 | 551 | −9 % |
| Refining (1A1B) + industry fuels (1A2) + processes (2) + SMR | 686 | 703 | −2 % |
| Road (1A3B) | 783 | 875 | −10 % |
| Aviation, domestic + international (1A3A, 1D1A) | 179 | 186 | −4 % |
| Navigation, domestic + international (1A3D, 1D1B) | 135 | 148 | −8 % |
| Buildings + agriculture (1A4) | 475 | 503 | −6 % |
| Total, with bio credits (−88) | 2673 | 2967 | −10 % |

- Power, 2025: the EU ETS power and heat emissions fell 1.7 % in 2025 (European
  Commission, report on the functioning of the carbon market in 2025, COM(2026)596, 9
  November 2026), UK ETS power rose 1.6 % (DESNZ, Functioning of the UK carbon market
  2025): about 543 Mt for these countries, the model 8 % below.
- The model's SMR is spread in the inventory over refining, industry and ammonia (2B1),
  and agricultural heat sits in the model's building heat: those sectors are compared
  together.
- Not modelled: other energy industries (1A1C), pipelines and other transport (1A3C/E),
  fugitive emissions (1B).
- Road is 10 % low with the 2023 energy totals (the bioliquid credit sits in the oil
  bus); buildings are 8 % high without agriculture.
- Load shedding: heat 2.8 TWh (PL, CZ, IT; the 2012 stock), nothing else.
- Coal / lignite: Germany still burns more hard coal than lignite (82 / 38 TWh), the
  reverse of 2025. The LP has no must-run, minimum load or start-up costs, and ERAA's
  lignite price is a full cost rather than the mines' short-run cost.

## Why

- **Official demand**: the run checks the model against today's system; PatEx's 2025
  is a scenario value (user, 2026-11-23).
- **Freeze scope**: power, grid and heating have official stock data; the others do not.
- **EU ETS price on its sectors, no cap**: a dispatch run with fixed capacities
  reproduces today's merit order with the price actually paid, where it was paid; a cap
  at the observed total would hit it by construction and its price would absorb every
  scope error.
