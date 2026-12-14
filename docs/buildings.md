# Buildings (residential and services)

## PatEx → bundle

Source variables: `bld_energy-demand[TWh]` (by building type, end use, carrier, incl.
ambient heat) and `bld_energy-demand-incl-district-heating[TWh]`, `bld_district-energy-demand[TWh]`;
heat network losses from `elc_energy-sankey-detailed[TWh]` (label `heat`).

| Bundle column (`patex_energy_totals_{h}.csv`) | PatEx rule |
|---|---|
| `total {residential,services} {space,water}` | incl-district-heating − ambient heat, end use heating / hotwater |
| `electricity {residential,services} {space,water}` | electricity of that end use |
| `electricity {residential,services}` | all building electricity |
| `total / electricity {residential,services} cooking` | cooking, all carriers / electricity |
| `{gas,oil,solid biomass,coal,hydrogen} cooking` | non-electric cooking per fuel, residential + services (fossil + bio + synthetic per fuel) |
| `total {residential,services} {space,water} efficiency` (`patex_parameters_{h}.csv`) | PatEx useful heat / the final heat above (audit #4): fuels × PatEx boiler efficiency, heat pumps electricity + ambient heat, solar thermal, direct electric × efficiency, district heat at 1 (`patex_pypsa.heat`) |
| `district heat share` (`patex_parameters_{h}.csv`) | district heat / Σ (final heat × PatEx efficiency) = share of the useful building heat, the base PyPSA-Eur applies it to |
| `district heating loss` (`patex_parameters_{h}.csv`) | heat `distribution-losses` / heat delivered (`fec` + `consumption-energy-branch`): PatEx's `network-losses[%]`; 0 without heat networks |

PatEx efficiencies and technology mix come from the dataset (`bld energy-efficiency`,
`bld technology-mix`, OTS/FTS: the export needs the levers of the PatEx run), averaged
over the building uses of each building type; the export stops if its final heat differs
from the bundle columns.

Ignored on purpose: non-electric space/water heating in `bld_energy-demand` (taken from
the incl-district-heating variable instead), non-electric appliances / cooling / others
(none in PatEx).

Boundary: **final energy incl. district heat, without ambient heat** — the Eurostat /
JRC-IDEES boundary of PyPSA-Eur's `energy_totals`. Heat pumps' ambient heat is not passed:
PyPSA-Eur models it through the COP.

## Bundle → PyPSA-Eur

| Step | Where | What |
|---|---|---|
| annual totals | `prepare_sector_network.main` | `pop_weighted_energy_totals` columns replaced per country (`override_country_totals`), nodal split of PyPSA-Eur kept |
| final → useful heat | `prepare_sector_network.main`, `build_heat_demand` | PatEx countries: PatEx's efficiencies of the horizon from the bundle replace `heating_efficiencies.csv` (`patex.heating_efficiencies`, `patex_heating_efficiencies`), so heat demand = PatEx's useful heat; fallback countries: PyPSA-Eur's (carrier mix of today) |
| hourly profile | `build_heat_demand` | PyPSA-Eur's degree-day profiles of the weather year; only the shape comes from the weather year |
| renovation | config | `sector.reduce_space_heat_exogenously: false`: PatEx demand already includes renovation |
| district heating | `build_district_heat_share.py` | country share of the horizon = PatEx's, spread over nodes like today's urban population; replaces today's share + `district_heating.progress` |
| electric heating in the load | `build_heat_demand` | PyPSA-Eur subtracts its own electric space/water heating (kept before the PatEx override: what the measured load holds) from the measured electricity load; the residual, the same in every horizon, is then rescaled (see [energy.md](energy.md), base load, audit #5) |
| district heating losses | `add_heat`, `add_patex_district_heating_losses` | `district_heating_loss` = 0 for the PatEx countries (`patex.district_heating`); load `urban central heat losses` on each `urban central heat` bus = PatEx rate × (building + low-temperature industry heat loads on the bus), hour by hour |
| existing heating stock | `add_existing_baseyear`, `scripts/_heating_stock.py` | first horizon, `heating_stock.enable`: each decentral heat bus gets 1.65 × its peak heat load (first horizon's demand) of existing heating, split by the country's 2023 mix (JRC-IDEES 2023; coal boilers kept); replaces upstream's 2012 stock split by population (see [existing_2025.md](existing_2025.md)) |
| heat-pump cap | `add_heat_pump_limits`, `solve_network.add_heat_pump_limit_constraints` (`scripts/_heat_pumps.py`) | `patex.heat_pump_cap`: per PatEx country, annual heat of all decentral heat pumps (rural, urban decentral; existing and new) ≤ bundle `heat pump heat` (PatEx heat-pump useful heat of the horizon), global constraint `heat pump limit <ct>` (type `heat_pump_limit`, dual in `mu`); district heating heat pumps and fallback countries not capped. With `patex.heat_pump_cap_source: trend` the level is instead `resources/heat_pump_trend.csv` (rule `build_heat_pump_trend`) share of the horizon × the network's annual decentral heat load (`decentral_heat_demand`), see Why |
| heat pumps follow demand | `solve_network.prepare_network`, `apply_heat_pump_profile` (`scripts/_heat_pumps.py`) | `patex.heat_pump_profile`: each decentral heat pump's heat output ≤ `p_nom` × (heat load of its bus / its peak) in every snapshot (`p_min_pu`, reversed link); applied at solve time, so to the brownfield stock too; all countries |
| resistive heat cap | `add_resistive_limits`, `solve_network.add_resistive_limit_constraints` (`scripts/_heat_pumps.py`), rule `build_heat_pump_trend` | `patex.resistive_heat_cap` (with method B): per PatEx country, annual electricity of the decentral resistive heaters (rural, urban decentral; existing and new) ≤ `resources/resistive_heating_today.csv` (2023 building space + water heating electricity − heat-pump electricity), global constraint `resistive heat limit <ct>` (type `resistive_heat_limit`); district heating and fallback countries not capped |
| heating electricity cap | `add_heat_electricity_limits`, `solve_network.add_heat_electricity_limit_constraints` (`scripts/_heat_pumps.py`) | `patex.heat_electricity_cap`: per PatEx country, annual electricity of all decentral heat pumps (`-p0` × 1/COP of each snapshot) and decentral resistive heaters (rural, urban decentral; existing and new) ≤ bundle `electricity {residential,services} {space,water}` (PatEx's heat-pump plus direct electric electricity of the horizon), global constraint `heat electricity limit <ct>` (type `heat_electricity_limit`, dual in `mu`); district heating and fallback countries not capped |
| non-electric cooking | `add_patex_cooking_loads` | per node and fuel a flat load (`gas / oil / coal / solid biomass for cooking` bus) fed from the fuel bus by a link with the fuel's CO2 (PatEx intensity; none for solid biomass), `H2 for cooking` on the H2 bus; split over nodes like PyPSA-Eur's cooking totals. Fallback countries: none (as upstream) |

Heat buses: residential and services heat goes to PyPSA-Eur's `rural heat`,
`urban decentral heat` and `urban central heat` buses; the network chooses the heating
technologies (heat pumps, boilers, district heating supply).

## Why

- **Space vs water heating.** The totals agree, the split does not: PatEx space + water
  matches JRC-IDEES (its calibration source); PyPSA-Eur is 2 % higher because it
  overwrites JRC-IDEES with Eurostat `nrg_d_hhq` (`update_residential_from_eurostat`), which
  puts 11.7 TWh in BE water heating against 8.9 in JRC-IDEES. Little impact: both go to
  the same heat buses, only the profile differs (flat for water, weather-dependent for
  space). Source of PatEx's split: open question Q10.
- **District heating losses.** PatEx `bld_district-energy-demand` is delivered heat
  (`dh = E × district-heating-share`); PatEx adds network losses in its supply module
  (`heat_demand = heat + heat × network-losses[%]`, per country, reported in
  `elc_energy-sankey-detailed`, heat → distribution-losses, buildings and industry
  together). PyPSA-Eur multiplies the building urban central heat demand by
  `1 + district_heating_loss` (15 %, EU-wide) and puts industry low-temperature heat on
  the same bus without loss (on the urban decentral heat bus where a node has no
  district heating, e.g. SE01: `add_industry` in `prepare_sector_network.py`). So the PatEx countries get PatEx's rate per country on all
  the heat the network delivers, industry included, as their own load (user's proposal,
  T19, 2026-11-06). The rate is applied to PyPSA-Eur's heat on the bus (useful heat for
  buildings), not PatEx's absolute losses, which sit on PatEx's final-energy base and
  include energy-branch heat PyPSA-Eur does not put on these buses. Fallback countries
  keep 15 %.
- **Useful heat and district heat share (audit #4, user, 2026-11-16).** PatEx computes
  useful heat per end use, splits off district heat (`district = useful ×
  district-heating-share`), converts the rest with `final = useful / energy-efficiency`
  per technology, then calibrates on statistics and switches fuels; it outputs final
  energy by carrier only, no useful heat. The bundle's heat columns are therefore final
  energy (decentralised) plus district heat (delivered heat). PyPSA-Eur converts them
  with today's carrier mix (`heating_efficiencies.csv`): (1) PatEx's mix and boiler
  efficiencies change over time, so the error grows with the horizon (heat demand too
  low in every PatEx country of the NW-Europe run, more in 2050 than in 2030); (2) heat-pump heat counted as electricity × today's efficiency
  instead of electricity + ambient heat; (3) the district heat share (district heat /
  final heat) applied to useful heat gave the urban central bus PatEx district heat ×
  efficiency (BE, IE, LU about 0.78). Now the link rebuilds PatEx's useful heat from the
  final energy by carrier and PatEx's efficiencies and technology mix (the alternative,
  an in-process PatEx run that keeps the final energy by technology, is exact but adds
  a PatEx run to the pipeline; user chose the carrier route) and passes
  `useful / final` per country as the heating efficiency, so the heat demand is PatEx's
  useful heat and the district heat share is a share of it.
  Carrier → technology: gaseous carriers and hydrogen at the gas boiler's efficiency,
  liquids at the oil boiler's (the fuel switch only renames the fuel), biomass and coal
  their own; ambient heat split between heat pumps and solar thermal by the technology
  mix (heat pumps only for space heating, solar thermal almost only for hot water);
  heat-pump electricity derived from its ambient heat (PatEx: 1/eff_el + 1/eff_amb = 1),
  the rest direct electric. Where PatEx's ambient heat implies more heat-pump
  electricity than it reports (its calibration treats the carriers separately; DE, DK,
  NL residential space heating), all the electricity is counted as heat pump and the
  heat-pump output is electricity + ambient heat: the energy PatEx reports is
  conserved. Efficiencies are averaged over the building uses of a type (they
  differ little within a type). Fallback countries keep PyPSA-Eur's efficiencies and the
  upstream convention for their district heat share (EU trend of PatEx's share on final
  energy). Heat-pump COP trajectory in PatEx: Q22.
- **Decentral heat pumps: cap and demand-following output (user, 2026-12-03, report
  comments).** The first EU28 runs had far more heat from heat pumps in 2030 than
  PatEx: decentral heat pumps ran at a ~63 % load factor (at `p_nom` a quarter of the
  hours), as base load on the aggregated node, with the existing boilers of
  `heating_stock` idle on the peaks. Two causes. (1) A brownfield stock in a linear
  model only removes capital cost; it does not keep the old boilers in use or slow the
  switch. In 2030 the CO2 cap did not bind, but the gas caps of `import_limits` did
  (shadow price ~50 EUR/MWh), and the model spent the capped gas on power plants and
  SMR rather than building heat. (2) Aggregation: a node's heat pumps can serve the
  base of the whole node's demand, while a real heat pump is sized on one building
  and follows that building's load (with or without a backup boiler). Hence (a)
  PatEx's heat-pump heat as an upper bound per country (PatEx sets the heating
  technology mix of buildings, the same mix from which the heat demand is rebuilt;
  `≤` so that the model can still use fewer heat pumps), and (b) the output ceiling
  `p_nom × L(t) / max L`: a heat pump capacity covers that share of the bus's buildings
  through the year, the rest is boilers or direct electric. The ceiling bounds, it does
  not fix the output: heat pumps can still run below it (heat storage, flexibility).
  Mean ceiling over the 2030 decentral heat pumps of the first EU28 run: 0.35 of
  `p_nom`. The cap value is the same reconstruction as the heat demand
  (`patex_pypsa.heat`: heat-pump electricity + ambient heat), so the two are
  consistent; PatEx's own `bld_useful-energy-demand` (Climact pickles) agrees with it
  where PatEx's ambient heat and electricity give its COP.
- **Heat-pump cap from the market trend (user, method B, 2026-12-07;
  `patex.heat_pump_cap_source: trend`).** Third way to set the heat-pump cap, instead of
  PatEx's heat-pump heat: the share of decentral building heat met by heat pumps
  follows a logistic diffusion curve, s(t) = 1 / (1 + (1/s0 − 1) e^(−r (t − 2024))),
  times the horizon's decentral heat demand (PatEx's useful heat in PatEx countries).
  - *Starting share s0 (2024).* Heat-pump heat = Eurostat `nrg_bal_c` ambient heat
    (`RA600`, edition of 2026-08-27), other sectors minus agriculture and fishing
    (`FC_OTH_E − FC_OTH_AF_E − FC_OTH_FISH_E`: households and services; SE and RO
    report it only as "not specified"), ÷ (1 − 1/SPF): RED II Annex VII counts ambient
    heat as usable heat × (1 − 1/SPF). SPF = `patex.heat_pump_trend_spf` (3.0, a typical
    mix value; the per-type, per-climate defaults of Commission Decision 2013/114/EU
    are not yet checked against it: s0 scales with 1/(1 − 1/SPF), +11 % at SPF 2.5). Divided by PyPSA-Eur's decentral useful heat of the base year
    (`energy_totals` space + water, residential + services × `heating_efficiencies` ×
    (1 − district heat share)).
  - *Rate r.* One EU rate: slope of logit(s) over 2012-2024, s = the EHPA 19-country
    heat-pump stock (EHPA Market Report 2025, executive summary, Fig. 3; all types)
    scaled to the 2024 heat share of the EHPA countries. Result 0.126 /a (stock growth
    12.4 %/a). Countries share the rate but not the stage: a country at 5 % grows
    almost exponentially, one at 50 % slows down. Per-country rates (Eurostat series
    2015-2024) were not used: they carry the subsidy cycles of 2021-2024 (IT
    Superbonus, PL boom, DE −48 % and CZ −64 % sales in 2024) forward 16 years, and
    country ambient-heat series have breaks (IT, GR from 2017; RO 2024 = 2023).
  - *Ceiling* = all decentral heat (not fitted: a ceiling fitted on the early part of
    an S-curve is unstable). At EU level the curve stays far below it by 2040; it
    flattens the Nordic countries.
  - *Use.* Replaces PatEx's cap (same constraint, other level); district heating heat
    pumps stay uncapped. The heating electricity cap below is tied to PatEx's mix:
    switch it off with this source.
  - *Resistive heaters* (`patex.resistive_heat_cap`, user, 2026-12-07). Without a cap
    they fill in once the heat-pump cap binds (see the heating electricity cap below).
    With method B their annual electricity per country is held at today's: the
    `energy_totals` electricity for building space and water heating of
    `energy_totals_year` (2023) minus the heat pumps' (Eurostat ambient heat of that
    year / (SPF − 1); 2024 where 2023 is missing), floored at 0
    (`resources/resistive_heating_today.csv`, rule `build_heat_pump_trend`). Same
    market-data logic as the heat-pump trend, no PatEx figure; flat to 2040 since
    direct electric heating is not a growing market. Global constraint `resistive
    heat limit <ct>` (type `resistive_heat_limit`) on existing and new decentral
    resistive heaters; district heating not capped. Not taken: PatEx's direct
    electric level (needs a COP to split PatEx's electricity and mixes the sources).
  - *Caveats.* EHPA counts units of all types, air-to-air and hot-water heat pumps
    included; the rate assumes the mix stays. Eurostat's ambient heat is mostly
    estimated by countries (stock × SPF × hours), and is very low in HR, LU, LV
    (s0 ≤ 2 %; HU 3 %), so the cap there stays far below PatEx's: judged
    under-reported (user, 2026-12-07), these countries can be listed in
    `patex.heat_pump_trend_floor_countries` (S2 runs: LV, HR, LU, HU), whose s0 is then
    at least the `heat_pump_trend_floor_quantile` (0.25) quantile of the other
    countries' s0 (0.100 with the 2024 data, CH, GB, NO included): as far along as the slower quarter of
    the EU, not the average. Data in `data/heat_pumps/`
    (README.txt: sources, dates; EHPA figures are copyrighted, not in the repository).
- **Heating electricity cap (user, option A, 2026-12-06).** With the heat-pump cap
  alone, the first EU28 runs with it (S2 / S2-enhanced, 2030-2040) used far more than
  PatEx's electricity for space and water heating in 2040 (figures in the private
  findings): once the cap bound in every
  country, the rest of the decentral heat went to resistive heaters (more heat than the
  heat pumps gave), with a large winter peak. Cause: the CO2 cap prices gas
  boilers out (it also holds international aviation and shipping, so it is tighter on
  buildings than PatEx's own path, which keeps gas and oil boilers in 2040), biomass is
  at its limit, and a resistive heater is the cheapest low-carbon option left. PatEx
  has direct electric heating too, but a much smaller share. The cap bounds PatEx's
  heating electricity per country (heat pumps + resistive), the other half of the
  building mix next to the heat-pump cap: the model chooses within PatEx's electricity,
  and the heat PatEx leaves on boilers stays on boilers (gas, biomass, solar thermal),
  so its CO2 is cut elsewhere. Options not taken: a cap on resistive heat alone (needs
  a COP to split PatEx's electricity), PatEx's full heating mix fixed (no freedom left,
  2040 may become infeasible), the heat-pump cap dropped after 2030 (departs from
  PatEx's heat pumps). The electricity is counted with the model's COP of each
  snapshot, PatEx's with its annual efficiencies, so a country whose
  model COP is lower than PatEx's reaches the electricity cap before the heat-pump cap.
- **Non-electric cooking.** PatEx's gas, oil, biomass, coal and hydrogen cooking had no
  load in PyPSA-Eur (upstream has none either: its `total ... cooking` columns are never
  used). Cooking is not heat (user): it gets its own loads per fuel, with combustion CO2
  like `gas for industry`, so the fuel burnt for cooking and its CO2 are in the model
  (T18, 2026-11-06). Flat profile: PyPSA-Eur has no hourly cooking profile, and the gas
  and oil buses have storage, so the shape barely matters.

## Checks and known gaps

- Heat-pump cap from the trend: `logs/build_heat_pump_trend.log` (rate, shares), log
  line `patex.heat_pump_cap: ... (market trend <h>)`.
- Resistive cap: log line `patex.resistive_heat_cap:` (values per country), duals
  `resistive heat limit <ct>`.
- Method B, first horizon: in the first myopic horizon `cluster_heat_buses` runs only in
  `add_existing_baseyear`, so when `prepare_sector_network` adds the trend cap the heat
  buses are still split by sector (`residential rural heat`, ...) and have no `country`:
  `decentral_heat_demand` matches the carrier suffix and maps through `location`. Check
  that the `patex.heat_pump_cap: ... (market trend <h>)` log line lists every PatEx
  country before solving.
- Method B, known gaps: the existing decentral heat pumps of the first horizon come from
  `heating_stock` (JRC-IDEES 2023 shares × 1.65 × peak load), not from the trend's 2024
  start; where that stock could give more heat than the 2030 cap (PT, BG, GR with the
  2024 data) part of it stays idle (minor: a few TWh; user, 2026-12-07). DK's resistive
  cap is 0 (Eurostat's heat-pump electricity exceeds its 2023 building heating
  electricity), so Danish decentral resistive heaters do not run.
- Heat-pump cap: log line `patex.heat_pump_cap:` (values per country), duals
  `heat pump limit <ct>` in `global_constraints.mu`; profile: log line
  `patex.heat_pump_profile:` (number of heat pumps, mean ceiling).
- Heating electricity cap: log line `patex.heat_electricity_cap:` (values per country),
  duals `heat electricity limit <ct>`; decentral heat-pump + resistive electricity per
  country ≤ the bundle's space and water heating electricity.
- Ledger: `building heat (useful)` per country = 1 (bundle final heat × PatEx
  efficiency; losses in their own load), `district heat` [TWh] = 1 (urban central
  building load vs PatEx district heat), `district heat share` = 1, `district heating
  loss [-]` = PatEx's rate, `cooking <fuel>` = 1.
- Electric cooking is in the base load. Electric cooling is its own load (`patex.cooling`, see [energy.md](energy.md)).
- **District heating trends (T17)** checked with Climact.
- Useful heat is rebuilt from final energy by carrier (no technology dimension in the
  run pickle): approximations listed above; an in-process PatEx run would make it exact.
- Existing boilers (`add_existing_baseyear`) keep PyPSA-Eur's per-carrier efficiencies
  (`gas residential space efficiency`, ...); only the `total ... efficiency` columns
  (heat demand) are PatEx's.
