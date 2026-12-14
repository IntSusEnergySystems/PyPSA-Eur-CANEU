# Reports: the "2025 statistics" column

User request (2026-12-02): the pypsa2html charts that compare horizons start with today's
system, from statistics, before the modelled horizons. pypsa2html (`can-climact` branch)
reads a long table in its `summary.csv` format through `model.reference` (`year`, `file`,
`label`) and draws that year first, shaded and labelled "statistics", with the sources
under the chart. Only the tables in the file get the column; costs, prices, dispatch and
the per-node self-sufficiency stay on the modelled horizons (the EU imports page has its
own, see below).

Build (PATEX_PyPSA, in the PyPSA-Eur pixi env with `PYTHONPATH=<pypsa2html>/src`):

    python ../PATEX2PYPSA/PATEX_PyPSA/scripts/build_statistics_2025.py \
        results/<run>/pypsa2html.yaml <existing-2025 pypsa2html.yaml> \
        resources/<run>/powerplants.csv data/statistics_2025 \
        results/<run>/statistics_2025.csv --check <ember_gap.csv>
    python ../PATEX2PYPSA/PATEX_PyPSA/scripts/pypsa2html_config.py . <run> \
        results/<run>/pypsa2html.yaml --reference results/<run>/statistics_2025.csv

Data: `data/statistics_2025/` (untracked; `README.txt` lists source, edition, date and
licence of each file).

## What each chart gets

| Chart (pypsa2html table) | 2025 value | Year of the data |
|---|---|---|
| Capacities, key-figures capacity panels (`capacity.power`, `network_capacity.power`) | existing fleet of the base-year network `existing-2025-eu28-bz-3h-2023` (rows of power generation only: PV, wind, hydro, nuclear, gas, coal, lignite, oil, CHP); gas re-dated from `powerplants.csv` with the 37-year closure age ([energy.md](energy.md), `existing_lifetime`) | end 2025 (IRENA 2026 for wind and PV) |
| Storage panels (`network_capacity.storage`, `capacity.storage`) | pumped hydro and reservoirs from the same network; batteries (`Grid-scale battery`, utility + home, MWh) from `data/existing_batteries/existing_batteries_2025.csv` ([energy.md](energy.md), "Existing batteries": SolarPower Europe, national statistics, rest of the EU by PV capacity) | end 2025 (AT end 2024) |
| Key-figures battery power (`network_capacity.power`, `battery power`, discharge on the AC side) | same file, power column | end 2025 |
| Electricity mix (`balance.electricity`) | Ember yearly electricity data, Europe file: generation by source, net imports | 2025 |
| Key-figures PV and wind panels: extrapolation lines (`trend.capacity`, MW/year) | least-squares slope of Ember's installed capacity (global file, `Capacity (GW)`, Solar and Wind) over 2021-2025, per country, summed into the groups | 2021-2025 |
| Final energy by sector and carrier (`indicator.fec_matrix`) | Eurostat `nrg_bal_c`; GB DUKES 2026 table 1.1; CH BFE Gesamtenergiestatistik 2025 table T17 | 2024 |
| Renewable share, key figures (`indicator.res_share`) | Eurostat `nrg_ind_ren` (SHARES): `REN` (row `overall`, share in gross final energy consumption) and `REN_ELC` (row `electricity`, RES-E), provisional; EU-27 value on the EU group, not averaged; GB and CH not in SHARES | 2025 |
| EU imports and self-sufficiency (`supply.region`, nodes EU and Europe; primary energy also NO) | GB DUKES 2026 tables 1.1 and 6.1, CH BFE Gesamtenergiestatistik (node Europe, split by partner with mirror statistics); electricity: Eurostat monthly `nrg_cb_pem` (net generation) and `nrg_cb_em` (imports, exports); natural gas: Eurostat monthly `nrg_cb_gasm` (indigenous production), `nrg_ti_gasm` / `nrg_te_gasm` (by partner); oil, coal, solid biomass, bioliquids, biogas: Eurostat `nrg_bal_c` (primary production, imports, exports), split by partner with `nrg_ti_*` / `nrg_te_*`; primary energy: `nrg_bal_c` TOTAL (EU countries, NO) | electricity and gas 2025; the others 2024 (no 2025 balance yet) |
| Phase-out of imported gas and oil (`supply.phaseout`, node EU) | gas: Eurostat monthly `nrg_ti_gasm` / `nrg_te_gasm` (net imports per supplier group) and `nrg_cb_gasm` (production); oil: Eurostat monthly `nrg_ti_oilm` / `nrg_te_oilm` (EU27 aggregate, all oil `O4000`, thousand tonnes) and `nrg_bal_c` 2024 (production, crude + NGL; security view: NO / GB surplus and export shares), in TWh at the 2024 energy content of EU oil imports (`nrg_bal_c` / `nrg_ti_oil`, 42.5 GJ/t); Norway / UK forecasts: `data/fossil_production_projections.csv` | 2025 |
| CO2 by sector (`indicator.ghg_sector`) | Eurostat `env_air_gge` (EEA inventories); GB the UK inventory (2026 submission) | 2024 |

Groups (EU, all countries) are sums of their countries, only where every member has the
table; batteries now have a value for every country (2026-12-02) and are summed like the
rest (EU = SPE's 77.3 GWh, Cyprus and Malta neglected). Bidding zones inside a country get
no battery value. `--batteries-only` swaps only the battery rows of an existing
`statistics_2025.csv`. `--res-share-only` does the same for the renewable-share rows.

**Why the existing-2025 network for capacities** (user, 2026-12-02): the bars then use the
same technology groups and ratings as the scenario columns, and show the fleet the first
horizon builds on. The gap to statistics is checked against Ember 2025 capacities
(country x group, `--check`; gaps above 5 % and 0.1 GW flagged).

**Check against Ember 2025** (GW, 28 countries, gas at 37 years):

| group | network | Ember 2025 | gap | countries > 5 % |
|---|---|---|---|---|
| Solar | 393.4 | 397.0 | -0.9 % | 4 |
| Wind | 280.7 | 281.9 | -0.4 % | 1 |
| Nuclear | 105.1 | 104.2 | +0.9 % | 3 |
| Coal and lignite | 94.6 | 90.1 | +5.0 % | 14 (DE +24 %, PL -25 %, IT -76 %) |
| Gas | 189.1 | 242.8 | -22.1 % | 22 |
| Hydro incl. pumped storage | 200.2 | 184.6 | +8.5 % | 21 |
| Bioenergy | 14.9 | 38.2 | -60.9 % | 22 |
| Other fossil (oil, waste) | 31.0 | 33.5 | -7.2 % | 24 |

Wind, solar and nuclear agree. Gas, bioenergy and oil fall short because
powerplantmatching misses units (even with no retirement it lists 225 GW of gas, 25 GW of
biomass); coal differs by country in both directions (not yet checked plant by plant);
Ember's hydro capacity seems to include pumped storage in some countries (AT) only.

**Deployment lines in the PV and wind panels** (user, 2026-12-07). Two straight lines
from the 2025 bar to 2040, each labelled with its rate in GW/year at its middle: the
average deployment needed to reach the modelled 2040 capacity (`(C2040 - C2025) / 15`,
dashed, rate above), and the recent deployment pace held constant (`C2025 + s (y-2025)`,
`s` from `trend.capacity`, dotted red, rate below). GW/year rather than a growth rate in
%: capacity targets and market statistics are stated in GW added per year, and the two
slopes then compare directly (a constant % rate would also back-load the additions, e.g.
EU PV 43 GW/yr in 2026 against 204 GW/yr in 2040 for the same 2040 capacity). Why 2021-2025 for `s`: over the countries with at least 0.5 GW, a linear fit on these five
years leaves the 2025 point on the line (median residual 0.005 years of slope, median
R² 0.97); fits starting 2015-2019 put 2025 0.3-1.8 years of slope above the line, i.e.
they understate today's pace (deployment accelerated after 2020). Bidding zones inside a
country get the needed-rate line only (Ember is national). `--trend-only` swaps only these
rows of an existing `statistics_2025.csv`.

**Ember reads as gross generation** (checked 2026-12-07 against Eurostat `nrg_cb_pem`,
net generation, monthly 2025, and Elia's 2025 review). Ember's total is above the
net figure in almost every country: EU-27 2797 vs 2667 TWh (+4.9 %), DE +11 %, BE
+8 % (72.1 vs 66.6 TWh; Elia about 66 TWh), EL +12 %, PL +7 %; PT, IT and NO slightly
below. In Belgium the gap is nuclear 24.1 vs 22.5 TWh (Elia 22.5), gas 15.0 vs 13.8 (Elia
12.6) and "other fossil" 5.2 TWh (blast-furnace and coke-oven gas, refinery gas: Eurostat
books 2.3 TWh under coal and 0.9 TWh as other). Net imports agree with Eurostat in every
country (BE 13.4 TWh; Elia 14). The model's generation is net output to the grid, so the
2025 bars sit some 5 % (up to 11 %) above a like-for-like comparison. The nuclear gap
(BE 7 %, FR and EU about 5 %) is the size of the plants' own consumption, hence "gross";
Ember's methodology note was not checked. **Decision** (Julien, 2026-12-07): keep
Ember (transparent, one source for every country), labelled as gross generation in the
chart note (`SRC_EMBER`).

## EU imports and self-sufficiency (`supply.region`)

User request (2026-12-09): the imports page of the report is built for the EU region only
(the PatEx region of the import caps; GB, NO and CH are modelled regions outside it), the
primary-energy block is gone, the domestic molecules are split per vector, and a column
of official statistics comes first. `build_statistics_2025.py` writes the rows for the
report's EU group (`supply_rows`; `--supply-only` swaps only these rows of an existing
`statistics_2025.csv`). Data: `data/statistics_2025/eurostat_trade/` and
`eurostat_monthly/` (`README.txt`: URLs, date, licence).

- **Region**: the run's EU countries (25: EU-27 without CY and MT), summed country by
  country, not Eurostat's EU27_2020 aggregate. Trade with CY and MT therefore counts as
  trade with non-modelled countries.
- **Partners**: imports and exports of each country are split into the run's other
  countries (GB = Eurostat `UK`, NO, CH: "modelled regions"), the other countries of the
  region (internal, dropped) and the rest ("outside the model": `TOTAL` minus the two
  others, so the residual partner codes such as `EUR_OTH` or `NSP` count as outside).
- **Why monthly 2025 for gas and electricity**: the complete 2025 balance (`nrg_bal_c`) is
  not out yet (all its 2025 cells are `:` on 2026-12-09); the monthly gas tables carry
  the partner, so gas is fully 2025. Gas is in TJ GCV there: x 0.9 to NCV, the
  convention of `nrg_bal_c` and of the model (LHV). Electricity: net generation
  (`nrg_cb_pem`, the model's definition, rather than Ember's gross figure), imports and
  exports 2025 (`nrg_cb_em`) split with the 2024 partner shares of `nrg_ti_eh` /
  `nrg_te_eh` (no monthly partner table: `nrg_ti_em` does not exist).
- **Oil, coal, bio (2024)**: energy from `nrg_bal_c` (GWh NCV), partner shares from the
  tonnes of the annual partner tables (`nrg_ti_oil` / `nrg_te_oil` siec `O4000XBIO`,
  `nrg_ti_sff` `C0000X0350-0370`, `nrg_ti_bio` `R5111` for solid biomass, `R5210P`,
  `R5220P`, `R5230P`, `R5290` for bioliquids). The monthly oil partner tables could not be
  downloaded (HTTP 413) and there is no monthly coal partner table (404). Vectors as in the
  model: oil = crude, NGL and products without blended biofuels; coal = solid fossil
  fuels incl. lignite; solid biomass = `R5110-5150_W6000RI`.
- **Biogas**: production only (`R5300`); no partner statistic, hardly traded.
  **Electrolytic H2**: no official statistic (shown as nothing).
- **Whole modelled area (node `Europe`)** (user, 2026-12-10): the same rows for every
  country of the run (EU + GB, NO, CH; no modelled region outside it), drawn next to the
  EU region in the chart and the summary table (`supply_regions: [EU, Europe]`). GB
  (Eurostat stopped its balances in 2020) and CH (not in `nrg_bal_c`) come from their
  national balances: GB DESNZ DUKES 2026 tables 1.1 (oil = primary oils + petroleum
  products, coal = coal + manufactured fuels; 2024; gas and electricity 2025; ktoe GCV,
  x 0.95, gas x 0.9) and 6.1 (2024: solid biomass = wood, waste wood, plant and animal
  biomass; biogas = anaerobic digestion, sewage and landfill gas; bioliquids = liquid
  biofuels; renewable and non-renewable waste left out, as municipal waste); CH BFE
  Gesamtenergiestatistik (`ogd115_gest_bilanz`: oil = crude + products, gas, coal, solid
  biomass = wood; bioliquids = imports and exports of "other renewables", whose production
  is mostly ambient and solar heat; Swiss biogas therefore missing, about 1 TWh).
  Electricity generation: DUKES thermal output + wind, solar, hydro; BFE output of hydro,
  nuclear, thermal and other renewable plants (both gross, unlike Eurostat's net figure:
  a few % of these two countries). **Partners (mirror statistics)**: the two countries
  report no partner table to Eurostat, so their trade with the region is what the
  reporting countries declare with partner `UK` / `CH` (energy of the reporter's flow x
  the partner's share in its partner table; gas: monthly TJ GCV); the rest of their
  national total is trade with the world. Electricity: every GB and CH interconnector
  links a modelled country (the mirror misses some flows, e.g. Germany reports no trade
  with CH), so none of their electricity trade counts as outside the model.
- **Oil (and coal) from modelled regions: their surplus, in the statistics and in the
  model (security view)** (user, 2026-12-10). The model has one EU-wide oil market and
  yearly net quantities: a modelled country outside the region covers its own use first
  (own production, then its own world imports, the tie-break) and only its surplus flows
  into the region. *Model*: the physical net annual flow of each outside country into the
  pool (`SupplyBalance.pool_net`); for oil limited to f × (production cap - own fossil
  use), f = the share of the country's oil exports going to the EU (`export_share_basis:
  surplus`, `docs/energy.md`). *Statistics* (`_market_rule`): imports from modelled
  regions = sum over the modelled countries outside the region of surplus (net exports of
  oil / coal with every partner, 2024, 0 for a net importer; national balances for GB
  and CH) × the share of its exports going to the region (`export_share_to`, 2024: own
  `nrg_te_*` declarations for NO, mirror for GB and CH); the rest of the region's net
  imports comes from outside the model; exports to modelled and non-modelled countries
  are netted out. EU 2024: NO 1031 × 0.712 = 734 TWh, GB and CH net importers: 0; world
  4928. A net importer that ships crude to the EU (GB) supplies nothing: that crude is
  replaced by its own world imports, so the EU depends on the world market. Crude by
  country of origin (the IEA / Eurostat recording of crude) was tried the same day and
  dropped: it counts who sells a barrel, not who frees it, and needed relabelling the
  model's flows. Totals and self-sufficiency are unchanged. The summary table shows this
  as an info icon (bullets) on the oil and coal lines of the inflow from modelled regions
  (`_market_rule_info`, when the statistics source says "market rule"; user 2026-12-11,
  as the capture lines of the key figures). Gas needs no
  such rule: Eurostat's gas partners are mostly the border crossed (2025: the EU
  "imports" 84 TWh from CH, transit DE -> CH -> IT; DK 91 TWh from NO, Baltic Pipe to
  PL), as the model's gross pipeline inflow; electricity: physical border flows in both.
- **Exports to non-modelled countries**: the model has no exports to the rest of the
  world, the statistics do (oil products, re-exported LNG, gas to the Energy Community).
  They get their own row (statistics only) and are deducted in the statistics'
  self-sufficiency, so that it is the usual domestic / (domestic + imports - exports).

**Self-sufficiency per energy carrier: EU and the whole modelled region** (section
title and content: user, 2026-12-09, revised 2026-12-11; pypsa2html
`SELF_SUFFICIENCY_LINES` / `SELF_SUFFICIENCY_GROUPS`): one chart, one line per carrier
and region, for the regions of `features.self_sufficiency_regions`: the EU and all
modelled countries together (no single country). The section "EU imports per energy
vector and import caps" shows the EU only (`supply_regions: [EU]`, user 2026-12-11). One colour per carrier, the same for both
regions, from the report's palette; EU solid lines, the whole region dashed.
Carriers: fossil gas, fossil oil, fossil fuels (gas + oil; coal left out), hydrogen
(domestic: electrolysis; H2 from methane reforming is a transformation of gas), ammonia
(domestic: Haber-Bosch output; trade: NH3), green molecules = hydrogen + ammonia
(domestic: electrolytic H2, the ammonia made from it not counted again; trade: H2 and
NH3) and primary energy. Gas and oil cross the regions' borders mixed: the flows are
split fossil / green by the exporting region's yearly supply mix, as the "of which green"
rows. Imports of gas and oil from outside the model are fossil (the green imports have
their own vectors).

*Primary energy*: production / (production + net imports) over every vector, electricity
included: the counterpart of Eurostat's energy dependence, net imports / gross available
energy (metadata `sdg_07_50`, updated 2026-02-24), without stock changes. Production as
Eurostat's balances count it: wind, solar, hydro, biomass, domestic fossil fuels,
nuclear heat (reactor heat input) and ambient heat of heat pumps (heat output -
electricity input; product RA600 of `nrg_bal_c`, in its primary production). The fuels
of international bunkers stay in the supply (the model's demand includes them). Statistics
point: `nrg_bal_c` 2024, TOTAL (PPRD, IMP, EXP) summed over the region's countries (EU 25
countries: 42.5 %, i.e. a dependence of 57.5 %, Eurostat's EU figure being 57 %; NO
771 %); none for GB and CH (not in `nrg_bal_c`) nor for the whole modelled area.

*Final energy*: no official body (Eurostat, IEA, European Commission, EEA, JRC, UN)
defines self-sufficiency on final energy consumption (checked 2026-12-11; the renewable
share in gross final consumption is a renewable share, not a self-sufficiency), so the
chart has no such line.

Statistics points of the fuel lines: gas, oil and fossil fuels from the per-vector rows
(EU and the whole modelled area); none for hydrogen and ammonia (no official statistic of
them as energy carriers).

The statistics year is the first point of each line of the chart (no separate marker),
under the grey "statistics" band of the key-figures charts (user, 2026-12-10).

**Direct electrification rate by sector** (key-figures page, user 2026-12-10; pypsa2html
`indicators.electrification_rate`): electricity, EV charging included, over the sector's
final energy without ambient heat (Eurostat's final energy has none: a heat pump counts
by its electricity). Lines: buildings (residential and tertiary), transport (road and
rail), industry (energy uses), agriculture, international aviation and shipping, all
sectors; non-energy uses (feedstocks) left out. Statistics year from the final-energy
matrix `indicator.fec_matrix` of the statistics file.

First values (25 countries): net generation 2659 TWh (2025); natural gas 301 TWh produced,
3301 TWh imported of which 1096 TWh from NO / GB (2025); oil 7139 TWh imported (2024);
molecules self-sufficiency about 24 %.

## Phasing out imported gas and oil (`supply.phaseout`)

User request 2026-12-14: first section of the Supply page ("Imports and
self-sufficiency"), pypsa2html `charts/phaseout.py`; three stacked-area charts for the
EU supply region: fossil gas, oil (crude and products), and oil from the security point
of view.

- **Areas**: 2025 **net imports per supplier group** (imports from the group's countries
  minus the region's exports to them; a group with net exports in total is set to 0),
  stacked top to bottom Russia, United States, Middle East, North Africa, Caspian (gas
  only; oil: in "other"), other countries, Norway, United Kingdom, then domestic
  production. Netting per group makes the 2025 stack equal the 2025 demand (user,
  2026-12-14; a first version netted per partner and dropped the net-export partners:
  stack above demand by the exports to Ukraine, Switzerland, Moldova, Gibraltar
  bunkers...). Held at the 2025 level in every horizon, except Norway and the UK
  (production forecast relative to 2025, `trajectory <group>|<year>` rows, linear in
  between) and domestic production: **what the run produces** in the region (user,
  2026-12-14; a first version drew the run's `domestic_limit` caps, i.e. the official
  forecasts, which the model does not fully use).
- **Security view** (oil, third chart; the market rule of the `supply.region` oil rows,
  `_market_rule`): Norway and the UK supply only their surplus (net exports, 2024
  balance) x the share of their exports going to the region (2024): Norway 734 TWh, the
  UK 0 (net importer); the rest of the net imports is split over the other groups in
  their 2025 proportions. Horizons: share x max(0, production(year) - own use 2024),
  production on the official forecast (`oil security|<group>|<year>` rows).
- **Groups** (`build_statistics_2025.PHASEOUT_GROUPS`): Russia RU, BY; Middle East = Gulf
  states, IQ, IR and the Levant (incl. Eurostat's `ASI_NME_OTH`); North Africa DZ, LY, EG,
  TN, MA; Caspian AZ, KZ, TM, GE. Gas only, transit partners booked to the origin: RS to
  Russia (Hungary reports its TurkStream gas from Serbia), TR as reported by Bulgaria to
  Russia (TurkStream), TR as reported by Greece to the Caspian (Kipoi: TANAP, Azerbaijani
  gas, 115 TWh in 2025), AL to the Caspian (TAP; Greece's exports to Albania net it out);
  TN is Algerian gas (TransMed). Everything else is "other countries", incl. not
  specified (`NSP`, 189 TWh of gas: France publishes no origin, so its Russian and US LNG
  are there). Aggregate partner codes (`EU27_2020`, ...) are excluded.
- **Black line**: 2025 = production + net imports (stock changes left out); horizons =
  the run's fossil supply of the region (`gas` / `oil` groups of
  `SupplyBalance.self_sufficiency`: domestic + imports - exports, green fuels not
  counted).
- **Domestic oil 2025** = Eurostat 2024 primary production of crude + NGL (`PPRD
  O4000XBIO`, 209 TWh), as the `supply.region` rows and the basis of the caps: NGL count
  as oil in Eurostat and in the NSTA / Sodir / ENS forecasts. The monthly `nrg_cb_oilm`
  has crude only (185 TWh in 2025), which made a first version rise to the 2030 cap.
- **Why the model's production stays below the caps** (2030, run -ens-oil: gas 243 of
  360 TWh): domestic gas was only 0.2 EUR/MWh (tie-break) cheaper than imports, which
  are uncapped at every node, and crossing a border costs more (pipeline compression
  electricity, e.g. RO -> BG 0.004 MWh_el/MWh x ~83 EUR/MWh = 0.33 EUR/MWh): fields
  produced their own country's use only (RO 57 of 136, DK 30 of 48). Since fork
  `1a64f059` the EU fields get a 1 EUR/MWh netback (`docs/energy.md` "Domestic gas
  netback"). HU (156 MW of fields for a 16.8 TWh cap) and HR (no field) cannot produce
  more: data gaps.
- **Limits**: the monthly oil trade is stored for the EU27 only (the full dataset is
  above the API's size limit), used for the 25-country region (CY and MT under 1 % of EU
  oil imports). Origins are Eurostat's partner (country of origin for crude, of
  consignment for some products and LNG cargoes). Re-run:
  `build_statistics_2025.py ... --phaseout-only`.

First values (25 countries, 2025, TWh): gas: domestic 301; net imports Norway 893, North
Africa 529, United States 512, other 322, Russia 269, Caspian 122, Middle East 115, UK
111; demand 3174. Oil: domestic 209; net imports other 1791, Middle East 968, United
States 771, Norway 766, North Africa 677, UK 248, Russia 138; demand 5568. Security view:
Norway 734, UK 0, other 1907, Middle East 1030, United States 821, North Africa 721,
Russia 147.

## Mappings

**Electricity generation** (Ember source → carrier read by the mix): Solar → solar,
Onshore / Offshore wind → onwind / offwind-ac, Hydro → hydro, Nuclear, Bioenergy → biomass, Gas → CCGT, Hard coal → coal, Lignite → lignite,
Other fossil (oil, non-renewable waste) and Other renewables (geothermal, marine) → "Other";
net imports → the import slice.

**Final energy** (TWh, net calorific values). Sectors as in PyPSA-Eur: aviation and
shipping = domestic + international bunkers (the model's kerosene for aviation and
shipping cover both); rail separate; road electricity = EVs (`bev_fe`, the model's EV
charging).

| Eurostat `nrg_bal` | sector |
|---|---|
| FC_IND_E | industry |
| FC_TRA_ROAD_E, FC_TRA_PIPE_E, FC_TRA_NSP_E | domestic transport |
| FC_TRA_RAIL_E | rail |
| FC_TRA_DAVI_E + INTAVI | aviation |
| FC_TRA_DNAVI_E + INTMARB | maritime |
| FC_OTH_HH_E, FC_OTH_CP_E, FC_OTH_NSP_E | residential and tertiary |
| FC_OTH_AF_E, FC_OTH_FISH_E | agriculture |
| FC_NE | non-energy |

| Eurostat `siec` | carrier |
|---|---|
| E7000 | electricity (road: EV) |
| H8000 | network heat |
| G3000, R5300 (biogases) | network gas |
| O4000XBIO, R5210P/B, R5220P/B, R5230P/B, R5290 (liquid biofuels) | liquid fuels |
| C0000X0350-0370, C0350-0370, P1000, S2000 | coal |
| R5110-5150_W6000RI, R5160, W6100_6220, W6210 | solid biomass and waste |
| RA410 | solar thermal |
| RA600, RA200 | ambient heat (heat pumps, geothermal) |

The mapped carriers cover Eurostat's TOTAL of each balance within 0.5 TWh per country.
GB (DUKES 1.1, ktoe, gross calorific values): net = 0.95 x gross for coal, manufactured
fuels, petroleum products and bioenergy, 0.90 for natural gas (DUKES Annex A: net values
about 5 % below gross for solid and liquid fuels, 10 % for gases); "Air" contains
international aviation (13.5 Mtoe in 2024, far above domestic flights); marine bunkers
from the supply block; bioenergy in transport = liquid biofuels; bioenergy elsewhere
(includes heat pumps and solar heat, DUKES note 3) = solid biomass. CH (BFE T17, TJ):
households and services → residential and tertiary; "statistische Differenz inkl.
Landwirtschaft" → agriculture; jet fuel sales (incl. international flights) → aviation;
rail and road electricity split; "übrige erneuerbare" → ambient heat in buildings and
industry (mostly heat pumps), liquid fuels in transport; no non-energy use in the BFE
final consumption.

**CO2 by sector** (Mt, CO2 only): power and heat CRF 1.A.1.a; other energy industries
1.A.1.b + 1.A.1.c + fugitive 1.B; industry fuels 1.A.2; land transport 1.A.3.b + c + e;
aviation 1.A.3.a + bunkers 1.D.1.a; maritime 1.A.3.d + 1.D.1.b; residential and
tertiary 1.A.4.a + b + 1.A.5; agriculture 1.A.4.c; industrial processes 2. Not shown:
CRF 3, 4 (LULUCF), 5, and the biogenic CO2 flows of the model (`bmc_ghg`), which have no
inventory counterpart. Note: the model books refinery fuel under industry, the inventory
under 1.A.1.b.

## Transmission network costs (existing grid at its tariff cost)

User request (2026-12-03, report comments, "transmission network cost"): the existing
grid should not sit in the costs at its replacement value at every horizon. PyPSA-Eur's
myopic chain keeps the existing lines as a lower bound (`s_nom_min` = previous
`s_nom_opt`) and charges the annuity of the whole capacity at every horizon, without
vintage; it has no grid inside a node. The costs page (pypsa2html section "Transmission
network costs", tariff view, pypsa2html D23 and D29) therefore shows, per node:

| Line | Value | Source |
|---|---|---|
| Existing grid (L1+L3, counted) | (infrastructure + system services) of the TSO part of the unit transmission tariff 2025, EUR/MWh × national final electricity consumption 2024 × the node's share of the country's load; constant over the horizons (2025 level, real) | ENTSO-E, *Overview of Transmission Tariffs in Europe: Synthesis 2025*, Chart 7.6 (landing page dated 2026-10-08); Eurostat `nrg_bal_c` 2024 (GB DUKES 2026, CH BFE 2025), rows `elc_fe` and `bev_fe` of the 2025 statistics; share: PyPSA-Eur baseline load (carrier `electricity`) of each horizon's network, only for countries in bidding zones |
| New lines and interconnections (L2, counted) | capacity added since the first horizon, at model annuity, 50/50 per branch (study-wide: every branch in full) | solved networks |
| Memo, not added | model annuity of the existing branches | solved networks |

**Why this method.** It is the EU28 equivalent of pypsa-wal's tariff view (Elia's allowed
revenue × the Walloon offtake share, review of 2026-09-28): what the existing regulated
grid costs its users, the whole grid inside the country and its interconnectors, at one
source for every country. The unit transmission tariff (UTT) sums the charges on
generation and load per MWh, so UTT × consumption approximates what the TSO recovers.
Losses, the third TSO component, are energy already paid in the model's generation
costs (as in pypsa2html's counted layers). System services are kept in the counted line
(Julien, 2026-12-03), as in pypsa-wal's L1+L3: users pay them with the grid, and the
model has no reserves or redispatch to cost them otherwise.

**Limits** (read before quoting a country):

- *Lower bound.* The UTT is that of a base-case user: 400–330 kV, 40 MW, 5000 h.
  Lower-voltage offtake usually pays more. Belgium: 10.9 EUR/MWh × 76.9 TWh = 0.84 bn€,
  against Elia's allowed revenue of 1.55 bn€ for 2025 (CREG decision (B)658E/85; pypsa-wal
  review). The 81 TWh Elia load against the final consumption explains little of the gap.
- *Tariffs, not costs.* ENTSO-E warns that tariffs are net of congestion income, public
  grants and connection charges. Sweden: 1.16 EUR/MWh in 2024 and 2025, against
  18.5 (2022) and 13.3 (2023) in constant 2025 €, with infrastructure at 0.00 EUR/MWh.
  Appendix 1 gives no reason. The Swedish line (0.11 bn€) is far below the model's
  valuation of the existing branches (1.45 bn€). Germany's system services
  (16.1 EUR/MWh) are mostly redispatch.
- *Northern Ireland* (node `GBNIAC`) takes the GB tariff (ENTSO-E gives NI separately,
  52.7 EUR/MWh of TSO components).

Build (PyPSA-Eur pixi env; the statistics file first, see above):

    python ../PATEX2PYPSA/PATEX_PyPSA/scripts/build_network_costs.py . <run>
        # -> results/<run>/csvs/network_costs_calibrated.csv
        #    (node, network, view, layer, item, year, value)

`pypsa2html_config.py` sets `features.network_costs: {file:
csvs/network_costs_calibrated.csv, tariff_area: national}`. Data:
`data/transmission_tariffs/` (`README.txt`; `tso_components_2025.csv` is transcribed
from Chart 7.6 and checked against the Chart 7.7 totals).

## Open

- Batteries: 13 EU countries carry a proxy value (rest of SPE's EU total by PV capacity),
  AT only its home storage of end 2024. Power: DE 12.9 GW against ~16 GW gross in the
  Marktstammdatenregister (home batteries rated at 2.0 h on usable energy). Replace as
  official 2025 statistics appear ([energy.md](energy.md), "Existing batteries").
- Year mix: generation 2025 (Ember), final energy and CO2 2024 (latest official year);
  the column is labelled 2025.
- Transmission costs: Sweden's tariff (congestion income?) and the base-case lower bound
  (Belgium −46 % against Elia's revenue); a per-country check against TSO allowed
  revenues (regulators' decisions) would replace the UTT where it is published.
