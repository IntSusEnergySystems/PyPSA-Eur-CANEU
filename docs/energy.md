# Energy system: electricity load, CO2, supply

## Residual electricity load (`patex.base_load`)

Bundle column `electricity base load` = building electricity − electric space and water
heating − electric space cooling: appliances, lighting, electric cooking. Electric
cooling is in the bundle columns `electricity {residential,services} space cooling`,
its own load (below). Rail, aviation
and shipping electricity have their own loads ([transport.md](transport.md)), added
after the rescaling below with the shape of this load.

PyPSA-Eur's electricity load is the measured load of the weather year, from which it
removes the electric heating and industry electricity that this load holds: PyPSA-Eur's
own electric space and water heating (`build_heat_demand`; space heating of the weather
year from the heating-degree-day regression of `build_heat_totals`, water heating of
`energy_totals_year`) and today's industry electricity (`current electricity`); with
`patex.cooling`, also today's electric cooling (below). The residual is therefore the
same in every horizon. Hours where it is negative are set to 0 (below). At the end of
`prepare_sector_network.main`, the remaining `electricity` loads of each PatEx country are
scaled (hourly shape kept) so that their annual sum equals `electricity base load`
(+ both cooling columns with `patex.cooling: false`). Heating, cooling, industry, EVs,
agriculture stay explicit components. The log gives per country the residual before
rescaling (TWh, Jan/Aug ratio, minimum) and the snapshots set to 0.

**Why upstream's electric heating, not PatEx's (audit #5, user, 2026-11-16).** Until then
the PatEx override of `pop_weighted_energy_totals` came before `add_heat`, so
`build_heat_demand` subtracted the horizon's PatEx electric heating from a load that
holds the weather year's. The residual then changed with the horizon: what PatEx's
electric heating does not cover stayed in it as a winter-heavy base load (counted twice
with PatEx's own heating), and where PatEx's exceeds today's it was taken out twice
(NO 2030/2040: negative residual in winter hours). Now `main()` keeps PyPSA-Eur's
`electricity {residential,services} {space,water}` before the override and passes them to
`build_heat_demand` for the subtraction only; the heat demand stays PatEx's. Same logic
as industry, which already subtracts today's `current electricity`. Residual before
rescaling now (PyPSA-Eur data only, hourly, 2013, before cooling): e.g. FR 255 TWh,
Jan/Aug 1.11; NO 53.7 TWh, Jan/Aug 1.06; the same in all horizons.

**Negative hours set to 0 (user, 2026-11-16).** IE: in 8 hours of the March 2013 cold
spell the electric heating PyPSA-Eur subtracts exceeds the measured load (minimum
−0.16 GW). No bug: JRC-IDEES gives IE a large electric heating (services conventional
electric space heating 4.0 TWh in 2013, 43 % of services space heat; all electric
heating 30 % of IE's measured load, FR 28 %, DE 6 %), and it is subtracted with the
generic heat-demand profile (daily heating degree days × a morning-peaking intraday
profile), while much of it is night storage heating that the measured load already puts
at night. A negative base load has no meaning, so these hours are set to 0 before the
rescaling (which restores the annual total); the log reports the snapshots and energy.

**Great Britain's measured load (`patex.gb_load_dukes`, user, 2026-11-16).** Upstream
takes GB's load from NESO's National Demand (`ND`, ENTSO-E has no GB data after 2021).
ND is transmission-level demand: it excludes embedded (distribution-connected) wind
and solar, whose growth makes it fall about twice as fast as UK demand (2013 → 2023:
305.6 → 228.2 TWh, −25 %; DUKES "Electricity available", UK consumption + losses: 350.9 →
304.1 TWh, −13 %). GB is a fallback country, so its base load is its measured residual ×
the EU trend: the bias went straight into GB's demand (2023 residual 105.5 TWh vs 180.5
with 2013 weather). With `gb_load_dukes`, `build_electricity_demand` scales GB's load of
each weather year to DUKES 5.1.2 "Electricity available" (`data/dukes_electricity_available.csv`,
DUKES 2026 edition, Accredited Official Statistics, DESNZ); PyPSA-Eur's GB includes
Northern Ireland, as DUKES' UK. The hourly shape stays NESO's, so summer middays keep
the embedded-solar dip (a limit; NESO's embedded wind and solar series would correct the
shape too).

### Electric cooling (`patex.cooling`, audit #5b, user, 2026-11-16)

PyPSA-Eur has no cooling demand: today's cooling is only inside the measured load.
PatEx's electric space cooling grows much faster than the rest of the base load (most
of its growth by 2050 in DE, FR, BE, NL), so spreading it with the base load's shape (one
factor) would put too little demand in summer. With `patex.cooling: true`, residential
and services cooling (bundle `electricity {residential,services} space cooling`) are
loads of their own:

- **Profiles: Hotmaps generic cooling profiles** (Fraunhofer ISI for the H2020 Hotmaps
  project, Pezzutto et al. 2019, *D2.3 WP2 Report – Open Data Set for the EU28*, section
  2.7.2–2.7.3; data `load_profile_{residential,tertiary}_cooling_generic`, CC BY 4.0).
  Hotmaps gives, per country, sector, day type and local hour, a load proportional to
  the daily mean outdoor temperature above 18 °C; residential shapes come from German
  data, tertiary shapes are weighted by each country's subsector cooling shares, both
  are shifted to national activity patterns (Eurostat time-use survey 2009). The slopes
  per K are in `data/hotmaps_cooling_profiles.csv` (one table per country: the tables
  are identical within a country and exactly linear in T − 18 °C; derived and checked
  by `PATEX_PyPSA/scripts/hotmaps_cooling_table.py`). `build_patex_cooling` applies them
  to the weather year: population-weighted daily cooling degree days (18 °C, daily mean
  per cutout cell, `atlite` `cooling_demand`, days at UTC+1) per clustered region ×
  slope of the local day type (weekday / Saturday / Sunday) and local hour.
- **Today's electric cooling** per PatEx country and sector: JRC-IDEES 2023, residential
  air conditioning and services electric space cooling (`...Thermal.SC.AC.Elec`), in
  the weather year (years outside 2000–2023 clamped). For 2013: e.g. DE 1.2 + 6.2, FR
  1.2 + 4.8, NL 0.1 + 1.2, BE 0.05 + 0.8 TWh (residential + services).
- `prepare_sector_network` (base-load block): each country's cooling of a sector is
  spread over its nodes and hours in proportion to that sector's profile
  (`patex_cooling_shape`). Today's cooling is subtracted from the measured load, then
  negative hours are set to 0 and the residual is rescaled to `electricity base load`;
  PatEx's cooling of the horizon (both sectors) is added as load `<node> electricity
  cooling` (carrier `electricity cooling`) on the bus of the node's electricity load.
- Fallback countries (GB, NO…): no JRC-IDEES data on today's cooling; cooling stays in
  their measured residual, whose EU-trend factor is that of base load + cooling
  (`patex_pypsa.fallback.base_load_factor`).

**Why Hotmaps.** It is the EU-wide, documented, openly licensed source of hourly cooling
profiles by country and sector, and the same 18 °C cooling-degree-day reference and
Hotmaps weighting are used in the Horizon Europe CoolLife assessment of space cooling
demand (D2.2, 2024). A first version (hourly cooling degree hours above 21 °C, no
sector or time-of-day structure) put a year's cooling into a few hundred hours (DE
today's cooling 40 GW in one hour), far from the published equivalent full-load hours.
Same logic as heating: what the measured load holds today is taken out with the profile
it has, the horizon's PatEx demand is put back with the same profile (or the horizon's
climate, below).

### Climate of the horizon (`patex.temperature_shift`, user, 2026-11-16)

With one weather year for every horizon, a growing cooling volume only raised the same
peaks. PatEx's cooling growth has two parts (levers 2, 2023 → 2050; figures in the
private notes): the cooled share of floor area, growing most in residential buildings,
which should raise the peak (more units on the same hot afternoon), and the cooling need
per cooled m², growing steadily in every country, the climate and comfort part, which
should also spread cooling over more days. `patex.temperature_shift` adds, per horizon, a uniform shift to
the weather year's outdoor temperature in: the heat demand profile (rules
`build_{daily,hourly}_heat_demand_horizon`: atlite heat-demand threshold 15 °C − shift),
the cooling profiles (`build_patex_cooling_horizon`: 18 °C − shift), heat-pump COPs
(air and ground sources, `build_cop_profiles`) and district heating forward temperatures
(`build_central_heating_temperature_profiles`). Annual totals stay PatEx's; only the
shapes change. What today's measured load holds (PyPSA-Eur's electric heating, today's
cooling) keeps the weather year's unshifted profiles. Wind, solar and hydro keep the
weather year as it is (the correlation between temperature and renewables is kept).

**Values (run `24h-2023-shift`, weather year 2023):** +0.3 °C in 2030, +0.7 °C in 2040
(+1.1 °C in 2050): the climate trend from 2023 to the horizon, 0.4 °C per decade for
north-western Europe (ERA5 land trends: Europe 0.53–0.56 °C per decade, western Europe
0.2–0.5 °C per decade; Copernicus ESOTC 2025 and C3S climate indicators). 2023 itself
(warm, record in parts of western and central Europe) is kept as one realisation of its
climate, not brought to the average. Not calibrated on PatEx's cooling need per m²:
PatEx's base year reflects an average climate while 2023 is already warm (double count).
To check: IPCC AR6 Atlas, Western & Central Europe, SSP2-4.5, 2021–2040 and 2041–2060 vs
1995–2014 (possibly seasonal shifts). Summer extremes warm faster than the mean: a
uniform shift slightly understates the growth of cooling peaks. With the 2013 weather
year the shift would be much larger (about +1 to +1.4 °C in 2030).

**Known limits.** (1) The rest of the base load is still rescaled by one factor per
country. (2) The subtracted electric heating follows the heat-demand profile, not a
measured electric-heating profile (upstream approximation). (3) Hotmaps' holidays are
not modelled (weekday / Saturday / Sunday only); its shapes date from 2009–2010 data
and German measurements. (4) No cooling flexibility (building inertia, cold storage).
(5) The weather year 2013 has few hot days in north-western Europe; the 2023 cutout run
will give another spread.

### Data centres (`patex.data_centers`, user, 2026-12-01)

Neither model has data centres as a demand. PyPSA-Eur's measured load holds today's;
PatEx has no data-centre electricity (user, 2026-12-01: its services electricity is
floor area × kWh/m² of offices, trade and other non-residential uses, without data
centres) and no data-centre lever. With
`patex.data_centers.enable` (EU27 PatEx countries; default off), the base-load block
of `prepare_sector_network` (`scripts/_patex_data_centres.py`):

1. takes today's data-centre electricity out of the measured load (flat, split over the
   country's nodes like its measured load) before the rescaling: the base load keeps
   PatEx's total with the hourly shape of the uses PatEx covers;
2. adds the horizon's as a flat load `<node> data centres` (carrier `data centres`),
   with the same split over nodes.

The annual demand is PatEx base load + the horizon's data centres. With
`in_patex_base_load: true` (if PatEx's base load turned out to hold today's data
centres), today's are also taken out of PatEx's base load: PatEx base load − today +
horizon.

**Today's level: JRC 2022, Ireland CSO** (`data/data_centres_today.csv`). Kamiya &
Bertoldi (2024), *Energy Consumption in Data Centres and Broadband Communication
Networks in the EU*, JRC135926, EUR 31841 EN, doi:10.2760/706491 (CC BY 4.0), Figure 2:
data-centre electricity per EU27 country in 2022, read from the figure's vector bars
(the report has no table; `PATEX_PyPSA/scripts/data_centres_tables.py`, ±0.05 TWh). EU27
55.0 TWh, middle of the report's 45–65 TWh; DE 14.5 and FR 9.6 TWh match its text
("around 15", "around 10"). Ireland: CSO, *Data Centres Metered Electricity Consumption
2024* (June 2025), Table 1, 2022 = 5.27 TWh (official metered statistic; JRC 5.38). Today's
level shapes the measured load (taken out of it) and is the floor of each country's
horizon value; 2022 is close to the weather year 2023 of the runs. One level for all 27 countries
from one source; national statistics disagree with it for France (SDES 2024: 4.3 TWh for
the sites above 1 GWh/a, 4.3–6 TWh in total).

**Horizon: Commission / IEA total, TYNDP 2026 growth and country shares.**

- EU27 total: 68 TWh in 2024 and 114 TWh in 2030 (European Commission, COM(2026) 500,
  *Report on the energy efficiency of data centres in the EU*, 21 September 2026, from
  IEA (2025) *Energy and AI*), linear between them (`eu_total`). After 2030: × the
  relative growth of the EU27 sum of the TYNDP 2026 Scenarios (ENTSO-E / ENTSOG, draft,
  June 2026, Energy Demand Dashboard, Energy Transition Model category "Datacenters &
  ICT", electricity; CC BY 4.0; `data/data_centres_tyndp2026.csv`), linear between its
  years 2030, 2035, 2040, 2050 (`tyndp_scenario`: NT; HEV / LEV only 2035 and 2040,
  other years from NT). EU27: 114 TWh in 2030, 158 in 2035, 190 in 2040, 234 in 2050.
- Split over the EU27 countries with their TYNDP shares of `share_year` (2040), no
  country below today's level: those at the floor keep today's value, the rest of the
  total goes to the others (`split_with_floor`). Countries outside the EU27 (CH, GB, NO,
  Balkans) are not changed: the Commission total is EU27, and TYNDP has no GB or NO.

**Why not TYNDP's levels as they are.** TYNDP 2026 NT (sum of the national submissions,
largely connection pipelines) gives 220 TWh for the EU27 in 2030, about twice the
Commission / IEA 114 TWh, and holds inconsistencies: IE 2030 = 2.0 TWh while 7.7 TWh were
metered in 2025 (CSO), constant values for AT, HU, LV, CH (placeholders), round values for
FR, DK equal in 2040 and 2050. The Commission's figure is the EU's official reference;
TYNDP is the only consistent per-country set to 2050 and gives the geography and the
later growth. 2040 shares rather than 2030 because of the 2030 inconsistencies.

**Why flat.** EirGrid, *All-Island Resource Adequacy Assessment 2025–2034, Inputs &
Assumptions for Ireland* (2025), Table 6: data-centre demand "flat throughout the day on
the basis of analysis of consumption patterns", the same on weekdays and weekends. The
cooling share is small (EU average PUE 1.36 in 2024, COM(2026) 500), so no temperature
dependence.

**Limits.** (1) The split over nodes follows the measured load; data centres cluster
(Dublin, Frankfurt, Amsterdam, Paris). (2) Ireland stays at its 2022 level in 2030 (its TYNDP
2040 share of 114 TWh is lower), 6.8 TWh in 2035, 8.2 in 2040: below its 2025 metered
7.7 TWh until about 2037, and EirGrid expects 14.6 TWh in 2034 (press, not checked in
the document).
(3) No flexibility (load shifting, backup generators) and no waste heat to district
heating. (4) TYNDP 2026 is a draft; the final edition may change the shares. (5) Today's
level for France: JRC vs SDES (above).

## CO2 accounting rule

**Process emissions come from PatEx; every other emission is computed by PyPSA-Eur from
the fuels it supplies, with PatEx's CO2 content of each fuel** (user's rule, 2026-11-05).

- PatEx → PyPSA-Eur: process emissions (before capture) on the `process emissions` buses
  ([industry.md](industry.md)); CO2 factors of gas, oil, coal and refinery CO2 per MWh
  of oil (below), computed from PatEx at export, never written in the config.
- PyPSA-Eur: combustion CO2 of every link burning a fossil fuel, capture, fuel origin
  (fossil / bio / synthetic), DAC, sequestration. PatEx's combustion emissions are not
  passed.
- Where PyPSA-Eur cannot burn the fuel (no carrier), its CO2 is computed at export with
  PatEx's factor and passed as a fixed CO2 load: industry solid waste, on its own
  `industry waste fuel emissions` bus since 2026-12-02 (before: added to process
  emissions; [industry.md](industry.md)).
- PatEx feedstock (gas for ammonia and olefins) is not burnt: no combustion CO2; the CO2 it
  releases is in PatEx's process emissions.

## CO2 intensity of fuels (`patex.co2_intensity`)

PyPSA-Eur uses one CO2 intensity per carrier; PatEx has one factor per sector and fuel
(diesel, gasoline, kerosene, marine fuel oil, natural gas, coal…). `patex-pypsa
export-coupling --dataset ...` reads PatEx's factors from the dataset and weights them by
PatEx's fossil final energy over the bundle countries, per horizon
(`patex_co2_intensity_{h}.csv`: `gas`, `oil`, `coal`). The bundle also holds per-country
weights (`patex_co2_weights_{h}.csv`: fossil TWh and CO2 per carrier, refinery CO2 and
output); `build_patex_demands` re-weights the intensities, refinery included, over the
**modelled PatEx countries** of the run (fallback countries left out; a carrier they do
not use keeps the bundle value). Audit #21, 2026-11-19: until then the 25 countries of
the PatEx run weighted the factors of an NWE run. `compose_network.py` writes them
into the cost table, so every PyPSA-Eur link burning these carriers uses them. Bio and
synthetic fuels are carbon-neutral in both models. Lignite (power only) keeps PyPSA-Eur's
value: PatEx has no lignite carrier.

**One intensity on every link** (`scripts/_carbon_coherence.py`, applied in
`compose_network` after brownfield, 2026-12-01). Writing the intensities into the cost
table reaches only the links built from it in the current horizon. Two kinds of link
kept another value, so a fuel's carbon in did not equal its carbon out:
- links brought over by brownfield keep the CO2 efficiencies of their build horizon,
  while PatEx's intensities move from horizon to horizon (gas, coal and oil plants of
  earlier vintages, a few 1e-4 tCO2/MWh off);
- electrobiofuels and biomass-to-liquid take technology-data's oil carbon (0.2571
  tCO2/MWh of oil) out of the atmosphere, while each MWh of oil burns at PatEx's higher
  value: the bio-oil was not carbon-neutral and the model created CO2 (Mt-scale in the
  EU28 runs). Biomass-to-methanol differed by 0.0002 t/MWh.

Two rules on the composed network: a link burning a fuel (every other carbon port a CO2
bus) gets CO2 ports that add up to the fuel's intensity, its capture split kept; a link
making a fuel from a carrier whose carbon is not tracked (biomass, biogas, hydrogen) and
drawing its carbon from one CO2 bus (atmosphere or stored CO2) draws exactly the carbon
of its outputs (fuel × intensity + CO2 it captures or emits). Links whose carbon goes to
products (naphtha) or comes from crude (`oil refining`) are left alone.

Why: the model's carbon balance must close, otherwise the CO2 cap is met against
invented emissions. Check on a solved EU28 network: per link, carbon in − carbon out = 0
after the rules (before: electrobiofuels only, apart from the vintages); Fischer-Tropsch,
methanation, methanolisation, biogas upgrading and imports were already coherent and are
unchanged. Takes effect at the next solve.

Why: PyPSA-Eur keeps its CO2 accounting and decides CCS, but with PatEx's numbers wherever
they exist (user's decision, 2026-11-03). PyPSA-Eur's own values (gas 0.198, oil 0.2571,
coal 0.3361 tCO2/MWh) are a few % below PatEx's. The factors are computed from PatEx at
export, never written in the config. Lignite: PatEx has one `elec-plant-with-solid-coal`;
PyPSA-Eur's 0.407 tCO2/MWh is kept, PatEx has no lignite value to align with.

## Inventory (CRF) calibration: not transferred (T27, decided 2026-11-05)

PatEx scales the combustion CO2 of every sector (industry per material, buildings per
building type, transport per domestic / bunkers, agriculture on 1A4c) to the national
inventories (CRF), keeping the last inventory rate for the future. PyPSA-Eur keeps the
**physical** factors (fuel × PatEx's factor) in every sector.

Why: the 1990 baseline of the relative cap is the inventory itself (EEA / UNFCCC data,
`build_co2_totals.py`), so the model's total must be counted like the inventory. But many
of PatEx's rates move an emission between sectors (inventory booking vs energy-statistics
transformation, e.g. autoproducer and greenhouse CHPs); they cancel in PatEx's total
because PatEx calibrates every sector, power included. PyPSA-Eur counts the carbon where it
burns it, and its other sectors are not calibrated: transferring one sector's rate would
remove real CO2 (rate < 1) or count it twice (rate > 1). Calibrated factors also break
capture (90 % of a non-physical amount) and the biogenic balance (credit at one factor,
burnt at another), and were applied to the bio / synthetic share PatEx already has in
industry (BE-LU-NL test 2030: industry combustion above PatEx). Consistency with the
baseline is handled as a total instead (T11): carbon truly missing from the model's
physical count (coke ovens and blast-furnace gases of steel, fugitive emissions,
refining of exported products) to be added as fixed amounts or removed from the baseline,
each with its source.

## CO2 per sector: bio credits on their consumers (T35, reporting)

Gas, oil and methanol are pooled in PyPSA-Eur: every consumer is charged the fossil CO2 of
all it burns, and the carbon of the bio fuels entering the pool is credited on the entry
link (`biogas to gas`, `unsustainable bioliquids`, `biomass to liquid`, `electrobiofuels`,
`biomass-to-methanol`). The total is exact, but the sector lines are gross.
`scripts/co2_by_sector.py` (PatEx-PyPSA) reports CO2 per country and sector with the bio
credit (pool input × pool CO2 intensity) moved to the pool's consumers in proportion to
their annual use (mass balance), like the inventory, which counts no CO2 for burnt
biomass; the rest of an entry link's flow (capture) stays on it. Synthetic fuels are not
moved (their carbon is captured CO2, credited where captured). Feedstock that keeps its
carbon in products (`naphtha for industry`, `gas feedstock for industry`) gets only the
credit left once the burned uses are covered (audit #7, below). The net total equals the CO2 to the atmosphere (checked). The
optimisation is unchanged. For national caps (T28), where to book the credit (production
or consumption) is a separate decision.

## Carbon in products as in the inventory (`patex.inventory_product_carbon`, audit #7)

Inventory rules (IPCC 2006 Guidelines; our 1990 baseline is UNFCCC CO2 of CRF 1, 2, 3
and international bunkers, without LULUCF and waste, `build_co2_totals.py`):

- burnt biomass: "CO2 emissions from biomass fuels are not included in the national
  total but are reported as an information item. Net emissions or removals of CO2 are
  estimated in the AFOLU sector" (Vol. 2, ch. 1);
- fossil carbon in products: not counted when the product is made, counted when it is
  incinerated (energy with recovery, waste without); biogenic CO2 of incinerated waste
  "should not be included in national total emission estimates" (Vol. 5, ch. 5);
- the only product pool with a removal is harvested wood products, wood and paper, in
  AFOLU (Vol. 4, ch. 12): biogenic carbon in plastics is no removal;
- biomass CO2 transferred to long-term geological storage "may give negative emissions.
  This is correct since if the biomass carbon is permanently stored, it is being removed
  from the atmosphere" (Vol. 2, ch. 2, p. 2.38): BECCS counts.

In PyPSA-Eur liquids are pooled: bio (and captured) carbon is credited where it enters
the oil pool, every MWh burned from the pool emits the oil factor f, and naphtha for
plastics draws from the pool without CO2. As long as fossil supply into the pool covers
the naphtha, the model's total equals the inventory's (the pool is fungible: plastics
fossil, bio and synthetic burned). When non-fossil liquids exceed what is burned, the
excess ends in plastics and the model would count it as a removal.

`patex.inventory_product_carbon` corrects the accounting only, plastics can be made from
any liquid (user, 2026-11-17): a CO2 source `bio carbon in products` on the atmosphere bus
with, over the year, correction ≥ f × (naphtha − fossil oil supply into the pool) and ≥ 0
(`GlobalConstraint` type `product_carbon`, `constant` = f, dual in `mu`;
`scripts/_product_carbon.py`; a tiny cost keeps it at that minimum). Bio liquids burned
then count 0, plastics 0 whatever their origin, fossil burned f, as in the inventory.
Fossil supply = `oil refining` output and fossil oil generators. Captured fossil CO2
turned into synthetic naphtha is corrected the same way (the inventory counts it where it
was captured). Gas feedstock is left out: its carbon leaves as process CO2 (PatEx's
process emissions), not in products. In the 2040 reference fossil oil exceeds naphtha, so
the correction is 0 there.

`co2_by_sector.py` gives the bio credit of a pool first to the draws that burn the fuel,
at most their CO2; an excess goes to the feedstock draws, where the correction cancels it.

Waste incineration without energy recovery (CRF 5.C) is not modelled and not in the
baseline: CRF 5 CO2 of the 9 NW Europe countries is 3.9 Mt in 1990 and 2.0 Mt in 2018
(UNFCCC v23), against 690 Mt for public electricity and heat (1.A.1.a) in 1990;
incineration with energy recovery is in both (waste CHPs, CRF 1.A).

Renewable waste (`patex.renewable_waste`, audit #7, user 2026-11-17): PatEx burns its
solid waste in power and heat plants as one mix; audit #2 passes the non-renewable part,
this the renewable (biogenic) part (bundle `waste to energy renewable fuel` = waste input
× renewable share of PatEx's production from waste). Per country: min(PatEx, ENSPRESO
municipal waste potential, `municipal solid waste` of PyPSA-Eur's biomass potentials,
scenario ENS_Med, at its full value in every year: with `patex.renewable_waste` the
2020–2040 ramp of `share_sustainable_potential_available` (33 % in 2030), meant for
mobilising residues, does not apply to municipal waste, which is incinerated today;
user 2026-11-17), spread by population, burned within the year in `renewable waste CHP`
(no CO2) or `renewable waste CHP CC` (90 % of the biogenic CO2 to the CO2 bus, booked
from the atmosphere: stored = BECCS, removal; in e-fuels = neutral). Biogenic carbon
0.36 t/MWh: IPCC 2006, Vol. 2, ch. 2, Table 2.2, municipal wastes (biomass fraction),
100 000 kg/TJ. Costs and efficiencies of PyPSA-Eur's waste CHP. GB / NO: Eurostat input
of renewable municipal waste to electricity and heat (TI_EHG_E, W6210) relative to the
EU, on PatEx's EU trend (as audit #2). No double counting: PyPSA-Eur's own municipal
waste option (`sector.municipal_solid_waste`) stays off (with `plastics_eol_co2: false`
its credit would be a removal) and ENSPRESO municipal waste is not in the solid biomass
class.

ENSPRESO municipal waste and sewage sludge are given per country only (NUTS0) and
spread to NUTS2 by population (`build_biomass_potentials.disaggregate_nuts0`). Since the
Eurostat population archive of 13-03-2025 (a leading `freq` column), the region code was
read from the wrong column, no NUTS2 region was found and both commodities came out as
0 (sludge is part of the biogas class). Fixed in the fork (region column found by name).

Biogas upgrading with capture (`sector.biogas_upgrading_cc: true`, user 2026-11-17; off
upstream, no reason given): the CO2 separated when upgrading biogas to biomethane
(technology-data `biogas CC`, 0.145 t per MWh of biogas, biogenic, nearly pure) can go to
the CO2 bus for e-fuels or storage.

Waste CHPs with carbon capture (`industry.waste_to_energy_cc: true`, user 2026-11-17):
PyPSA-Eur's `waste CHP CC` (90 % of the CO2 to the CO2 bus, for storage or e-fuels) may
burn the same must-burn waste fuel. The waste is PatEx's non-renewable part, so its CO2
is fossil: stored, it is avoided; made into e-fuel, it is emitted once when burned.

## Refineries (T26)

`oil refining` (PyPSA-Eur: fossil oil passes through a refining link that emits a fixed
CO2 per MWh, `industry.oil_refining_emissions`) uses PatEx's refinery CO2 per MWh of oil
products: refinery emissions before capture / refinery output, summed over every country
of the PatEx run, per horizon (row `oil refining` of `patex_co2_intensity_{h}.csv`; one EU
refining link). Applied to the fossil oil PyPSA-Eur uses, it counts the refining of what
the modelled countries consume, not of exported products (PatEx counts territorial
refinery emissions): a scope difference to remember for the CO2 target (T11). Coke ovens,
fugitive and other inventory items without a flow: fixed emissions (audit #10, below).

Why: an emissions-per-unit parameter like the fuel CO2 contents (user's decision,
2026-11-05, option A of three: PatEx intensity on consumed oil; PatEx refinery emissions
as a fixed amount; PyPSA-Eur's 0.013 tCO2/MWh).

Per MWh of input (audit #14, 2026-11-19): the `oil refining` link emits `efficiency2` per
MWh of crude and loses the burnt carbon (`efficiency` = 1 − g / ci, ci = oil CO2
intensity), so per MWh of product it emits g / (1 − g / ci). PatEx's factor f is per MWh
of output; until then g = f, i.e. refinery CO2 too high by the factor 1 / (1 − f / ci)
(values in the private notes). Now g = f / (1 + f / ci): exactly f per MWh of product, the
link's carbon balance unchanged. The ledger compares `efficiency2 / efficiency`.

## Energy-branch own use and grid losses: not passed (audit #9, user, 2026-11-19)

PatEx books the energy sector's own consumption (`elc_energy-sankey-detailed[TWh]`,
source `consumption-energy-branch`). None of it is passed (rule `_energy sankey`,
`ignore`), for these reasons, branch by branch:

| PatEx branch | in PyPSA-Eur |
|---|---|
| power and heat plants (electricity) | yes, endogenous: technology efficiencies are net of the plants' own use; adding it would count it twice |
| refineries, liquid fuel | yes, approximately: the `oil refining` link loses `oil refining` CO2 intensity / oil CO2 intensity of the crude, the refinery fuel (close to PatEx's refinery transformation loss); its CO2 is PatEx's refinery CO2 (fuel burned, gas included) |
| refineries, gas, electricity, heat | no: the gas is burned as oil in the link above (CO2 counted, gas volume not) |
| coke ovens and blast furnaces; other energy industries (extraction, mines, …) | no |
| biogas upgrading (electricity) | no: PyPSA-Eur's `biogas to gas` link has no electricity input |
| direct air capture | not needed (`sector.dac: false`) |

**Why not modelled.** The missing electricity is a small share of final electricity, within the
uncertainty of the base load; the missing gas is mostly a CO2 scope difference of a few
percent of the 2040 budget. Extra link inputs or flat loads would not change the
problem size, but add hooks and bundle columns for a second-order effect; and PatEx's
coke-oven and other-energy-industry values are the same from 2021 to 2050 (Q23).
Consequence: the gas import cap (PatEx's gross imports, which feed this own use) is
looser than PatEx's own balance by about that gas. Figures in the private notes.

**Grid losses are in the model (not added).** Upstream's `transmission_efficiency`
(default config) gives the `electricity distribution grid` link an efficiency of 0.97
and first takes 3 % out of the measured load (`add_electricity_distribution_grid`), so
the PatEx base load and the other low-voltage loads draw 3 % more from the transmission
level (industry is off the low-voltage bus, no distribution loss). AC line losses are
endogenous (`transmission_losses: secants`), HVDC links lose 2 % + 2.3 %/1000 km. In the
NWE reference run (2040): distribution losses 28.2 TWh for the 7 PatEx countries
(DE 14.1, FR 7.1, NL 3.5), AC lines 18.7 and DC 7.9 TWh over the 9 countries. PatEx's
electricity `distribution-losses` (Eurostat definition: transmission + distribution,
non-technical losses included) are well above the modelled total: the 3 % is upstream's
assumption, and a bidding-zone network only sees flows between zones. Setting the
distribution efficiency to PatEx's rate would count the endogenous transmission losses
twice; a calibration (PatEx rate − modelled transmission losses) is a possible
sensitivity (TODO).

## Process emissions and plastics

See [industry.md](industry.md): PatEx process emissions (before capture), feedstock gas
without CO2, naphtha carbon kept in products except PatEx's non-renewable
waste-to-energy, burned in waste CHPs as a must-burn (`patex.waste_to_energy`, audit #2).

Scope against the 1990 baseline (UNFCCC CO2, sectors of `determine_emission_sectors`):
waste burned for energy is in both (baseline: CRF 1.A.1.a and 1.A.2; model: waste CHPs
and industry process emissions); waste incineration without energy recovery (CRF 5.C)
and carbon stored in products are in neither.

## Inventory items without a flow (`patex.non_modelled_emissions`, audit #10, user, 2026-11-19)

The relative CO2 cap is a share of the modelled countries' 1990 CO2 (UNFCCC, CO2 only,
`co2_emissions_year`). Its `industrial non-elec` is all of CRF 1 Energy minus the other
listed sectors, and `agriculture` is CRF 3 + 1.A.4.c, so the baseline holds items the
network has no flow for. 1990, NWE run (BE DE DK FR IE LU NL GB NO), UNFCCC v23:

| CRF | 1990 [MtCO2] | in the model |
|---|---|---|
| 1.A.1.c manufacture of solid fuels and other energy industries (coke ovens, oil and gas extraction, mines) | 94.5 (DE 65.3, GB 13.8, NO 5.9) | no (own use not passed, above) |
| 1.B fugitive emissions from fuels | 19.9 | no |
| 3 agriculture (3.G liming, 3.H urea application) | 8.0 | no (only agricultural energy) |
| 1.A.1.b petroleum refining | 67.3 | yes (`oil refining` link) |

Without them, the modelled sectors get the whole cap while these items still emit at
the horizon (2018: GB 1.A.1.c 14.5, NO 12.5 Mt), so the economy-wide total misses the
target. With `patex.non_modelled_emissions`, they are **fixed emissions in the model's
CO2 balance**: bus `non-modelled emissions`, one constant load per country (bundle
columns `non-modelled co2 solid fuels`, `… fugitive`, `… agriculture`, MtCO2/a), one link
to `co2 atmosphere`. The cap keeps its value (10 % × 1990) and its scope now matches the
baseline's; the carbon balance shows them as their own line.

- **PatEx countries**: PatEx's 2040 emissions of its energy-sector `others`
  (`elc_emissions-by-way-of-prod`: `solid-fuel-manufacturing`, `fugitive`) and of
  agricultural liming and urea (`agr_emissions-by-emissions-type-gaes`, CO2). PatEx scales
  each gas of the `others` on its refinery emissions with the last inventory year's
  ratio and reports CO2e; the CO2 part = CO2e × the CO2 share of the last inventory year
  (PatEx dataset `elc/power-gaes-additional`, CO2 / PatEx CO2e, per country and item;
  fugitive emissions hold CH4). Exact while the refineries' gas mix stays as it was.
- **Fallback countries** (GB, NO, CH…): their share of the PatEx countries' sum in the
  UNFCCC inventory (same year) × PatEx's EU value (table below). Countries without
  UNFCCC data (AL, BA…): 0.

Why fixed emissions and not a smaller cap (user, 2026-11-19): same effect on the
modelled sectors, but the model's total then covers the inventory scope and the reports
show the items. Why no capture option: unlike `process emissions` (with `process
emissions CC`, a cement-type unit), leaks, liming and fuel burned on platforms cannot be
captured that way; coke ovens should mostly go with the steel transition (Q23).
Not included: NO's industrial processes (inventory 7.5 Mt in 2018, model 1.3–1.7 Mt:
aluminium and ferroalloys missing from the fallback industry, TODO), a demand gap.

## Carbon capture options (user, 2026-12-02)

Which emitters may be fitted with capture (`config.patex.yaml`), on the axis that decides
feasibility: the CO2 concentration of the stream and the size of the emitter, not
"combustion vs process".

| Capture unit | Setting | Allowed | Why |
|---|---|---|---|
| `process emissions CC` (cement, lime, other process CO2) | `industry.process_emissions_cc` (default) | yes | large point sources (kilns), concentrated flue gas, the only route for process CO2 |
| `industry waste fuel CC` (solid waste in kilns and other industry) | follows `process_emissions_cc` | yes; non-kiln share to be capped (T41) | same stack as the calcination CO2 in kilns ([industry.md](industry.md)) |
| `biogas to gas CC` | `sector.biogas_upgrading_cc: true` (2026-11-17) | yes | CO2 already separated by the upgrading, nearly pure |
| `biomass to liquid CC`, `biomass-to-methanol CC` | `sector.biomass_to_liquid_cc`, `sector.methanol.biomass_to_methanol_cc: true` (off upstream) | **yes** | gasification separates the excess CO2 from the syngas anyway (acid gas removal); without capture it is vented. Large central plants. The base processes are already allowed; capture changes where the biogenic CO2 stored by PatEx's total comes from, not how much |
| BioSNG (± CC) | `sector.biosng`, `biosng_cc: false` (upstream) | no | biomass-to-methane gasification is not commercial (GoBiGas, Gothenburg, 20 MW, stopped by Göteborg Energi on 27 March 2018) |
| `SMR CC` | `sector.SMR_cc: true` (upstream) | yes | concentrated stream, large plants; little use expected, since electrolytic hydrogen feeds e-fuels that need the CO2 (user) |
| `urban central gas CHP CC` | `sector.chp.fuel_cc: [solid biomass]` | **no** | dilute flue gas (~4 % CO2, highest capture cost per tonne; the model prices it with the biomass capture unit); PAC 2.0 is 100 % renewable power, and CAN Europe's CCS position states "CCS must not be used in the EU power sector" (caneurope.org/position-carbon-capture-storage, read through a search snippet on 2026-12-02, page not reachable) |
| `urban central solid biomass CHP CC`, `waste CHP CC`, `renewable waste CHP CC`, `solid biomass / gas for industry CC` | upstream defaults, `industry.waste_to_energy_cc` | yes, size cap pending (T41) | combustion flue gas: realistic only at large plants (BECCS at Stockholm Exergi Värtaverket, 0.8 Mt/a, planned end 2028; Ørsted Asnæs + Avedøre, 0.43 Mt/a, from 2027; both company pages read 2026-12-02); PyPSA-Eur applies them to every node's whole CHP fleet or industrial fuel use, at large-plant cost. IEAGHG Technical Report 2024-03 (March 2024) calls "small-scale" industry sites up to 100,000 t CO2/a and power plants up to 100 MWe, and finds the capital share of the capture cost rising as the plant is downscaled |
| DAC, coal CC, Allam, methanol CCGT CC, methanol reforming CC | off | no | DAC: scenario (2026-11-16); others not part of the scenario |

Capture rates: 0.95 for the CHP, industry and process units (technology-data
`biomass CHP capture`, `cement capture`), 0.9 (`sector.cc_fraction`) for SMR, waste CHP and
renewable waste CHP CC, 0.9 for biogas, BtL and biomass-to-methanol (technology-data).
Capture on existing plants (retrofit) is not modelled: power and CHP capture is new build
(whole plant + capture), industrial capture an add-on to all existing demand.

Open (Q16, CAN): combustion BECCS capped by plant size (default) or excluded.

## CO2 budget (open, T11)

**No direct air capture** (`sector.dac: false` in `config.patex.yaml`, user 2026-11-16):
the scenario's removals come only from capturing biogenic CO2 (BECCS). Scenario choice;
PatEx levers2 does build some DAC by 2050 (amount in the private notes).

Not set by the link yet. PyPSA-Eur's default `co2_budget` is relative to the 1990
emissions of the modelled countries (UNFCCC: electricity, transport, buildings, industry
energy and processes, agriculture, domestic and international aviation and navigation)
— not a PAC 2.0 target. Its scope differs from PatEx's (e.g. refineries; plastics end of
life aligned since audit #2, see above). A run limited to a few countries has no trade with the others and few CO2 storage
and biomass options, so a strict cap can be infeasible. Options: EU or national target
from CAN, or PatEx's own emission trajectory per country.

## Power and supply side: not passed

PatEx's power-sector outputs (`elc_*`: capacities, production, power emissions) are not
imposed: PyPSA-Eur optimises the supply and its CO2. They are kept to compare afterwards
(T13). Fuel origin (fossil / bio / synthetic), refineries, heating technologies, CCS and
storage are PyPSA-Eur's decisions, within the import and domestic supply caps below.

## Imports and domestic supply (`import_limits`, T29)

A standalone option of this fork (works without PatEx; default off, so upstream runs are
unchanged): caps on the **gross imports of each fuel, summed over all modelled
countries** (a self-sufficiency constraint on the whole region, not per country), and
optionally on domestic fossil production.

| Fuel | Components counted as import | Domestic components |
|---|---|---|
| gas | `gas` generators (LNG and pipeline entries) | `gas production` (gas fields, split off from the entries when the option is on) |
| oil | `oil primary` | `oil production` (added when domestic oil is capped) |
| coal | `coal` | `coal production` (added when capped) + `lignite` |
| H2, NH3 | `import H2`, `import NH3` | |
| synthetic gas / oil, methanol | `import gas`, `import oil`, `import methanol` | |
| solid biomass | `solid biomass import` | |
| biogas, bioliquids | `import biogas`, `import bioliquids` (new, carbon-neutral like `import gas`; priced at technology-data `biogas` / `biodiesel crops` fuel costs, as PyPSA-Eur's domestic ones) | |

Config: `import_limits.limits` / `import_limits.domestic` (TWh/a, a number or per horizon),
`import_limits.bio_imports`. Each cap is a `GlobalConstraint` of type `import_limit` /
`domestic_limit` in the composed network (`constant` in MWh over the modelled period);
`solve_network` sums generator dispatch and link output of the listed carriers, and the
dual (EUR/MWh) is written to `mu`. Without a gas network, gas production is not separable
(one EU generator); oil and coal have no domestic generator unless capped, so without a
domestic cap all their supply counts as import.

With `patex.import_limits` (PatEx bundle `patex_supply_{h}.csv`): import caps = PatEx gross
imports per fuel (supply Sankey `source = import`; bioenergy `origin = import`), summed
over the modelled countries; a fuel PatEx does not import (methanol, NH3) gets cap 0. All
modelled countries must be PatEx countries. `config/config.patex.yaml` switches on
PyPSA-Eur's import options (`sector.imports`, `sector.solid_biomass_import`) and the bio
imports, so that every fuel PatEx imports can be imported, up to PatEx's amount.

Why the domestic caps and the gap: PatEx does not model fossil resources. For gas and
coal it imports `demand × energy-net-import-refineries[%]` (a lever) and books the rest as
"primary production", whether or not the country has mines or fields (e.g. coal in
Belgium, which has none since 1992). Imports alone at PatEx's level cannot then serve
PatEx's own demand. Domestic supply is capped per country at min(PatEx production,
today's production from the Eurostat balances, `PPRD` of `energy_totals_year`); the part of
PatEx's production above that (the gap) is added to the import cap and logged by
`compose_network` (user's decision, 2026-11-07, as long as the PatEx scenarios are not
checked; stricter later). Lignite counts in the domestic coal cap (PatEx has one solid
fossil carrier).

**Countries without PatEx data in the run** (e.g. GB, NO, CH). General rule (user,
2026-11-09): exchanges between a modelled non-EU country and the EU are imports / exports
from outside the system in the import and export constraints; imports of a non-EU country
from abroad do not count in the EU caps; a non-EU country's own import cap is the EU's
import cap per person times its population (user, 2026-11-10; before: its current
Eurostat imports). Imports are therefore counted per region: the PatEx countries together
(the "EU" region) and each other modelled country on its own.

- EU region: imports entering at its nodes plus the **gross inflow from GB, NO or any
  other non-PatEx modelled country into a PatEx country** (gas and H2 pipelines, one-way
  link pairs in PyPSA-Eur) ≤ PatEx imports summed over the PatEx countries. Gas from
  Norway or through the GB interconnectors is an import of the EU, as in PatEx.
- GB, NO, CH: imports entering at their nodes plus gross pipeline inflow from any other
  modelled country ≤ the **EU import cap per person × the country's population**, per
  fuel (`patex.fallback_import_caps: eu_per_capita`, user 2026-11-10). EU figure = PatEx
  import caps (imports + the production gap above) of **every country of the PatEx
  bundle**, not only the modelled ones, divided by their population; population of both
  sides from JRC ARDECO (`SNPTD`, country level, year `energy_totals_year`; the source
  PyPSA-Eur already uses for NUTS3 population, with UK, NO and CH). Domestic gas / oil /
  coal ≤ their Eurostat production (without a cap Norway could produce gas without
  limit), or its official projection with `production_projections` (below). Eurostat
  year: `energy_totals_year`, or the latest earlier year where the
  country's balance has data (GB: 2019, Eurostat reports zeros after Brexit; logged).
  SIEC: gas G3000, oil O4000XBIO, coal C0000X0350-0370.
  Why: with their own Eurostat imports the caps of H2, methanol, NH3 and synthetic fuels
  were 0 (no such imports today) and bound, which also stopped GB and NO from drawing
  them from the EU (2026-11-09 NWE run); the PatEx scenario's import intensity applied to
  their population treats them like an average PatEx country. A fuel PatEx imports
  nowhere (methanol, NH3 in levers2) stays at 0 for them too.
  `patex.fallback_import_caps: eurostat` keeps the earlier rule (Eurostat imports;
  SIEC as above plus solid biomass R5110-5150_W6000RI, biogas R5300, bioliquids
  R5210P+R5220P+R5230P+R5290; H2, NH3, methanol, synthetic fuels: cap 0).
- Fuels on an EU-wide bus, the "pools" (oil incl. bioliquids and synthetic oil, coal incl.
  lignite, methanol, NH3; user, 2026-11-09): split per region. Each country outside the
  PatEx region gets its own copy of every import and domestic-production component of
  the pool, located in the country ("GB EU oil primary", same cost); the originals are
  the EU's (`location: EU`). Demand drawing from a pool is located per node (oil by
  default; `regional_coal_demand`, `methanol.regional_methanol_demand`,
  `ammonia: regional` set in `config.patex.yaml`; the workflow stops if EU-wide demand
  remains). Net annual flow of a country c into the pool = its located supply (own
  imports, production, conversion links such as Fischer-Tropsch) − its located draws
  (boilers, transport, industry...). EU cap: EU imports + Σ_c max(0, net_c) ≤ PatEx EU
  imports; c's cap: c's imports + max(0, −net_c) ≤ c's Eurostat imports (max(0, ·)
  through two non-negative variables per country and pool). Liquid flows count in the
  oil cap whatever their origin (bioliquids, synthetic oil have their own regional caps
  for what each region imports from abroad). Annual net flows: the pools are copper
  plates with storage, there is no hourly route.
- Trade between the EU and a modelled non-EU country costs the same as importing from
  abroad (user, 2026-11-09): their import copies have the world price, pools and existing
  pipelines are free. Equal costs leave the solver indifferent (it may feed GB through
  the EU's imports, ~416 TWh of oil in 2030), so a tie-break of
  `import_limits.transit_penalty` (0.01 EUR/MWh, not a cost) applies to the pool flows
  (x, y) and to gas / H2 pipelines crossing the EU / non-EU boundary: each side imports
  for itself unless a cap or a real price difference makes trade worthwhile.
- Electricity has no import cap (user, 2026-11-09): flows between GB / NO and the EU are
  free in the model and are reported in the self-sufficiency indicators (pypsa2html page
  "Imports and self-sufficiency", branch `can-climact`: per supply region and vector the
  imports from outside the model, flows with the other modelled regions, cap, cap use
  and dual, electricity imports / exports as parts of the hourly net exchange, and
  self-sufficiency = domestic primary production / (production + imports − exports)).

### GB / NO supply: Norwegian pipelines, production projections, tie-break (T43)

Options `import_limits.norway_gas_hub`, `production_projections`,
`outside_production_discount` (all off by default; on in `config/config.patex.yaml`;
user, 2026-12-03, from the report review "molecules from non-EU modelled countries").

- **Norwegian export pipelines** (`norway_gas_hub`). Upstream keeps every SciGRID_gas
  entry point from Norway (`build_gas_input_locations`, the `from_country == "NO"` clause)
  even when Norway is modelled: Emden and Dornum (DE, 85.1 GW), Easington and St Fergus
  (GB, 57.7 GW), Dunkirk (FR, 21.9 GW) and Zeebrugge (BE, 18.8 GW) were gas generators of
  supply from *outside* the model, while the clustered network's NO → DE / BE / FR
  pipelines have 0 capacity and the links between the NO zones 1.5-3 GW. Norway's fields
  (~420 GW at NOS5, NOM1, NOS2) could therefore hardly export, and Norway's gas reached the
  EU without touching Norway's production cap (2040, −90 % run: 4.6 TWh of NO production
  used). With the option, the entries from Norway become `norway_export` and
  `add_norway_gas_hub` builds the Gassled system: one bus `NO offshore gas` (location =
  the NO zone with the largest field capacity) carries all NO field generators; links of
  carrier `gas pipeline` go from it to each NO zone that had fields (capacity = its
  fields', the processing plants landing Norway's own gas) and to each landing bus at
  the entry's SciGRID capacity. They are fixed existing assets (infinite lifetime,
  re-added at every horizon), not H2-retrofit candidates. Their flow into a PatEx country
  is gross pipeline inflow, so it still counts in the EU's PatEx gas import cap (as in
  PatEx, whose imports include Norway's gas; user, 2026-12-03). Side effect: upstream's
  `import H2` generators and the biogas imports sit on the pipeline entries; the four
  landing buses lose their H2 entry (H2 through these pipes would be Norwegian, made in
  the model), they keep their LNG. The hub shares its zone's location, so the
  interactive gas balance map (`plot_balance_map_interactive`) shades that zone by the
  zone's own bus `<location> gas`, not by the hub (with `patex.enable`; before the fix,
  2026-12-06, the shared location stopped the map with "cannot reindex on an axis with
  duplicate labels").
- **Production caps per horizon** (`production_projections`, CSV
  `data/fossil_production_projections.csv`): the domestic cap of a non-PatEx country =
  its Eurostat production (as before) × projection(horizon) / projection(Eurostat year
  used: GB 2019, NO 2023); only the official trajectory is used, so its units (mtoe, Sm3
  o.e.) do not matter. GB: NSTA "Projections of UK oil and gas production and
  expenditure", October 2026 edition, central series to 2050 (oil = crude + NGLs, gas =
  net natural gas). NO: Norwegian Offshore Directorate forecast (norskpetroleum.no, data
  updated 2026-10-07): oil + condensate + NGL and gas (40 MJ) to 2030; 2035 = the 2030
  values × the 2035/2030 ratio of the total (forecast by resource category, no oil / gas
  split published); 2040-2050 = the 2035 values × the Base scenario's total (2040, 2045,
  2050) / its 2035 total, from the Directorate's Resource report 2026 (Figure 2.3,
  "Three scenarios up to 2050"; Base: ~240 Mscm o.e. in 2025, ~90 in 2050). The report
  publishes the scenarios as charts only: the curve was digitised from the page (123.2 /
  105.5 / 92.0 Mscm o.e. in 2040 / 2045 / 2050), within 2 % of the Directorate's own
  forecast at 2030 and 2035; no oil / gas split, so both follow the total. Base is the
  central scenario; High (~160 in 2050) and Low (~15) are the range for a sensitivity.
  Coal has no projection: Eurostat value kept. Factors are logged (`production
  projections <h>`). Downloaded files: `data/fossil_production/README.txt`.
- **Tie-break for GB / NO production** (`outside_production_discount`, 0.1 EUR/MWh):
  upstream prices LNG, pipeline entries, the fields of every country and world oil at
  the same fuel cost, and the transit tie-break (0.01 EUR/MWh) makes the EU prefer its
  own imports to GB / NO supply. The split by origin was degenerate (T43). The discount
  is taken off the gas, oil and coal production generators located in GB / NO (also
  their copies on the oil and coal pools), so that within the same caps their fields
  come before LNG and the other outside supply. It is larger than the transit penalty
  (checked at build), and not a cost estimate (no official pipeline-vs-LNG import price
  spread was found: the Commission's Quarterly Report on European Gas Markets and ACER's
  LNG monitoring report give hub and LNG spot prices only). H2, methanol, NH3 and
  e-fuels made in GB / NO have real cost differences with imports, so they need no
  tie-break.
- **Green molecules traded with GB / NO / CH outside the caps** (`trade_outside_caps:
  [H2, methanol, NH3]`, user 2026-12-03): their pipeline inflow and net pool flows
  between the PatEx region and a non-PatEx country no longer count in either side's
  import cap; imports from outside the model still do. Why: these fuels are made in the
  model from the exporter's own resources (the S2-enhanced EU28 −90 % run of 2026-11-26 had H2 at
  ~45-50 EUR/MWh in GB / NO in 2030 and 2050 against ~115 in the EU, with the EU H2
  cap binding at 65-78 EUR/MWh: GB / NO hydrogen could not reach the EU). The flows
  stay in the reports (pypsa2html "Imports and self-sufficiency"). Fossil gas, oil and
  coal have no import cap any more (`uncapped_imports`, below). Mixed carriers (biomethane and
  synthetic methane in gas pipelines, Fischer-Tropsch and bioliquids in the oil pool)
  are still counted in full: open (TODO T43).

### Fossil fuels without import caps (2026-12-03)

Options `import_limits.uncapped_imports`, `patex_domestic`,
`domestic_production_discount` (defaults: none, `patex`, 0; in `config/config.patex.yaml`:
`[gas, oil, coal]`, `eurostat`, 0.2 EUR/MWh; user, 2026-12-03, from the report review
"too many heat pumps in 2030").

- **No fossil import caps** (`uncapped_imports: [gas, oil, coal]`, every horizon, every
  region: EU, GB, NO, CH). Why: in the first EU28 runs the 2030 CO2 cap did not bind
  (dual ≈ 0) but the PatEx gas, oil and coal caps did (S2-enhanced EU28 −98 %, 2030:
  gas imports −54, gas production −55, oil −151, coal −46 EUR/MWh). Fossil fuel became
  a scarcity good whose price carried no CO2 signal, and the model shared the capped gas
  out by value (power plants and SMR before buildings, whose heat then went to heat
  pumps). Now the CO2 cap decides how much fossil fuel is burned. The green-molecule
  caps stay (H2, NH3, synthetic gas and oil, methanol, solid biomass, biogas,
  bioliquids), with `trade_outside_caps` above.
- **Domestic fossil production of the PatEx countries** (`patex_domestic: eurostat`):
  without its cap EU gas production would be limited only by the field capacities of
  `build_gas_input_locations` (Global Energy Monitor: reported production, else design
  capacity, else 3 % of reserves a year; operating and in-development fields; no
  decline), ~1430 TWh/a in the EU against 342 TWh produced in 2023 (Eurostat `PPRD`
  G3000; NL 492 vs 98.5, RO 448 vs 89.0, IT 170 vs 25.8, DE 118 vs 37.3; HU, HR, CZ
  have no field in the data). Cap = Eurostat production (latest year ≤
  `energy_totals_year`) × the official trajectory: gas per country (its fields sit on
  the nodes), oil and coal over the PatEx region (EU-wide bus). Trajectory: rows of the
  pseudo-country `EU27` in `data/fossil_production_projections.csv`, used for every
  PatEx country without rows of its own (`production_projection_factors(...,
  default="EU27")`): ENTSO-E / ENTSOG TYNDP 2024 Scenarios Report (final version,
  2025-01-28; data figures workbook 2024-05-22, fig. 31 "Domestic gas production,
  EU27"), natural gas (unabated) 406 TWh in 2022, 184 in 2030 and 105 in 2040 (National
  Trends+). 2050: the 2040 level held flat, because National Trends+ stops at 2040 and
  the two 2050 scenarios (Distributed Energy, Global Ambition) set 0 from their
  climate-neutrality assumption, not from resources; here the CO2 cap decides. What
  TYNDP's figure is: the gas TSOs' expected national production under national policy
  (National Trends+ "in line with national energy and climate policies", collected in
  the first half of 2023; the scenarios' "natural gas/bio-methane potential" is a TSO
  input, Methodology Report §2.1-2.2), not a reserves or depletion assessment.
  **2030: national forecasts where they exist (hybrid, user 2026-12-03)**, because the
  producers expect much more than TYNDP's 2030 level (new fields started or decided
  after TYNDP's data collection: Neptun Deep RO, Tyra DK, Argo-Cassiopea IT): own
  rows per country in the CSV (TWh, 2023-2024 = Eurostat; each source scaled to
  Eurostat by its own latest actual), which override the EU27 rows:
  NL 78.6 (TNO annual review 2024, mid scenario, chart), RO 135.6 (Transgaz network
  development plan 2024-2033, producers' forecast incl. Neptun Deep), IT 31.8
  (Snam / Terna scenario description 2024, table 34), DK 48.3 (Energistyrelsen
  resource assessment and forecast 2025, table 7, 2029 value), HU 16.8 (FGSZ network
  development plan 2025, mean of min / max, chart), IE 5.4 (Gas Networks Ireland
  network development plan 2024, Corrib, chart). After 2030: the source's own
  values where it gives them (NL 2035-2049 chart, IT table to 2040, then flat), else
  the 2030 value × TYNDP's relative decline (2035 0.785, 2040 and 2050 0.571); DK 0 in
  2050 (North Sea Agreement, December 2020: extraction ends by 2050). DE and PL: no
  official forecast found (BVEG / LBEG give history and reserves only; Gaz-System's
  plan and Poland's NECP could not be downloaded): EU27 trajectory. EU total of the
  caps: 360 / 250 / 169 / 130 TWh in 2030 / 2035 / 2040 / 2050 (EU27 trajectory alone:
  166 / 131 / 95 / 95). HU has no field in the GEM data, so its cap cannot be used.
  Downloaded documents: `data/fossil_production/national_gas_forecasts/README.txt`.
  The cap only sets where the EU's gas comes from (imports are uncapped): it moves the
  self-sufficiency indicators, not the CO2 or the fossil volume. Oil and coal:
  Eurostat value, flat (no projection; oil: optional national depletion paths, "Domestic
  oil depletion" below). PatEx's domestic production is no longer used (PatEx books as
  production the demand it does not import; see "Why the domestic caps" above).
- **EU fields first** (`domestic_production_discount`, 0.2 EUR/MWh, larger than
  `outside_production_discount`, checked at build): at the same fuel price the solver
  is indifferent between EU fields, GB / NO fields and LNG; the discount on the PatEx
  countries' gas, oil and coal production makes the order EU fields, GB / NO fields,
  supply from outside the model. A tie-break, not a cost estimate.
- **Domestic gas netback** (`domestic_gas_netback`, user 2026-12-14; default 0, 1.0
  EUR/MWh in `config.patex.yaml`): subtracted from the fuel cost of the PatEx countries'
  `gas production` on top of the tie-break (`add_domestic_gas_netback`). Why: with the
  tie-break alone, domestic gas was only 0.2 EUR/MWh cheaper than imports, which are
  uncapped at every node, while crossing a border costs more (pipeline compression
  electricity, e.g. RO -> BG 0.004 MWh_el/MWh x ~83 EUR/MWh = 0.33 EUR/MWh): EU fields
  produced only their own country's use (2030, run -ens-oil: 243 of 360 TWh of caps;
  RO 57 of 136, DK 30 of 48). The fuel price (technology-data v0.15: World Bank "Natural
  gas, Europe" and TYNDP 2024 commodity prices) is a delivered hub price: it includes
  what importers pay to bring gas into the EU grid, which a domestic field avoids. So
  domestic gas is valued at the hub price minus those costs (netback); adding the
  tariffs to the imports instead would count them twice. Official figures (ACER;
  `data/gas_import_tariffs/`, README there): LNG terminals, bundled unloading + storage
  + regasification 0.50-2.90 EUR/MWh and entry into the national network 0-0.6 EUR/MWh
  (*Analysis of the European LNG market developments*, 2024 Market Monitoring Report,
  para 105, tariffs of 2023); cross-border transport (entry + exit, yearly products)
  about 0.25-1.75 EUR/MWh in gas year 2024/25, up 40 % since 2020/21 (*Capacity use and
  booking trends in European natural gas markets*, 2025, para 37 and Figure 12). No
  official tariff found for the entry points from non-EU countries (Norway, Algeria,
  TAP). 1 EUR/MWh lies in the lower-middle of both ranges (LNG is about half of the
  EU's extra-EU gas imports in 2025): conservative, since tariffs recover fixed costs
  and a field's real operating cost is well below the hub price. Only the PatEx
  countries: Norway's and the UK's gas is an import for the EU (in the hub price); their
  caps bind anyway. Expected effect: fields with spare cap (RO, DK) supply neighbours
  while the netback exceeds the compression cost of the route. HU (156 MW of fields in
  the network for a 16.8 TWh cap, GEM extraction tracker) and HR (no field) cannot
  produce more: a separate capacity fix.
- **Domestic gas field capacity** (`domestic_gas_capacity_fit`, user 2026-12-14; default
  false, true in `config.patex.yaml`; `fit_domestic_gas_capacity`, called before the
  discounts so new fields get the tie-break and the netback): the `gas production`
  capacity of each PatEx country becomes at least its domestic gas cap / 8760 h. Why:
  PyPSA-Eur takes field capacities from the Global Energy Monitor's gas field tracker,
  which lists only the large fields; the caps come from measured production (Eurostat
  `nrg_bal_c` PPRD G3000) on the official trajectory, so they are the reliable figure.
  Without the fit, Hungary had 156 MW of fields (1.4 TWh/year at most, against
  15.2 TWh produced in 2024) and Croatia, Czechia, Slovakia, Belgium, Bulgaria, Spain,
  France, Greece and Slovenia none: their caps could never bind (2030 run -ens-oil:
  HU 1.4 of 16.8 TWh, HR 0 of 3.5). Flat production over the year (load factor 1) is
  the smallest capacity that reaches the cap: gas fields run baseload and storage
  covers the seasonal swing. Existing fields are scaled up together; a country without
  one gets a generator on its first gas bus at the gas fuel cost. A capacity is never
  lowered, so production stays bounded by the cap only (2030: HU 156 -> 1 918 MW,
  HR 395 MW new, CZ 86, SK 27, the others under 20 MW).
- **Tie-break kept on uncapped pool fuels** (user, 2026-12-07; `import_limits.
  uncapped_pool_tie_break`, default false, true in `config.patex.yaml`; `solve_network.
  add_supply_limits_per_fuel`): the transit tie-break on the pool flows (x, y, above)
  was only built with a cap on that fuel. With oil and coal uncapped, the world-market
  import copies of the EU, CH, GB and NO (`split_pooled_supply`: identical generators
  on the one EU-wide bus, same price) were interchangeable and the solver chose one
  arbitrarily: S2-enhanced EU28 pkl1203-hec, all of the EU's world oil through the `EU`
  copy in 2030 (4815 TWh) and through `CH` in 2035 (3519 TWh, passed on to the EU) and
  2040 (1302 TWh). No cost effect, but the imports and self-sufficiency per region
  were arbitrary. Now the pool flows of every fuel in `uncapped_imports` that is on a
  pool (oil, coal) carry the same 0.01 EUR/MWh: each region imports for itself; NO's
  production still flows to the EU (its 0.1 EUR/MWh discount is larger).
  Why one copy rather than another: the copies differ only by PyPSA-Eur's cost noise
  (~1e-4 EUR/MWh), well below the 0.01 EUR/MWh tie-break.
- **Runs solved without it**: `PATEX_PyPSA/scripts/correct_pool_origin.py <pypsa-eur>
  <run>` (2026-12-08, user) moves the copies' dispatch afterwards to where the tie-break
  puts it: each outside country's copy supplies its own net annual draw from the pool
  (hourly profile = its hourly net draw), the EU's original the rest; where the world
  import is smaller than the outside draw (coal, supplied by domestic production) the
  copies share it in proportion. The copies are on the same bus and extendable at zero
  capital cost, so no balance changes (`p_nom_opt` follows the new peak); the objective
  only by the cost noise. Originals kept as `solved_<h>_before_pool_correction.nc`;
  `n.meta["pool_origin_correction"]` marks a corrected network. Checked on the -hpt-tb
  run (solved with the tie-break): the script reproduces the solver's allocation
  (< 0.001 TWh), and the corrected -hpt imports table equals -hpt-tb's. Applied to
  `…-pkl1203-hpt`. Its `csvs/` (make_summary) still hold the uncorrected split.
- Log lines: `import_limits.uncapped_imports:`, `PatEx countries' production
  projections <h>`, `import_limits: transit tie-break on the <fuel> pool flows`;
  constraints `domestic limit gas <ct>` per PatEx country, `domestic limit oil EU`,
  `domestic limit coal EU`.

- **Share of GB / NO oil going to the EU** (`export_shares`, CSV
  `data/fossil_export_shares.csv`, user 2026-12-03): a non-PatEx country's net flow
  into the EU-wide oil pool, minus its own green liquids (Fischer-Tropsch,
  electrobiofuels, biomass to liquid, its bioliquid and synthetic-oil imports: not
  limited), is at most share × its oil production; the rest of its crude is sold
  outside the model (Norway and the UK export crude worldwide). Share = EU27 crude
  imports from the country (Eurostat `nrg_ti_oil`) / its crude production (Eurostat
  `nrg_cb_oil`; UK after 2019: NSTA), sum of 2023 and 2024: NO 0.735, GB 0.771, held
  constant. The 2010-2021 share was 42-58 % (NO) and 46-56 % (UK); the step to ~75 %
  came with the EU embargo on Russian crude (December 2022), while Norway's output was
  rising, so it reflects the EU's current preference for these suppliers, not a share
  that grows as their production falls. Net pool flows cannot tell Norway -> UK from
  Norway -> EU trade, so the cap also covers Norway's crude to the UK (Eurostat has no
  UK imports by partner after 2020). Gas: no share (nearly all exports go to modelled
  countries; Hammerfest LNG is the exception). Constraint `GlobalConstraint-export share
  oil <ct>` (dual in `mu`).
- **Share on the production cap, shares by origin** (`export_share_basis: cap`, CSV
  `data/fossil_export_shares_origin.csv`, user 2026-12-10, file deleted; replaced the same day by the
  surplus basis below).
  With the production basis (default, runs before 2026-12-10) the share of the country's
  crude sold to the world market has no outlet in the model: the country produces only
  its own oil use / (1 - share), so its exports follow its own oil use (-ens-oil 2030:
  Norway produced 325 of its 951 TWh cap and sent 239 TWh to the EU). With `cap` the net
  flow is limited by share × the horizon's domestic cap (`domestic limit oil <ct>`), a
  constant: Norway sells up to that, at the discounted production price, whatever its own
  use. **Share = EU27 imports of the country's crude oil and NGL by country of origin /
  its crude oil and NGL production**, sum of 2023 and 2024: **NO 0.697, GB 0.717**. Why
  by origin: the joint IEA / Eurostat oil questionnaire records crude oil and NGL by
  country of origin and refined products by country of consignment (refining and
  re-export hubs such as GB and CH); crude by origin is the one standard measure of "oil
  produced in the country that reaches the EU". The same definition is used in the
  report's statistics column and in its attribution of the model's flows (fork
  `docs/reporting.md`). Data: Eurostat `nrg_bal_c` imports of `O4100_TOT` and `O4200`
  (GWh NCV) of each EU27 country × the partner's share in `nrg_ti_oil` (tonnes, per
  siec); production NO `nrg_bal_c` `PPRD`, GB DUKES 2026 table 1.1 primary oils × 0.95.
  Built by PATEX_PyPSA `scripts/build_export_shares_origin.py`. (A net-trade variant,
  `data/fossil_export_shares_net.csv`, deleted, mixed product consignment into the numerator and
  was dropped the same day.) A run solved with the production basis can be moved to this
  limit without a new solve (`scripts/correct_export_share.py`: the extra production
  replaces the EU's world oil import on the same bus, at -0.1 EUR/MWh;
  `n.meta["export_share_correction"]`).
- **Share on the surplus, shares by destination** (`export_share_basis: surplus`, CSV
  `data/fossil_export_shares_destination.csv`, user 2026-12-10; on in
  `config.patex.yaml`). Security view: what a country sends to the EU is its surplus, not
  the barrels it ships (a net importer shipping crude to the EU replaces it with its own
  world imports). Net fossil flow <= f × (cap - D), D its own fossil oil use, **f = the
  country's oil exports going to the EU27 / its total oil exports** (crude and products,
  2023 + 2024): **NO 0.727** (its own `nrg_te_oil` declarations, tonnes), **GB 0.829**
  (mirror: EU27 `nrg_bal_c` imports x GB's share in their `nrg_ti_oil` / DUKES 2026
  table 1.1 exports of primary oils and petroleum products). Written on production,
  f P - (1 - f) W + (1 - f) net <= f cap (P production, W its located world-market
  copies), so that a net importer (D > cap: GB) is not forced to draw from the pool; the
  `cap` limit (net <= f cap) stays and bounds re-exports of W. The report's statistics
  apply the same rule (surplus × this share, 2024; `docs/reporting.md`). Built by
  PATEX_PyPSA `scripts/build_export_shares_destination.py`; `correct_export_share.py`
  moves a solved run to these limits. Why not by origin: crude by origin counts who sells
  a barrel, not who frees it; the model's flows had to be relabelled to match it.

### World-market import prices (2026-12-10)

Option `import_limits.import_prices` (CSV `data/import_prices.csv`, on in
`config.patex.yaml`; user, 2026-12-10): the prices of PyPSA-Eur's world-market imports
(`sector.imports`) per horizon, linear between the years given, instead of upstream's flat
`sector.imports.price` (H2 74, NH3 97, methanol 121 EUR/MWh, no source given). Values:
Hampp, Düren, Brown (2023), *Import options for chemical energy carriers from renewable
sources to Germany*, PLOS ONE 18(2) e0281380, S7 Table (levelised cost of energy delivered
to Germany, EUR/MWh LHV), **10 % p.a. WACC**: the paper's reference case, after IRENA's
10 % for non-OECD countries; 5 % is its optimistic sensitivity, and would finance an
exporter's plant more cheaply than PyPSA-Eur's 7 % for plants in Europe. **H2 by pipeline
from Morocco** (user); **NH3 and methanol by ship from the cheapest exporter** of the
table (Argentina; Saudi Arabia for methanol in 2050). The paper's costs are EUR2015 (its
cost inputs); technology-data v0.15.0 gives monetary values in EUR2025, so × 1.2876 (euro
area HICP, Eurostat `prc_hicp_aind` CP00 EA20, 2025 / 2015 = 128.76 / 100.00).

| EUR2025/MWh | 2030 | 2040 | 2050 |
|---|---|---|---|
| H2 (pipeline, Morocco) | 115.4 | 90.6 | 77.5 |
| NH3 (ship) | 122.2 | 102.4 | 89.9 |
| methanol (ship) | 168.5 | 140.7 | 120.8 |

Other sources checked (copies in `data/import_prices/`, README there): Fraunhofer HYPAT
final report 2024, hydrogen imports to Europe 3.5-6.5 EUR/kg in 2030, 2.5-3.5 (elsewhere in
the report 2.5-4.5) EUR/kg in 2050 (a high case); European Hydrogen Backbone 2022, North
Africa corridor production 2.1-3.8 EUR/kg in 2030, 1.4-2.8 in 2040; IRENA Innovation
Outlooks: renewable ammonia USD 475-950/t in 2030, 310-610 in 2050 (production, shipping
+45-100 USD/t), e-methanol USD 410-750/t in 2030, 250-630 in 2050 (production, Table 24).
Overlay `…-ens-oil-sur-imp`: H2 and NH3 imports without PatEx's cap
(`uncapped_imports`).

**Prices aligned with the model's costs** (CSV `data/import_prices_aligned.csv`, overlay
`…-ens-oil-sur-imp-al`; user, 2026-12-11). Why: Hampp's chains use technology-data v0.4.0
(electrolysis 450 / 300 / 250 EUR2015/kW in 2030 / 2040 / 2050), while the model's own
electrolysers use v0.15.0 (1886 / 1509 / 1257 EUR2025/kW, after technology-data PR #129,
"private communications; IEA"): imports then win partly because the same machine is
assumed four to five times cheaper abroad. Method (PATEX_PyPSA
`scripts/build_import_prices_aligned.py`): Hampp's optimal designs (installed capacities
from hourly renewable profiles at the exporter's sites; Zenodo 7293102 `results.csv`, CC
BY 4.0) are kept and every component is re-costed with v0.15.0 (investment, lifetime,
FOM), at the model's cost of capital (7 %, PyPSA-Eur's default; 4 % for pipelines, as
`network_costs`), and with the model's lower electrolyser efficiency (renewables,
batteries and electrolysers scaled by 0.68 / 0.6217 in 2030, 0.715 / 0.6532 in 2040,
0.75 / 0.6994 in 2050). For H2 by pipeline only the leg outside the EU is kept: Hampp's
Morocco -> Germany route is 4,564 km, of which his Spain -> Germany length (2,193 km) lies
inside the EU, where the model builds its own H2 network from the entry point; the price is
per MWh at the EU border (no losses on the EU leg, 2.1 %/1000 km). Any design is a feasible
plant, so the price of a horizon is the lowest over Hampp's designs (2030 / 2040 / 2050, WACC
10 % and 5 %), an upper bound of the optimum with our costs. The lowest is the 2030 design for
all three chains: with a cheap electrolyser Hampp's 2040 Morocco plant switches to solar with
twice the electrolysers at a 34 % load factor, a poor design at our electrolyser cost. Check
of the method: re-annualising Hampp's 10 % designs at 5 % gives his own re-optimised 5 % results
within 0.1 % (median of 72 chains, at most 3.7 %).

| EUR2025/MWh LHV, at the EU border | 2030 | 2040 | 2050 |
|---|---|---|---|
| H2 (pipeline, Morocco) | 141.7 | 115.0 | 96.3 |
| NH3 (ship, Argentina) | 155.0 | 128.5 | 108.0 |
| methanol (ship, Argentina) | 198.4 | 166.2 | 142.1 |

Comparison: Genge & Müsgens (2025, arXiv; 7 % WACC, electrolysis ~800 EUR/kW) NH3 at the EU
border 141 / 123 EUR2023/MWh in 2030 / 2040; H2Global's first award (Fertiglobe, Egypt, July
2024, deliveries 2027-2033) 1,000 EUR/t NH3 delivered (~193 EUR/MWh); HYPAT (2024) H2 imports
3.5-6.5 EUR/kg in 2030 (105-195 EUR/MWh); Egli et al. (2025, Nature Energy) African H2 to
Rotterdam 4.3-5.0 EUR/kg (129-150 EUR/MWh, WACC 10.6 % and more). Copies in
`data/import_prices/review_2026-12-11/` (README there).

**Cost of capital per exporting country** (CSV `data/import_prices_country_coc.csv`,
overlay `…-ens-oil-sur-imp-cc`, replaces `-imp-al` as the green-imports run; user,
2026-12-14). Why: with 7 % everywhere an Argentine or Egyptian plant (both Caa1, country
risk premium 9.71 % in Damodaran's January 2026 table) is financed like one in Europe, and
the NH3 import price came from that small margin. Same method as above, but the assets in
the exporting country (renewables, electrolysis, synthesis, storage, liquefaction, ship
loading) at 7 % **plus the country's premium over Germany**: Hatton, Staffell, Jansen,
Oluleye, Hawkes (2025), *Historical and future projected costs of capital for ten energy
technologies across 176 countries*, Scientific Data 12, 1912 (Zenodo 17076925, CC BY 4.0),
projected 2030 cost of capital, mean of solar and onshore wind. Both rates come from the same
method and hard currency, so the gap is a country-risk spread with no inflation difference:
it adds to the model's real 7 % (scaling instead, 7 x country / Germany, gives the same within
0.1 point). Hydrogen plants carry a technology premium too, but so do the model's own
electrolysers at 7 %: only the country spread is added. Ships and import-side assets 7 %,
pipelines 4 % (the model's rate for its own H2 network; Morocco's 2040 H2 would be 138.2
with its pipeline leg at the country rate). Resulting rates: Argentina 19.3 %, Egypt 15.1 %,
Morocco 9.1 %, Saudi Arabia 8.3 %, Australia 7.0 % (same as Germany in Hatton).
Egypt's pipeline is now also cut at the EU border: Hampp gives no route, so entry through
Greece, GR -> DE measured as Hampp measures (country centres 39.07N 21.82E and 51.16N
10.45E, great circle x 1.4 = 2,253 km; the same method gives 4,486 km for EG -> DE, Hampp
4,413). At one rate for all, Egypt's H2 would have been the cheapest (100.6 EUR2025/MWh in
2040, Morocco 115.0); with country rates Morocco is (Egypt 161.9). Cheapest non-EU exporter
per carrier, by the mean over the horizons (all exporters:
`data/import_prices/aligned_all_exporters.csv`, untracked):

| EUR2025/MWh LHV, at the EU border | 2030 | 2040 | 2050 |
|---|---|---|---|
| H2 (pipeline, Morocco, 9.1 %) | 162.2 | 131.7 | 110.4 |
| NH3 (ship, Australia, 7.0 %) | 184.4 | 153.3 | 129.7 |
| methanol (ship, Australia, 7.0 %) | 239.1 | 199.9 | 171.6 |
| *next cheapest NH3: Saudi Arabia (8.3 %)* | 211.7 | 172.8 | 143.8 |
| *NH3 Argentina (19.3 %), Egypt (15.1 %)* | 310.1 / 299.7 | 257.6 / 243.8 | 217.0 / 202.7 |

Other country rates, same comparison: IRENA (2023), *The cost of financing for renewable
power*, appendix Fig. A1 (2021): Argentina 13.8 %, Egypt 8.8 %, Morocco 6.7 / 6.1 % (solar /
onshore wind), Saudi Arabia 6.2 %, Australia 2.9 %, Germany 1.3 %: Australia again cheapest
for NH3 (171.4 in 2040); for H2 Egypt (157.1) and Morocco (159.8) about level, both above
Hatton's Morocco price. Egli et al. (2025, Nature Energy):
Morocco 10.6 %, Egypt 13.6 % (commercial). The H2Global award for Egyptian ammonia (~193
EUR/MWh, deliveries 2027-2033) lies between Egypt's 7 % and country-rate prices. Copies:
`data/import_prices/wacc/` (README there).

**Sensitivity of the import prices** (user, 2026-12-14): overlays `…-imp-cc-{m20,m10,p10,p20}`,
the H2 and NH3 prices of `-imp-cc` × 0.8 / 0.9 / 1.1 / 1.2 in every horizon, methanol
unchanged (`data/import_prices_country_coc_h2nh3_<case>.csv`, `build_import_prices_aligned.py
--scale H2=<f> --scale NH3=<f>`). Imported H2 enters the H2 buses of its entry nodes and is
ordinary hydrogen there (Haber-Bosch may use it); H2 and NH3 move together, so making NH3 from
imported H2 stays dearer than importing NH3 in every case.

### Domestic oil depletion (2026-12-09)

Option: `import_limits.production_projections` as a list, with
`data/oil_production_projections.csv` next to `data/fossil_production_projections.csv`
(run overlay `…-pkl1203-hpt-tb-ens-oil.yaml`; user, 2026-12-09). Without it EU crude
production stays at Eurostat 2023 (219 TWh, `PPRD` O4000XBIO) in every horizon, although
the fields deplete. With it the cap of the PatEx region = Σ over countries of Eurostat
2023 × value(h) / value(2023), by the hierarchy below (rows in TWh: 2023 and 2024 =
Eurostat; projections scaled to Eurostat 2024 by each source's own 2024 or 2025 actual).

1. **National field-by-field forecasts** where the agency publishes one:
   - DK: Energistyrelsen, *Ressourceopgørelse og prognose 2025* (4 Sept 2025), expected
     course ("forventede forløb": reserves + risk-weighted contingent resources; the
     operators' cessation dates, licence expiry, North Sea Agreement end in 2050). Table 5
     for 2025-2029, the 6.4 mio m³ peak in 2030 (text p. 15), 72.6 mio m³ in total to
     2050 (table 8). Its yearly values after 2030 are only in a chart; the yearly shape
     is taken from KEFM's *KF26 Forudsætningsnotater, tal bag figurer* (Sept 2026, fig.
     2.2, built on ENS's forecast) scaled by 0.791 so that 2025-2050 = 72.6 (KF26 itself
     sums to 83.9 = ENS's "possible course", with technological and exploration
     resources). Ratio to 2024 production 3.7 mio m³: 1.73 (2030), 0.92 (2035), 0.61
     (2040), 0 (2050).
   - NL: NLOG / TNO, *Natural Resources and Geothermal Energy in the Netherlands, annual
     report 2024* (2025), Annex E, expected supply from reserves (operators' profiles,
     PRMS median; 7.2 mio Sm³ in total to 2040): 0.4-0.5 mio Sm³ a year to 2040, 0
     after (the reserves are produced by 2040; NLOG's forecast stops there).
     Contingent resources (development pending, 7.8 mio Sm³) are left out.
2. **Decline from official 2P reserves** (proven + probable, i.e. the median estimate
   of fields producing or decided) where no forecast is published: production falls
   exponentially at rate P/R, so that cumulative production equals the reserves
   (P(t) = P₀ e^{−(P₀/R)(t−t₀)}):
   - IT: UNMIG databook 2026, reserves at 31.12.2025 P1 76,952 + P2 42,079 kt,
     production 2025 3,886.5 kt (R/P 30.6 y). Check: Italy's PNIEC 2024 (table 90)
     gives 0.89 / 0.71 of 2022 in 2030 / 2040, this method 0.85 / 0.61 of 2025.
   - DE: BVEG, sichere + wahrscheinliche Reserven 21.1 Mt (31.12.2024), Förderung 2024
     1.62 Mt (R/P 13.0 y).
   - PL: PIG-PIB, resources at 31.12.2025: "zasoby przemysłowe" 8,191.8 kt (the part
     of the economic resources recoverable under the deposits' development plans: the
     analogue of PRMS reserves; the economic resources A+B+C are 18,781 kt), production
     2025 770.3 kt (R/P 10.6 y).
   - HU: SZTFH, *Magyarország ásványvagyona 2025*, table 1: conventional crude oil
     recoverable 26,737.1 kt (1.1.2025), production 2024 1,056.2 kt (R/P 25.3 y).
   - HR: Ministry of Economy, *Energija u Hrvatskoj 2024*, tables 3.1.1-3.1.2: 2P oil
     3,877.3 + condensate 275.0 thousand m³ (2024), production 541.3 + 39.0 thousand m³
     (R/P 7.2 y).
3. **Other producers** (RO, AT, FR, CZ, GR, LT…; no official reserve figure found, or
   not legible): the pooled P/R of group 2 (Σ production / Σ reserves, HR at 0.85 t/m³:
   R/P 22.8 y) from 2024, as `EU27` oil rows (the default trajectory of countries
   without own rows).

EU total of the cap (TWh): 219 (2023), ~191 (2030), ~104 (2040), ~48 (2050).

Why: oil had no depletion while gas had official projections; the EU Reference
Scenario 2020 (PRIMES) starts ~30 % above today's production (EU27 2025 24.5 Mtoe vs
Eurostat 2023 18.8; DK 6.9 vs 3.0, NL 1.7 vs 0.7) and its production is a policy-scenario
input, not a depletion assessment. Reserves-based paths use the official reserve
categories (2P = what DK and NL call reserves); contingent and prospective resources
are left out (DK's expected course includes its own risk-weighted share). The cap sets
where the EU's oil comes from (oil imports are uncapped): it moves the self-sufficiency
indicators, not the CO2 or the oil volume. Downloaded documents:
`data/fossil_production/oil_projections/README.txt`, `…/oil_reserves/README.txt`.

Implementation: `prepare_sector_network.production_projection_factors` reads every file
of the list (duplicate country / fuel / year rows are an error).

Implementation: `patex_supply_limits` returns `{fuel: {region: TWh}}` (the PatEx region
keyed "EU:c1,c2,..."); `split_pooled_supply` copies the pools' supply per outside
country;
`add_supply_limits` writes one constraint per region where the fuel's components are
located per node (`carrier_attribute` "fuel|countries"), else one summed cap;
`solve_network.add_supply_limits_per_fuel` sums the components in the region and the
gross pipeline inflow (`PIPELINES`). Without non-PatEx countries nothing changes (one
region).

Oil import cap scope (audit #16, 2026-11-19): PatEx's crude imports include crude refined
for exported products, while the model's oil demand is domestic use only, so the oil cap
is looser than PatEx's domestic need (the refinery scope difference of the CO2 target).
Not binding in the NWE −90 % or EU28 −80 % runs (fossil oil duals ≈ 0): left as is, to
revisit if it binds.

District heating: the share of heat demand and the network loss rate come from PatEx
([buildings.md](buildings.md)).

## Nuclear fleet (`nuclear_fleet`, T34)

A standalone option of this fork (works without PatEx; default off). Upstream PyPSA-Eur
has three problems with nuclear in sector runs: every country's nuclear is both an
electricity `Generator` (no build year, infinite lifetime: never retired, e.g. Belgium's
4.1 GW kept to 2050) and a sector `Link` from `EU uranium` (the same plants twice); the
uranium bus has no supply, so the links cannot run; and powerplantmatching (0.8.1) is out
of date (closed Belgian units without end date, missing British units, gross capacities).

With the option, at every planning horizon (after the brownfield step) the nuclear
generators and links are replaced by one Link per reactor of `data/nuclear_fleet.csv`
(uranium → the AC bus whose onshore region contains the site, else the nearest AC bus
of the country; cost-data efficiency, VOM and fuel), with a
uranium supply at the cost-data fuel price. Rules per reactor and horizon `h`:

- retirement year = official end date (law, government or regulator decision, licence,
  operator's announced closure), else commissioning year + `default_lifetime`;
- one extension of `extension_years` (10) after it, unless the official end date is
  already an extension (`end_date_includes_extension`, e.g. Doel 4 / Tihange 3 2035,
  Borssele 2033, Krško 2043, Paks 50 years, the British AGRs, Almaraz 2030);
- usable at `h` if its retirement year after extension is more than `min_remaining_years`
  after `h` (fork default 4; `config.patex.yaml`: 0, i.e. any reactor still running after
  `h`); reactors under construction from their expected grid connection;
- in its extension (`optional_extension`): `true` (default) the model decides whether to
  keep it (extendable up to its capacity, never more than it kept at the previous
  horizon); `false` it is kept at full capacity (fixed) to the end of its extension;
- every reactor pays the cost-data fixed O&M; one in its extension also pays the
  extension investment `extension_investment` (EUR/kW_e) annualised over
  `extension_years` at the cost data's nuclear discount rate (7 %); with fixed capacity
  this changes the reported costs (`n.statistics.capex`, `make_summary`, pypsa2html),
  not the solution;
- must-run (`must_run_margin`): `p_min_pu = p_max_pu − margin`, `p_max_pu` = the country
  availability of `conventional.nuclear.p_max_pu` (weather year), as PyPSA-Wal.

Nuclear scenario S3 (user, 2026-11-19, of four computed outside the model: S1 official
end dates only, S2 + reactors under construction, S3 + one 10-year extension, S4 +
planned new build): official end dates, reactors under construction from their expected
grid connection, one extension, no new build (nuclear is not extendable). This is the
configuration above (since 2026-11-23 without the 4-year rule, below).

Why every reactor runs its whole extension, `config.patex.yaml` (audit #11, user
2026-11-19): with a free choice the LP kept fractions of reactors (2030 NWE run, 31
French 900 MW units in extension: none kept whole, 25 trimmed by 1–10 % to lower the
must-run floor, 6 cut deep, e.g. Cruas 3 65 of 915 MW). A unit decision would need
integers (MILP: no prices without a second solve). Whether reactors get an extension is
a scenario choice (nuclear scenarios S1–S4), not the model's. With 10-year horizons and
10-year extensions a reactor is in its extension (retirement year ≤ `h` < retirement
year + 10, with `min_remaining_years` 0) at one horizon at most, so the myopic "cannot
come back" rule never binds.

No minimum remaining operation (user, 2026-11-23): until then a reactor was left out of a
horizon when its extended end fell within 4 years after it (5 until 2026-11-07), e.g. the
French 900 MW units ending 2041–2044 were absent from 2040 although they run that year.
`min_remaining_years: 0` in `config.patex.yaml` counts every reactor that still runs after
the horizon year. Fleet from `data/nuclear_fleet.csv` (net GW, EU28 + CH + NO modelled
countries), rule 4 → 0: 2030 98.3 → 100.5 (CH, HU, NL units ending 2032–2034), 2040
54.5 → 79.1 (26 units ending 2041–2044: FR +19.0, SE +2.3, CH +1.2, ES +1.0, SI +0.7, SK
+0.5), 2050 18.4 → 22.4 (FR +3.9, units ending 2051–2053). Each horizon stands for a
single year in the myopic run, so a reactor running in that year belongs to it; the
extension investment is still annualised over the whole 10-year extension.

Why 737 EUR/kW_e for one extension: OECD NEA, *Projected Costs of Generating Electricity
2020 Edition* (IEA/NEA, Dec. 2020), §8.2.2 and Table 8.1: overnight LTO investment of
light-water reactors USD 450–950/kW_e (central 700), USD 2018, conservative (all plant
enhancements counted as LTO, 5 % contingencies), for a 10- or 20-year extension; same
range in NEA, *Long-Term Operation of Nuclear Power Plants and Decarbonisation
Strategies* (NEA No. 7524, 2021; Swedish fleet about USD 440/kW_e). Cross-check: IEA,
*Nuclear Power in a Clean Energy System* (2019), p. 26: USD 0.5–1.1 bn per GW, a survey of
EU operators about USD 650–700 M per GW, 10–20 years. Conversion: USD 700 / 1.18095 USD
per EUR (ECB reference rate, 2018 annual average, series EXR.A.USD.EUR.SP00.A) × 128.75 /
103.56 (Eurostat HICP euro area, annual average index, `prc_hicp_aind`, 2025 / 2018) =
737 EUR2025/kW_e (range 474–1 000), the cost data's currency year (technology-data
v0.15.0 nuclear investment: 2025). Annualised over 10 years at 7 %: about 105 EUR/kW_e/a,
on top of the fixed O&M (137 EUR/kW_e/a, 1.27 % of the new-build investment, Lazard
2023). Spreading over 10 years an investment that can buy 20 is conservative. Not used:
the French Grand Carénage (Cour des comptes, *La maintenance du parc électronucléaire
d'EDF en France*, Nov. 2025: EUR2022 100.8 bn for 2014–2035) mixes LTO with recurrent
maintenance, post-Fukushima work and uprates over two periodic reviews.

Why the region and not the nearest bus point (2026-11-18): with bidding zones a coastal
site can be nearer to an island zone's point than to its own mainland zone's (Asco and
Vandellos in Tarragona went to the Balearic zone, Torness in Scotland to Northern
Ireland). Sites outside every onshore region (Loviisa, on an island) keep the nearest
bus.

Why: user's rules (2026-11-07): every country can use its installed nuclear, one 10-year
extension, not used within 4 years of its end (5 until 2026-11-07; rule dropped
2026-11-23, above); default lifetime 50 years where no official
end date or lifetime exists (France's regulator allows operation 10 years after each 4th
periodic review, i.e. to about 50 years for the 900 MW fleet; no country sets a legal
lifetime); dates that are already an extension get no second one.

Data (`data/nuclear_fleet.csv`, `scripts/update_nuclear_fleet_from_pris.py`): units in
operation, suspended or under construction, with status, net MW and grid connection year
from IAEA PRIS (JSON interface of the PRIS Analytics app, `pris-stats.iaea.org`, accessed
2026-11-07; raw snapshot `data/nuclear_pris.csv`, all units and statuses); official end
dates with their basis and source per row from national decisions, regulators and
operators (PRIS has none); site coordinates from powerplantmatching 0.8.1. Units under
construction keep an expected grid connection year from the operator or government
(Hinkley Point C 1 2030 per EDF, unit 2 2031 assumed; Paks 5 2032; Mochovce 4 2026, grid
connection reported in October 2026 while PRIS still lists it under construction).
Sizewell C is not under construction in PRIS. Uncertain end dates: Spain's Ascó II and
Vandellòs II (no official date, default lifetime used), Belgium (2003 law repealed in May
2025; legal end date 2035, 2037 or 2045 in a draft, 2035 kept), Romania's licences.

## Existing fossil plants: closure age (`existing_lifetime`, user, 2026-12-02)

A standalone option of this fork (works without PatEx; default off; on in
`config.patex.yaml` and `config.existing2025.yaml`). Upstream's `add_existing_baseyear`
dates the closure of a plant of `powerplants.csv` without `DateOut` at `DateIn` + the
cost lifetime of its technology, and drops it once that year is past. For gas that
lifetime is 25 years (CCGT and OCGT in technology-data, from the Danish Energy Agency
catalogue): the technical lifetime of a *new* plant, not the age at which plants close.
Only 11 of the 7 027 gas units of powerplantmatching (7 GW) have a `DateOut`, so for gas
the rule alone decides the fleet. With the option, `existing_lifetime.lifetime` replaces
the cost lifetime for that estimate only (new plants keep the cost lifetime; reported
`DateOut` kept): CCGT and OCGT 37 years.

**Why 37 years.** Tong et al. (2019), "Committed emissions from existing energy
infrastructure jeopardize 1.5 °C climate target", *Nature* 572, 373-377, Methods: the
global average age of retired gas-fired units is 37.1 years (coal 35.9, oil 33.9),
from unit-level data. Other observed values are higher (US EIA, Today in Energy,
13 Dec 2011: retired gas units 48 years on average). The European fleet confirms that
gas plants run well past 25 years: Ember counts 231-243 GW of gas capacity every year
from 2015 to 2025 (EU27 + GB NO CH), while powerplantmatching has 20 GW commissioned in
the 1970s still listed.

Gas fleet of the 28 modelled countries from powerplantmatching (GW, CCGT + OCGT, units
in service in the year):

| closure age | 2025 | 2030 | 2035 | 2040 |
|---|---|---|---|---|
| 25 years (upstream) | 151 | 108 | 57 | – |
| **37 years** | **189** | **185** | **154** | **123** |
| 40 years | 192 | 187 | 170 | 145 |
| none (no retirement) | 225 | 224 | 219 | – |
| Ember 2025 (statistics) | 243 | | | |

Even without any retirement the database misses ~18 GW of gas units against Ember (small
units, gas CHP). Coal and lignite are hardly affected (71 % of the units have a reported
`DateOut`, national phase-outs). Biomass and oil plants keep the cost lifetime: their gap
to statistics comes from units missing in the database (biomass 25 GW listed vs 38 GW in
Ember), not from the closure rule. Code: `estimate_date_out` in
`scripts/add_existing_baseyear.py`, `scripts/_existing_lifetime_config.py`; the log line
`existing_lifetime: closure age without DateOut ...` gives the units and GW concerned.

## Existing batteries (`existing_batteries`, user, 2026-12-02)

A standalone option of this fork (works without PatEx; default off; on in
`config.patex.yaml`). Upstream adds no existing battery: `add_existing_baseyear` drops
powerplantmatching's `Battery` rows, so in a myopic run every battery of 2030 was built
new. With the option, the stationary fleet of end 2025
(`data/existing_batteries/existing_batteries_2025.csv`, built by
`scripts/build_existing_batteries.py`, sources in `data/existing_batteries/README.txt`)
enters the first horizon as a fixed vintage, like the other technologies.

**Model.** Per country and carrier, `battery` (utility-scale, AC bus) and `home battery`
(residential and commercial, low-voltage bus), split over the nodes by population
(`pop_layout.csv`). For each node the extendable store, charger and discharger of the
base year are copied into a non-extendable `-2025` vintage: store `e_nom` = energy,
charger `p_nom` = power, discharger `p_nom` = power / efficiency (the power on the AC
side, the ratio that `add_battery_constraints` imposes on new batteries). Build year 2025,
lifetime 15 years for store and inverter alike (`existing_batteries.lifetime`, a typical
Li-ion warranty; technology-data has 25 years for the store and 10 for the inverter,
which would leave the stores without inverters from 2035). The fleet is there in 2030
and 2035 and gone in 2040. Code: `scripts/_existing_batteries.py`,
`scripts/_existing_batteries_config.py`; log line `existing_batteries: <carrier> ... GWh /
... GW`.

**Energy.**
- EU total and top markets: SolarPower Europe (SPE), *EU Battery Storage Market Review
  2025* (28 January 2026): EU fleet end 2025, all segments, 77.3 GWh (Fig. 6); DE 33 %,
  IT 24 %, BG, NL, ES 4 % each (Fig. 10); UK "nearing 16 GWh" (Box 1, used for GB). The
  same figures as the 2025 column of the reports ([reporting.md](reporting.md)).
- National statistics for the rest of the EU (31 % = 24.0 GWh) where they exist: PL
  (Agencja Rynku Energii, end 2025), LU (ILR statistical report 2025), SE (Statistics
  Sweden TAB6631, grid-connected batteries 2025, updated 2026-10-08), AT (FH Technikum
  Wien for BMWET, PV storage *end 2024*: no 2025 edition yet, a lower bound), FR (RTE,
  *Annual electricity review 2025*, p. 50: 1.6 GW at 31 December 2025, 140 MW of it
  diffuse), FI (Fingrid, 24 February 2026: ~980 MW of systems ≥ 1 MW + ~70 MW smaller),
  IE (Government of Ireland, late 2025: "over 800 MW of grid-scale battery storage").
- The remainder of the 24.0 GWh is split over the other modelled EU countries (BE CZ DK EE
  GR HR HU LT LV PT RO SI SK) by grid-connected PV capacity end 2025 (IRENA 2026,
  `data/renewable_capacities_2025.csv`): about 60 % of the European fleet is
  residential and commercial storage installed with PV. Cyprus and Malta, in SPE's EU but
  not modelled, are neglected.
- Outside the EU: GB from SPE (16 GWh), CH from Swissolar, *Batteriemonitor 2026* (home
  storage 2,461 MWh; ≥ 135 MWh in front of the meter), NO 0 (no public register).

**Segment** (share in `battery`): DE 16 % (Marktstammdatenregister: home storage about
80 % of the energy at end 2025, commercial 4 % in mid-2025); IT 38.6 % (Terna Gaudì,
stand-alone 6,901 of 17,857 MWh at 31 December 2025); GB 11 of 16 GWh grid-scale (Modo
Energy, Q4 2025); national figures as published (SE: class < 1 MWh as `home battery`);
others 41 %, SPE's European utility-scale share of 2025 (*European Battery Market Outlook
2026-2030*, June 2026, Fig. 9).

**Power** (energy / duration where only one is published):
- `home battery` 2.0 h: Marktstammdatenregister, additions 2025 (≤ 30 kW: 5.8 GWh /
  2.9 GW; 30 kW-1 MW: 0.243 GWh / 0.124 GW) and Italy's PV-coupled fleet end 2025
  (10,956 MWh / 5,497 MW).
- `battery`: DE 1.87 h (additions 2025 > 1 MW, 1.244 GWh / 0.667 GW); IT 3.85 h
  (stand-alone fleet, 6,901 MWh / 1,792 MW); GB 1.62 h (Modo, 11 GWh / 6.8 GW); SE as
  published (899 MWh / 898 MW above 1 MWh); FR and FI 1.0 h, the Swedish ratio, for
  fleets serving system services (RTE: "still limited to the provision of system
  services"); IE 1.1 h (EirGrid, February 2026: > 1 GW, about 1,100 MWh); 2.0 h
  elsewhere.

| | GWh | GW |
|---|---|---|
| `battery` (28 countries) | 36.7 | 20.1 |
| `home battery` | 59.2 | 29.6 |
| total (EU 77.3 + GB 16.0 + CH 2.6) | 95.9 | 49.7 |

**Checks and limits.** DE (25.5 GWh by SPE) matches the Marktstammdatenregister stock
(25.5 GWh usable, ~16 GW, end 2025); IT (18.6 GWh) is 4 % above Gaudì (17.9 GWh). The
PV split is a proxy: it gives CZ 1.1 GWh against ~2.3 GWh estimated by Aurora Energy
Research (November 2025), PT 1.7 GWh against ~20 MW of batteries reported by APREN for end
2025 (trade press, unverified), RO 1.6 GWh / 0.8 GW against ~0.6 GW / 1.1 GWh
(Transelectrica via trade press, date uncertain). AT has no utility-scale batteries in the
data (only an unverified ministry figure of ~1.1 GW). Most of these are small against the
model's battery build-out; replace them as official 2025 statistics appear.

## Wind and solar capacity limits (`renewable_limits`, T31)

A standalone option of this fork (default off; on in `config.patex.yaml`). Three rules,
each cap counting existing and new capacity of the group in the country:

| Horizon | Offshore wind | Onshore wind | Solar (utility, tracking, rooftop together) |
|---|---|---|---|
| ≤ `planned_until` (2030) | planned 2030 capacity | planned 2030 capacity | planned 2030 capacity (IRENA trend where NT+ has none) |
| later | country goal for 2050, at every horizon | JRC ENSPRESO reference potential (CH: BFE 2022; NO: proxy SE), per-node potentials scaled to it | PyPSA-Eur potential (ground PV: national cap, below) |

No build-rate limit: after 2030 the model invests up to the potentials if it pays.

**Offshore goals** (`data/offshore_wind_goals.csv`): the Member States' non-binding
offshore renewable generation goals for 2030, 2040 and 2050 under the TEN-E Regulation
(EU) 2022/869 Art. 14, as delivered on 20 January 2023 per sea basin, read in Table 1
(upper end of each range) of ENTSO-E's five TYNDP 2024 Offshore Network Development Plans
(Northern Seas, Atlantic, Baltic, South and East, South and West; values summed per
country over its basins). 2050: DE 70.1, NL 72, FR 47.5, DK 42.9, IE 35, GR 17.3, FI 12,
PL 10.9, PT 10, IT 8.5, BE 8 GW…; EU sum about 352 GW (Commission: 281–354). Sweden gave
only a 2030 goal, and GB is not a Member State: ENTSO-E's data are used for them (SE
25.2, GB 97.9 incl. Northern Ireland). Norway: the government's goal, areas for 30 GW by
2040 in all Norwegian waters (May 2022, reaffirmed 2025), used for 2040 and 2050;
ENTSO-E's figure (15 GW) covers the North Sea only, while the model can build in every
Norwegian zone, Norwegian and Barents Seas included (decision 2026-11-16, audit #3).

**Offshore class potentials** (`scale_offshore_potentials`): PyPSA-Eur's potential per
node and resource class (`p_nom_max`, 2 MW/km² of eligible sea) is kept. Where a
country's cap at the horizon is above the sum of its potentials (BE, DE, NL at the 2050
goal; in 2030 only BE, whose existing capacity is already above its cap), every class potential of the country (ac, dc, float) is
multiplied by cap / sum, before existing capacity is subtracted per class. A country
without a goal keeps PyPSA-Eur's potential and no cap (logged).

**Planned 2030 capacity** (`data/renewables_planned_2030.csv`,
`scripts/update_renewables_planned.py`): ENTSO-E / ENTSOG TYNDP 2026 scenarios, National
Trends+ (central scenario, built on the final updated NECPs 2024–2025 and the TSOs'
data), installed capacity per country used as model input in 2030 (KPI dashboard, one
sheet per country; offshore = radial + hub; GB = UK + Northern Ireland). EU27 sums equal
the scenario report: onshore 331.0, offshore 65.3, solar 647 GW (report: 652).

Solar where the dashboard leaves out behind-the-meter PV (AT, CH, HU) or has no value
(EE, NO): the recent trend (user, 2026-11-18), IRENA installed PV at the end of 2025
(all grid connections, rooftop included; IRENASTAT "Electricity statistics", 2026 H2
release, PxWeb API) plus 5 × the mean yearly addition of 2023–2025, i.e.
C2025 + 5 × (C2025 − C2022) / 3 (column `solar_source`, `--from-csv` refills only these):

| country | IRENA end 2022 (GW) | end 2025 (GW) | mean addition (GW/a) | 2030 cap (GW) |
|---|---|---|---|---|
| AT | 3.80 | 10.30 | 2.17 | 21.1 |
| CH | 4.53 | 8.79 | 1.42 | 15.9 |
| HU | 4.24 | 8.18 | 1.31 | 14.7 |
| EE | 0.52 | 0.98 | 0.15 | 1.8 |
| NO | 0.34 | 0.90 | 0.19 | 1.8 |

Without a cap the EU28 run (−80 %, 24h) built CH 92, HU 70 and AT 66 GW of solar in
2030: with solar capped everywhere else, all the extra 2030 solar went to the few
uncapped countries. IRENA's 2025 values are partly estimates (round additions). Where existing capacity is already above the planned value (e.g. BE offshore:
2.75 GW existing in PyPSA-Eur against 2.26 GW planned) no new capacity is built, with a
warning.

Implementation: `compose_network` writes one `GlobalConstraint` per country and group
(type `renewable_limit`, `carrier_attribute` = "<country> <group>", `constant` in MW);
`solve_network` holds new capacity ≤ cap − existing capacity; the dual is in `mu`. Groups:
`onwind`; `offwind-ac`, `offwind-dc`, `offwind-float`; `solar`, `solar-hsat`,
`solar rooftop`. Myopic and overnight only.

Why (user's decisions, 2026-11-09):

- offshore: PyPSA-Eur's potential (2 MW/km² of eligible sea, upstream PR #280) is below
  the capacity already installed in Belgium (3.1 GW in the BE-LU-NL run, 2.26 GW
  installed), and well below national plans in the Netherlands (56.6 vs 72 GW) and
  Germany (5.2 GW at PyPSA-Wal's clustering, vs 70 GW). JRC ENSPRESO's reference scenario
  is no better (BE 2, DE 28, FR 16 GW). The goals are the one consistent, official,
  per-country source for every EU coastal state, set by the Member States from their
  maritime spatial plans and NECPs. As in PyPSA-Wal, the national plan replaces the
  geographic potential offshore;
- offshore classes (decision 2026-11-16, audit #3): until then the per-node potential was
  lifted (`p_nom_max = inf`) in every country with a goal. With 4 resource classes the
  solver then put the whole goal in one class, near-shore AC with the best capacity
  factor: 2050, DE 69 GW in a 0.94 GW class, BE 8 in 0.41, NL 63 in 2.2, DK west 35 in
  2.1, GB 86 in 34. Fleet capital cost was that of a near-shore AC site (about 255–264
  €/kW/a against 290–314 with the capacity spread over the potential) and the capacity
  factor too high where far sites are poorer (FR 0.52 vs 0.44, IE 0.60 vs 0.53). Only
  BE, DE and NL need more room than PyPSA-Eur's potential; scaling all their classes by
  one factor is a higher build density on the same sea area (Belgian zones are built
  denser than 2 MW/km²) and keeps the class shares. Wake losses at higher density are
  not modelled (fixed `correction_factor`);
- solar: PyPSA-Eur's per-node potentials, with the national ground-PV and rooftop caps
  below;
- onshore wind after 2030: since 2026-11-27 (user, "for now") the national-law variant
  of the pypsa-wal method on European data per country, version v13 = ladder step D
  (`data/onshore_wind_potential_national_v13.csv`, config
  `renewable_limits: onshore_potential_file`; v12 the same day before it, file kept), from
  `workflow_onwind_eu/scripts/summarize_results.py` and
  `scripts/update_onshore_wind_potential.py --onwind-eu` (commands in
  `workflow_onwind_eu/README.md`, "Reproduce v13"); CY, MT: ENSPRESO; method and
  results in "Cross-check with the pypsa-wal method" below); before (audit #15, user
  2026-11-19): JRC ENSPRESO "Reference – Large turbines" per country
  (`data/onshore_wind_potential.csv`, below). Until then
  PyPSA-Eur's potential (eligible CORINE land × 3 MW/km²), checked only for BE, NL, LU
  (15.3, 46.9, 2.3 GW against ENSPRESO 18, 49, 2). Over the EU28 the two differ widely
  (PyPSA-Eur DE 488, DK 80, FI 683, SE 943, PL 419 GW; ENSPRESO 144, 55, 31, 138, 105),
  and the EU28 −80 % run built more than ENSPRESO's reference in 2040 in DK (69.9 GW), DE
  (173.8) and AT (17.1). Why ENSPRESO and not national goals: a goal says what a
  government wants to build, not how much land can take turbines; a cap at the goals
  would make the results circular (the model is to tell whether plans are enough), and
  goals are uneven across countries. ENSPRESO's reference applies each country's legal
  exclusion zones and setback distances (2016) with one method for all, and is the
  Commission's own dataset. Where its cap is below a national goal (DE: 144 GW against
  160 GW for 2040, EEG 2023) this is reported as a result, not adjusted (user: no
  exception). Offshore is different: PyPSA-Eur's potential was physically below what is
  installed, and the TEN-E goals come from maritime spatial plans;
- 2030: five years ahead most of what will stand is already decided; capping at the
  planned fleet keeps the optimiser from building a counterfactual 2030;
- 2030 values are ceilings only, not floors (user, 2026-11-18, audit #8): they are a
  realistic upper bound, not a target. CAN does not expect countries to reach their
  national ambitions by 2030 (late 2026 now), and wants 2040 to start from a
  conservative fleet. Hence TYNDP National Trends+ and, where it has no value, the
  recent IRENA trend, never national targets. The model may stay below them where they
  do not pay: e.g. in the NWE reference DE offshore 9.2 / 24.4 GW, GB 35.1 / 54.5, DK
  solar 15.2 / 25.5; in the EU28 −80 % run DE solar 195.7 / 214.9, NL 36.7 / 53.5 GW.
  2030 results thus depend on the modelled region (DE offshore at plan in EU28);
- no build rate (user, 2026-11-18): the build-up after 2030 is a result meant to inform
  the political level about the rates needed, so it is not constrained (PyPSA-Wal's
  `2 × IRENA record` rate not ported; T33 closed as not wanted). Report the implied
  yearly additions per country against the historical record.

Norway offshore in 2030 (audit #18, 2026-11-19): National Trends+ gives NO 0 GW of
offshore wind in 2030 (its NO sheet has onshore wind, 5.2 GW, so a value, not a gap),
against 3 GW in ENTSO-E's 2030 offshore data (`offshore_wind_goals.csv`). By the 2030
rule (planned fleet, never national goals; audit #8) the National Trends+ value is kept;
Norway's 30 GW goal applies from 2040.

No single-axis tracking PV (user, 2026-11-27): `config.patex.yaml` removes `solar-hsat`
from `electricity.renewable_carriers`, so utility PV is fixed-tilt `solar` only and the
paragraph below applies only to runs that keep it.

Single-axis tracking PV in the ground cap (audit #19, 2026-11-19): the ground-PV cap is
land converted at fixed-tilt density (1 ha/MW on farmland), so `solar-hsat` counts × the
land factor of upstream's own solar potential constraint
(`add_solar_potential_constraints`): `capacity_per_sqkm` of `solar` / of `solar-hsat` =
5.1 / 4.43 = 1.15, existing and new. The 2030 solar cap (a capacity plan) counts every
MW once.

Limits: the goals date from January 2023; the Member States updated them on 18 December
2024 (EU about 88 GW in 2030, about 360 GW in 2050), per-country tables not yet obtained.
The French Mediterranean and Italian/Maltese South-and-West values are read from a figure.

**Onshore wind potential** (`data/onshore_wind_potential.csv`,
`scripts/update_onshore_wind_potential.py`): JRC, ENSPRESO – Wind – onshore and offshore
(EU-28, CC BY 4.0; in line with JRC109698 *Wind potentials for EU and neighbouring
countries*, 2018; Ruiz et al., Energy Strategy Reviews 26, 2019), file
`ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX` (JRC open-data FTP), sheet "Wind Potential EU28
Full": onshore potential capacity of the scenario "Reference – Large turbines" ("current
legal requirements for exclusion zones and setback distances", 2016 onwards), summed over
NUTS2 regions and the three capacity-factor classes (CF > 15 %), hub height 100 m;
United Kingdom → GB. GW: AT 15.0, BE 18.5, BG 155.0, CZ 92.7, DE 144.1, DK 54.7, EE 27.3,
ES 1098.3, FI 31.3, FR 906.4, GB 230.0, GR 264.2, HR 53.5, HU 132.9, IE 146.5, IT 291.5,
LT 128.3, LU 1.9, LV 79.5, NL 48.9, PL 105.3, PT 101.8, RO 386.6, SE 137.7, SI 6.7,
SK 45.2. Every value is above the country's 2030 plan (ENSPRESO warns its reference can be
below installed capacity in strict regions, e.g. Austrian provinces: not the case at
country level). Where it is above PyPSA-Eur's own potential (BE, NL) the per-node
potential binds. Countries outside ENSPRESO (user, 2026-11-19): **CH 16.0 GW** from the
Swiss Federal Office of Energy, *Windpotenzial Schweiz 2022* (Meteotest, 24 Aug 2022,
§3.1 and Table 1: 4,439 turbines of 2.3–5.5 MW = 18.8 GW for 34.7 TWh/a; minus 15 % for
military, aviation and air-traffic constraints = 29.5 TWh/a, i.e. 18.8 × 29.5 / 34.7;
exclusions as ENSPRESO's reference: 500 m around residential zones, 300 m around
inhabited hectares, national protection inventories); **NO 115.5 GW**, no official
potential (NVE's 2019 national framework was withdrawn), proxy Sweden: Sweden's ratio
ENSPRESO / PyPSA-Eur (137.7 / 942.5) × Norway's PyPSA-Eur potential (790.3 GW). The JRC
also had no Norwegian setback rule and adopted 500 m from comparable countries
(JRC109698 Annex 1; Sweden's there is 1,000 m, so the proxy is on the strict side).
Balkan countries: PyPSA-Eur's potential (logged as "no cap").

**Cross-check with the pypsa-wal method** (user, 2026-11-23; `workflow_onwind_eu/`, not
read by the model): pypsa-wal's `workflow_onwind_wal` (Walloon Cadre de référence 2024
setbacks for a 4 MW / 185 m turbine, nature, landscape, flood, slope, aviation, radar;
machines placed 5 D apart in parks with the 130° open-horizon rule; 25 % allowance for
unmapped constraints) transposed to European data (GHSL R2023A, OSM, WDPA Nov 2026,
GLO-90, JRC flood RP100, OurAirports, OPERA), proxies calibrated on Wallonia (within
15 % of the Walloon workflow's own result there; method, data, calibration in
`workflow_onwind_eu/README.md`). Net GW, the same rules in every country; `walloon` =
Walloon zoning everywhere (farmland only near motorways / railways / waterways, no
natural land), `generic` = farmland, conifers and open natural land everywhere,
`no landscape` = generic without IUCN V / AONB / NSA areas, `national` = each
jurisdiction's own rules (German Land, UK nation, Belgian region, else country; user
2026-11-24): distances from settlements and from isolated dwellings, admitted forest,
landscape areas, per `national_rules` in `workflow_onwind_eu/config.yaml` with their
sources (research notes in `workflow_onwind_eu/rules_research/`). Where the law sets no
distance (noise limits or local planning: NL, Flanders, LU, IE, England, Wales,
Scotland, NO) the JRC ENSPRESO value is used; Bavaria 1 000 m instead of 10 H; forest
outside Germany conifers only; Natura 2000 excluded (user's choices):

| GW | walloon | generic | no landscape | national | ENSPRESO high restr. / reference / low restr. |
|---|---|---|---|---|---|
| BE | 8.5 | 17.1 | 17.1 | 10.5 | 1.0 / 18.5 / 24.1 |
| DE | 130.3 | 279.2 | 366.1 | 267.9 | 86.1 / 144.1 / 462.5 |
| DK | 21.9 | 64.8 | 65.0 | 9.6 | 12.6 / 54.7 / 83.0 |
| FR | 137.7 | 440.4 | 540.0 | 665.7 | 296.0 / 906.4 / 1051.2 |
| GB | 67.8 | 256.6 | 329.4 | 317.5 | 165.9 / 230.0 / 436.4 |
| IE | 16.9 | 99.6 | 99.6 | 80.2 | 70.9 / 146.5 / 163.5 |
| LU | 1.0 | 2.1 | 2.1 | 2.4 | 0.2 / 1.9 / 2.4 |
| NL | 13.3 | 16.6 | 16.6 | 30.1 | 3.9 / 48.9 / 48.9 |
| NO | 26.6 | 595.0 | 621.9 | 498.6 | (model cap: proxy SE, 115.5) |
| 8 countries without NO | 397.5 | 1176.3 | 1435.8 | 1383.9 | 636.5 / 1550.8 / 2272.0 |

Version v13 (2026-11-27, `results/eu_v13`, used as the PatEx cap after 2030,
`data/onshore_wind_potential_national_v13.csv`): distances to settlements and dwellings
re-researched for every jurisdiction (`workflow_onwind_eu/rules_research/setbacks_synthesis_2026-11-27.md`:
statute or binding plan > official guideline > national night noise limit met by a 3 x 3
park, ISO 9613-2, 106 dB(A) > default 740 m / 500 m); forest and landscape law checked
(`rules_research/forest_landscape_*_2026-11-27.md`; Hungary's landscape-protection zones
excluded). 28 countries 4 943 -> 4 732 GW (NO -66, RO -50, LT -40, FI -35 with the 1 250 m
bill, CZ -27, IT -18; SE +39 with 740 m). Restriction ladder (`results/ladder_v13`, page
`workflow_onwind_eu/ladder_page/`, data `scripts/ladder_page_data.py`), 28 countries, GW,
forest within 3 km of a main road / without road condition: A technical 10 325 / 14 216,
B + nature law 7 740 / 10 438, C + forest, landscape and zoning law 5 975 / 7 839,
D + open horizon (v13) 4 732 / 6 515, E no forest 4 175, F landscape areas everywhere and
Natura 2000 + 500 m 3 816.

Column `national`: version v12 (2026-11-27, `results/eu_v12`, all 28 countries; user
2026-11-26). Changes from v11: (1) existing wind-farm sites no longer eligible whatever the
rules (`existing_sites_m` removed: repowering under the same rules as new parks);
(2) transitional woodland-shrub (CORINE 29; in FI / SE mostly clear-cuts and regrowth of
production forest) follows the forest rule (`transitional_as_forest`: eligible only where
the jurisdiction admits some forest, within 3 km of a main road); (3) military and defence
areas excluded (`military`, `scripts/prepare_military.py`): OpenStreetMap military areas
(landuse=military; military=training_area, range, danger_area, airfield, base, ...), and
in Sweden the Forsvarsmakten 2026 stop areas for wind turbines and for tall objects, areas
needing freedom from obstacles and national interests on land (consultation zones such as
low-flying areas and weather-radar influence areas not excluded); FI, EE, DE and NO
publish no defence GIS (text rules only: FI statement radius 40 km around radars, EE
height limits within 15 km of radars, DE helicopter routes classified); (4) OpenStreetMap
dwellings in every country without an official register (`sources.dwelling_points`):
centroid of a house-sized footprint (40-500 m2, not of a non-residential type) with an
address or a residential building tag; where national address registers are imported in
OpenStreetMap (AT, CH, CZ, DE, DK, EE, LT, LU, NO, PL, SI, SK: addressed footprints 49-90 %
of the house-sized ones) the points replace the GHSL proxy, elsewhere (8-35 %) they are
added to it. Every house-sized footprint would flag farm buildings (large French turbines
within 500 m of one: 13.8 %, against a 500 m statutory distance). Attribution (v12 with one
change undone, `results/eu_v12x`), 28 countries, GW: OSM dwellings -1106 (FI
-310, PL -153, NO -111, IE -93: scattered rural and holiday houses), transitional
woodland-shrub -687 (SE -331, FI -201), military -71 (SE -57), existing sites
-21. Net GW v11 -> v12: AT 25.0 -> 14.0, BE 11.9 -> 10.5, BG 99.5 -> 94.7, CH 12.5 -> 6.1, CZ 104.1 -> 82.6, DE 297.8 -> 267.9, DK 18.6 -> 9.6, EE 108.8 -> 82.3, ES 875.4 -> 838.9, FI 720.3 -> 121.6, FR 739.5 -> 665.7, GB 370.7 -> 317.5, GR 84.7 -> 77.9, HR 39.7 -> 36.2, HU 179.0 -> 172.8, IE 181.7 -> 80.2, IT 232.5 -> 215.2, LT 169.2 -> 103.7, LU 2.3 -> 2.4, LV 206.0 -> 173.1, NL 28.9 -> 30.1, NO 630.2 -> 498.6, PL 313.9 -> 160.2, PT 149.2 -> 134.5, RO 311.3 -> 308.4, SE 926.0 -> 415.3, SI 8.9 -> 4.3, SK 26.6 -> 18.0. 28 countries 6874 -> 4943 GW (no
forest anywhere: 4341; ENSPRESO reference 4835; ENSPRESO 2 reference
1304, without GB). Large turbines on v12-eligible land (`results/turbines_v12`):
DE-NI 92 %, DE-BB 77 %, FR 85 %, ES 73 %, PL 52 % (dwellings alone 20 %: most predate
the 700 m rule), FI 26 %, SE 15 % (forest far from main roads).

v11 (user, 2026-11-26): every admitted forest type only
within 3 km of a motorway / trunk / primary road in every jurisdiction
(`forest_mainroad_m`; until v10 only conifers, and forest of every type without a road
condition in seven German Laender, FI, SE, LV); landscape protection areas excluded in
Germany (LSG, although BNatSchG 26(3) opens them until the WindBG targets are met) and
Poland (OChK), for social acceptance: 784 of 6 780 large German turbines (11.6 %) and 58 of
469 large Polish ones (12.4 %) stand in them, about half the rate their share of the land
would give. Large turbines on eligible land (rules only): DE 66.6 %, PL 67 %, FI 48 %,
SE 39 %, LV 0 % (13 turbines, peat and forest). Net GW v10 -> v11: DE 407.8 -> 297.8,
PL 394.2 -> 313.9, FI 1255.1 -> 720.3, SE 1590.8 -> 926.0, LV 232.0 -> 206.0; eligible land
DE 23.1 -> 15.4 %, PL 21.4 -> 16.7 %, FI 63.0 -> 26.4 %, SE 56.5 -> 24.7 %, LV 63.6 ->
47.7 %. 28 countries: 8 290 -> 6 874 GW (ENSPRESO reference 4 835).

v10: Denmark's
dwellings: OpenStreetMap address nodes (imported from DAR) on a house-sized building
footprint (40-500 m2, not of a non-residential type; 81 % of the Danish footprints are
untyped, so size does the sorting; `prepare_dwellings.py osm_bld` / `osm_select`), 1.95 M
positions. Large Danish turbines within 4 x their own height (the statutory minimum to
dwellings) / with two or more such dwellings (the owner's house is exempt): every address
68 / 41 %, house-sized footprints 21 / 8 %, GHSL proxy 12 %; the GHSL proxy at 1 000 m2
misses isolated farmhouses (median distance to the nearest "dwelling" 1 020 m against
668 m). DK 62.2 -> 18.6 GW, eligible land 24.8 -> 4.2 % of the country.

**The other 19 model countries** (v10, `results/eu_v10`; AT by Land, ES with Galicia and
Castilla y Leon): same method and calibrations; rules in `national_rules` (statutory where
found: PL 700 m, the local-plan floor of the 10 H act as amended in 2023; LV 800 m;
SK 1 000 m; Carinthia 1 500 m; else JRC109698 Table 2, lowered to the 25th percentile of
the large turbines with a 500 m floor: Burgenland, EE, HU, IT); forest of every type in
FI, SE (turbines in production forest far from main roads) and LV (admitted by law);
Polish protected landscape areas counted as landscape (allowed; both changed in v11). Net GW, national /
ENSPRESO reference: AT 25.0 / 15.0, BG 99.5 / 155.0, CH 12.5 / 16.0 (BFE 2022), CZ
104.1 / 92.7, EE 108.8 / 27.3, ES 875.4 / 1098.3, FI 1255.1 / 31.3, GR 84.7 / 264.2,
HR 39.7 / 53.5, HU 179.0 / 132.9, IT 232.5 / 291.5, LT 169.2 / 128.3, LV 232.0 / 79.5,
PL 394.2 / 105.3, PT 149.2 / 101.8, RO 311.3 / 386.6, SE 1590.8 / 137.7, SI 8.9 / 6.7,
SK 26.6 / 45.2. Not mapped: Estonia's defence height limits (radar), Nordic reindeer
herding and military zones, Italy's aree idonee, Spain's regional rules outside Galicia
and Castilla y Leon. Slope 15 % excludes many existing ridge turbines in the south
(share of the large turbines above: GR 50 %, PT 22 %, IT 13 %; existing sites stay
eligible through repowering). No OPERA radar listed for AT, BG, IT.

Version v9 (2026-11-26, `results/nwe9_v9`; runs on nic6). Since v7:
dwelling points from official registers where the cap can bind, replacing the GHSL proxy
inside their jurisdiction (`sources.dwelling_points`, `scripts/prepare_dwellings.py`):
NL Kadaster BAG (dwellings in use, 7.42 M positions; CBS 8.34 M dwellings 2026),
Flanders Digitaal Vlaanderen GRAR (addresses in use, 2.70 M), Wallonia SPW ICAR (every
address, 1.52 M, as pypsa-wal), LU OpenStreetMap addresses (0.17 M); register points in
economic zones and within 30 m of a turbine (turbine sites have addresses) dropped.
Denmark kept the GHSL proxy in v9 (every OpenStreetMap address: 66 % of the large turbines
within 4 x their own height of one, against 12 % with GHSL); replaced in v10 (above).
VOR beacons (OurAirports VOR / VOR-DME / VORTAC) excluded within 3 km (0.1 % of the large
turbines closer; 0.3 % within 5 km). Effect: BE 19.2 -> 11.9 GW (Flanders 9.0 -> 3.8:
87 % of its large turbines stand within 500 m of an address, so new parks fit almost
only on repowered sites; Wallonia 9.9 -> 7.8, Walloon workflow 6.25), NL 40.3 -> 28.9,
LU 2.6 -> 2.3, others within 1 GW. Official planning studies (Guidehouse for BMWK 2022
per Land, VITO 2024 for Flanders) give 2-10x less eligible land; they are references,
not calibration targets (user, 2026-11-25).

Version v7 (2026-11-25, `results/nwe9_v7_s15`), calibrated on the
existing large turbines (OpenStreetMap 2026-11, height >= 100 m or rotor >= 80 m;
`scripts/sample_turbines.py`, `turbines_on_eligible.py`), user's choices 2026-11-25:
GHSL dwelling threshold 1 000 m2 per 100 m cell (French law, no turbine within 500 m of
a habitation: 6 % of the French turbines within 500 m of such a cell, 34 % at the
Walloon-calibrated 375 m2), settlement distance only from built-up clusters >= 5 ha,
dwelling distance >= 500 m where not statutory, flood-risk areas admitted, airports
6 km (ICAO obstacle surfaces; 0.3 % of the turbines closer), slope 15 % (~95th
percentile of the turbines), altitude <= 1 500 m (highest turbine 1 486 m, FR), existing
wind-farm sites (300 m around every turbine) eligible and repowered first, exempt from
the open-horizon rule, whose arcs they then occupy. Share of the existing large turbines
on eligible land before that override: FR 85 %, most German Laender 75-95 % (BY 67,
SN 33: 10 H / 1 000 m rules younger than the fleet), England 75, Scotland 49 and
Ireland 24 (peat bogs and conifers far from main roads, excluded), Flanders 11 (500 m).
In Wallonia the national variant (9.9 GW) exceeds the Walloon workflow (6.25): the
European calibrations replace proxies that were fitted on Walloon maps there.
Versions v2 (2026-11-24, table of the previous edition): national 996.8 GW without NO.

v2 reading (superseded): Flanders 1.5 and Northern Ireland 0.4 GW (600 m and
1 500 m applied to every dwelling) are about at or below what is already built there,
so these distances are stricter than practice; GB-SCT 22.8 GW rests on the JRC's 2 km
(local recommendations, not in NPF4). DK 24.3 (740 m = 4 x total height from every
neighbouring dwelling) is less than half of ENSPRESO's 54.7 (600 m from settlements).

Wallonia alone: 6.1 (walloon) and 13.2 (generic) against ENSPRESO 14.6 and the Walloon
workflow's 6.25. Reading: the method agrees with ENSPRESO's reference where its generic
rules match ENSPRESO's land classes (BE, DK, GB, IE between generic and reference), the
Walloon zoning law cuts every country to a quarter of ENSPRESO, and three countries
stand apart: FR (ENSPRESO 906 vs at most 540, with a similar 500 m setback: ENSPRESO
keeps more land, the reason is not traced), NL (16.6 vs 48.9 with the same 400 m: ENSPRESO
measures it from settlements, the Walloon rule from every dwelling, farms included, and
the Dutch countryside is dotted with them), DE (generic 279-366 vs reference 144:
ENSPRESO's German setbacks for large turbines are 1 000 m in most Länder, 700-1 250 m
elsewhere, JRC109698 Table 2, against 400 m from dwellings here). The
placed-machine density (net 11 MW/km² of eligible land in DE) is about twice ENSPRESO's
5 MW/km². PyPSA-Eur's default eligibility rebuilt on the same grid matches the model's
own potential within 1-8 %.

**One limit, spread over the nodes** (`scale_onshore_potentials`, user 2026-11-19): after
2030, where a country's cap is below the sum of its per-node, per-class onshore
potentials, every one of them is multiplied by cap / sum, before existing capacity is
subtracted per class, as offshore (audit #3). The national potential is then the
ENSPRESO value spread over nodes and resource classes in PyPSA-Eur's proportions: with
only a country cap on top of PyPSA-Eur's potentials the solver could put the whole cap
in the windiest classes (DK: 54.7 GW on 79.5 GW of potential). The country constraint
stays as a backstop (existing capacity above a scaled class potential).

## Cross-border transmission (`interconnection_limits`, T30)

A standalone option of this fork (default off; on in `config.patex.yaml`). Everything is
stated in **usable physical capacity**: AC lines × `s_max_pu` (0.7, PyPSA-Eur's N-1 proxy)
+ DC links, existing and new together:

    2030:        cap(border) = factor × planned(border, 2030)          (factor 1.0)
    after 2030:  cap(border, h) = max( planned(border, h),
                                       planned(border, 2030) + 2.5 × need(border, h) )
                 Σ_borders usable(h) ≤ Σ planned(border, 2030) + 1.5 × Σ need(border, h)

    planned(border, h) = base(border) + Σ ΔTYNDP(border, projects up to h)

| Term | Source | Content |
|---|---|---|
| `base` | PyPSA-Eur's grid | lines and DC links crossing the border: OSM grid (v0.7, Feb 2026) plus the TYNDP 2020 / NEP projects PyPSA-Eur adds as existing (`transmission_projects`); their original `s_nom` / `p_nom`, the same at every horizon; plus `in_service_links` (Greenlink, below) |
| ΔTYNDP | TYNDP 2024 transmission projects (`data/interconnection_projects_tyndp2024.csv`, `scripts/update_interconnection_projects.py`) | transfer-capacity increase per border of each project that crosses it (internal projects excluded, below), larger of its two directions (`direction`), counted from its commissioning year |
| `factor` | config, per horizon | 1.0 in 2030; used up to `needs_base_year` only when `needs_file` is set (otherwise at every horizon, the rule before 2026-12-02: 1.5 from 2035) |
| `need` | ENTSO-E TYNDP 2024 system needs (`data/interconnection_needs_tyndp2024.csv`, `scripts/update_interconnection_needs.py`) | cross-border capacity increase that minimises system cost, additional to the 2030 grid, in MW one for one; linear from 0 in 2030 to the 2040 and 2050 values (2035 = half of 2040); a border without need takes the mean need of the modelled borders |
| multipliers | config (`border_multiplier`, `budget_multiplier`) | 2.5 per border, 1.5 over all borders (user's choice, 2026-12-02) |

Projects counted: status in planning, in permitting or under construction
(`project_statuses: [2, 3, 4]`; "under consideration" left out); commissioned after
`in_grid_until` (2025: earlier ones are taken as already in the OSM grid) and up to the
horizon; not already among PyPSA-Eur's TYNDP 2020 AC lines (same project ID, 15 project
rows); not internal. Commissioning year: the last year written by the promoter
("2030/2032" → 2032). Market zones → countries by their first two letters (UK → GB,
Polish import / export zones → PL, UKNI → IE, below); a project whose two legs meet in an
offshore hub that is no country (`OBZ`, `BolEnergy`) becomes one row between the two
onshore countries with its smaller leg (Estonia–Latvia hybrid: EE–LV +1 000 MW in 2035).
Example, BE–NL (MW usable): base 4 755 (two clustered AC lines, 6 792 MW rating);
+1 000 in 2030 (ZuidWest380, 2030, in permitting; BRABO III, 2026, already in PyPSA-Eur);
cap 5 755 in 2030, 1.5 × 5 755 = 8 632 in 2040 and 2050. BE–LU: 688 in 2030, 1 032 from
2035.

**Internal projects are not counted** (`internal`, 2026-12-02). TYNDP books a project's
transfer-capacity increase on every border it relieves, not on the border it crosses:
the German HVDC corridors (SuedLink, A-North, Ultranet, SuedOstLink, Rhine-Main-Link,
the Northern–Western corridor) appear as DE–NL, DE–DK, DE–FR, BE–DE, DE–PL and DE–CZ
increases, lines inside Luxembourg, Austria, Switzerland and Greece on their neighbours'
borders (21 projects, 27 rows, flagged by hand with a reason in
`scripts/update_interconnection_projects.py`, `INTERNAL`). Such a project makes the
existing border lines usable up to their rating by relieving the grid behind them. The
base already counts those lines as fully usable (rating × 0.7, one node per zone, no
internal congestion), so adding the increase would count the same capacity twice, and
the model, which has no internal line to build, would turn it into new interconnectors.
Before this fix they added 19 GW (before the factor) to the caps, all of DE–NL's 8.4 GW
increase (2040 cap 26.9 → 14.3 GW), DE–LU 2.4, DE–DK 1.8, DE–FR 1.65, CH–DE 1.4 GW.

**Northern Ireland is on the Irish side of the GB–IE border** (`AREA_COUNTRY`,
2026-12-02). PyPSA-Eur gives Northern Ireland the country code GB, so the GB–IE border
held the North–South AC lines (inside the all-island market and the Irish synchronous
area) and Moyle (Scotland–Northern Ireland) was an uncapped GB-internal link. For the
border keys only, a GB bus AC-connected to Irish buses counts as IE: GB–IE = Moyle +
EWIC + Greenlink (1.5 GW, base 4.2 GW before), North–South internal. TYNDP and NTC rows
with zone UKNI are mapped to IE the same way. Loads, generators and accounting keep GB.

**Greenlink** (IE–GB, 500 MW, in service since 2025) is in upstream's manual project list
(`TYNDP2022_286`) but added at zero capacity (`new_link_capacity: zero`) and missing from
the OSM grid; `in_service_links` gives it its rating in `compose_network` before the base
is taken.

The base is taken before the brownfield step (audit #20, 2026-11-19): with a transmission
limit other than `opt` (e.g. `v1.1`), brownfield raises `s_nom` / `p_nom` to the
previous horizon's optimum, and the base, hence the cap, would ratchet from horizon to
horizon. Latent with `vopt` (lines keep their original `s_nom`), fixed for any limit.

The cap is a ceiling: projects are allowed, not imposed, and the model builds up to the
cap only if it pays (TYNDP 2020 DC projects are in the grid as zero-capacity candidates,
`new_link_capacity: zero`; AC lines expand along existing corridors). A border with a
TYNDP project but no line or link in the model (e.g. a new country pair) cannot be
expanded (warning). `compose_network` writes one `GlobalConstraint` per border (type
`interconnection_limit`, `carrier_attribute` "c0-c1", MW) and logs base, ΔTYNDP, cap and
the TYNDP 2026 NTC 2030 (`data/interconnection_ntc_2030.csv`,
`scripts/update_interconnection_ntc.py`) side by side; `solve_network` holds new usable
capacity ≤ cap − existing (dual in `mu`). Myopic and overnight only.

Why (user, 2026-11-09):

- reason in physical line ratings, transparently: every MW of a cap is a line or link of
  the model or a TYNDP project ID;
- NTCs are not used as caps: they are market exchange capacities, after the TSOs have
  deducted loop flows, internal bottlenecks and outage margins. PyPSA-Eur computes
  part of those effects itself with its power flow and the 70 % margin, so an NTC cap
  would count them twice (BE–NL: NTC 2 400 / 3 400 MW against 4 755 MW usable in
  PyPSA-Eur's existing lines). For DC links NTC ≈ rating, so both conventions agree
  there. NTCs stay as a comparison in the log. Caveat: with one node per bidding zone,
  the power flow sees loop flows between zones but no bottleneck inside a zone, so AC
  borders are optimistic: usable capacity is 2–9 × the NTC on AT–CZ, CH–DE, ES–PT,
  HU–SK, and these caps do not bind;
- cross-border capacity is cheap flexibility; nearly free expansion (`vopt`, up to
  20 GW per line) understates storage, demand response and backup needs, the flexibility
  CAN asks about. 2030 follows the planned grid; after 2030 the growth is tied to
  ENTSO-E's own estimate of the cost-optimal grid (needs rule, below);
- PyPSA-Wal lessons (`set_NTCs.py`): compare transfer values with usable capacity, cap
  rather than pin (pinned borders: 96–99 % loading, 12.3 bn EUR/a congestion rent in
  2050), count every element of a border.

**Growth of the planned grid, for the `factor`** (2026-12-02,
`scripts/interconnection_ntc_growth.py`, ENTSO-E data in `data/interconnection_ntc/`).
NTC sum over the 58 modelled borders that TYNDP covers, larger direction per border:
TYNDP 2026 reference grid 104.6 GW in 2025, 118.2 in 2030, 137.6 in 2035, 144.5 in 2040,
169.6 in 2050: +2.5 %/a 2025–2030 (on 11 borders only, 81 % of them unchanged),
+2.0 %/a 2030–2040, +1.6 %/a 2040–2050; 2040 = 1.22 × 2030, 2050 = 1.43 × 2030. The 2025
NTCs are 93 % of what TYNDP 2020 planned for 2025 (Biscay Gulf, NorthConnect, Balkan
lines late or dropped). In the model's physical terms the TYNDP 2024 projects counted
here raise the planned grid by 9.8 % from today's to 2030 (215.8 → 236.9 GW usable, about
2 %/a) and by 4 % more to 2040: after 2030 the `factor` carries almost all of the growth
(1.5 × 1.04 = 1.57 × 2030 in 2040, 4.6 %/a), more than twice ENTSO-E's reference-grid pace.
No ENTSO-E file reached gives 2020 NTCs (TYNDP 2020 starts in 2025, the TYNDP 2018 site
is offline). The reference grid holds advanced projects only; ENTSO-E's system-needs
studies give the capacity needed beyond it.

**Needs rule after 2030** (user, 2026-12-02). The flat factor 1.5 had no source, and
after 2030 it carried almost all the growth (above). There is no EU interconnection
target after 2030 (15 % of the generation capacity importable per country by 2030,
Regulation (EU) 2018/1999), so the reference is ENTSO-E's TYNDP 2024 system needs study
(Infrastructure Gaps Report, version for ACER opinion, April 2025, p. 9, 17, 28): starting
from the 2030 grid (161 GW = 126 GW in 2025 + 35 GW of projects under construction or
advanced), +88 GW of cross-border capacity would minimise system cost in 2030, +108 GW in
2040 and +224 GW in 2050 (including 20 GW of offshore hybrid corridors in 2040). The
starting grid matches this model's 2030 cap (today's grid + the TYNDP projects up to 2030),
so the needs are added to it; ENTSO-E's 2030 need is not used (2030 follows the plan).

- *Per border.* ENTSO-E publishes the increases per border only as classes on the maps of
  its System Needs Study Explorer; their segment data (`systemneeds-map-<year>.js`,
  `data/interconnection_needs/`, README) give each link's class (larger direction), taken
  at its middle; the links of the open class ">5000 MW" share what is left of the total
  (2040: FI–SE and FR–GB, about 13 GW each; 2050: six links, about 10.3 GW each). Map nodes
  → countries (offshore nodes count for their country, NI → IE, links inside a country
  dropped). The sum reproduces the report's totals (88 / 107 / 220 GW over cross-border
  pairs, against 88 / 108 / 224 GW with the links inside countries). On the 58 modelled
  borders: 90 GW in 2040, 186 GW in 2050.
- *MW one for one.* ENTSO-E's needs are transfer capacities, the model's capacities are
  physical (AC × 0.7). On the 2030 grid the model has 1.88 × ENTSO-E's capacity (237 GW
  against 126 GW of NTC on the modelled borders): the gap comes from loop flows and from
  congestion inside zones, which apply to the existing grid. A MW added in the model is a
  MW of transfer (reactances are not updated, `skip_iterations`), and most needs are new
  HVDC and hybrid links, where both units agree; a relative conversion would turn FI–SE's
  13 GW into 35 GW. So the needs are added in MW as they are.
- *Budget.* New usable capacity over all modelled borders ≤ 1.5 × ENTSO-E's need on them:
  +68 GW in 2035, +135 GW in 2040, +279 GW in 2050 above the 2030 caps (237 GW).
- *Per border.* Cap = the 2030 cap + 2.5 × the border's need, so that the budget is spread
  over several borders instead of the cheapest few; never below the grid planned for the
  horizon (TYNDP projects after 2030 stay buildable). Borders without need (zero or not on
  the maps: AT–DE, CZ–DE, GB–NO, NL–NO, LT–PL, EE–LV ... 18 in 2040) take the mean need of
  the modelled borders with one (2.2 GW in 2040, 3.3 GW in 2050), so +5.5 GW in 2040. Sum of
  the border caps: 399 / 562 / 726 GW in 2035 / 2040 / 2050, so both layers can bind.

Caveats: the per-border needs are estimates within ENTSO-E's classes (the open class most
uncertain); ENTSO-E's needs come from its own scenarios (National Trends, ENTSO-E area),
not from a 100 % renewable 2040; the mean on borders without need is generous for small
borders (FR–LU: 0.35 GW + 5.5 GW).

Limits: TYNDP publishes no line ratings or coordinates per project, only the transfer-
capacity increase: exact for DC projects (converter rating), below the physical rating
for AC projects, so AC caps are somewhat tight. Projects are not placed as lines: an
AC project raises the border's cap and the model expands its existing corridor. Lines
inside countries are not capped (`transmission_limit`). The TYNDP 2024 list is the
cost-benefit export of 12 March 2025, distributed by Open-TYNDP (`CBA_projects.zip`);
the TYNDP 2026 portfolio has no capacities.

## Geological CO2 storage (`co2_storage`, `patex.co2_sequestration`, T32)

Upstream limits the CO2 sequestered (`co2 sequestered` stores, one per node with
`co2_spatial`) in two layers:

1. per node, the CO2StoP storage potential (EU database; offshore regions, `conservative
   estimate` of gas, oil and aquifer units above 3 Mt, clipped at 25 Gt) divided by
   `years_of_storage` (25), as `e_nom_max` of the store
   (`sector.regional_co2_sequestration_potential`);
2. a total over all countries, `sector.co2_sequestration_potential`: 0 / 0 / 40 / 100 /
   180 / 250 Mt/a for 2020–2045, no source in upstream's history.

Three problems: CO2StoP has gaps (with upstream's attributes Norway, France, Spain and
Austria get about 0, while Denmark has 15.7 Gt and Great Britain 7.2 Gt), and a stock in
Gt says nothing about how fast CO2 can be injected; under myopic foresight the per-node
ceiling is set on the store built at each horizon, while `add_brownfield` carries the
earlier stores (50-year lifetime) onto the same bus, so the fleet exceeds the ceiling
(measured in PyPSA-Wal: German storage at 2.6 times its ceiling in 2050); the total is
not sourced.

**`co2_storage`** (standalone option of this fork, default off): the CO2 sequestered in a
country per year is capped at the injection capacity of its storage projects, from the
IEA CCUS Projects Database (`data/co2_storage_projects.csv`, built by
`scripts/update_co2_storage_projects.py`). Rule per country and horizon `h`
(`scripts/_co2_storage.py`):

- storage sites only: project types Storage and T&S, and Full chain projects that are not
  part of a CCUS hub (a hub member injects into the hub's site, counted once); dedicated
  storage only (no enhanced oil recovery); cancelled, suspended, decommissioned out;
- in operation or under construction (FID taken): from their operation year;
- planned: only after `built_only_until` (2030), from their operation year; planned
  without an operation year from `undated_from` (2040);
- capacity = the IEA's estimated capacity, else the announced one; a project without
  either counts as 0 (logged); a country without a counted project gets 0.

Resulting caps [Mt CO2/a] (database accessed 2026-11-09; only modelled countries are
used, Iceland is not one):

| | 2030 | 2035 | 2040 | 2045 | 2050 |
|---|---:|---:|---:|---:|---:|
| NO | 6.9 | 58.9 | 88.7 | 88.7 | 88.7 |
| GB | 4.0 | 126.8 | 182.8 | 182.8 | 182.8 |
| NL | 2.5 | 27.0 | 30.0 | 30.0 | 35.0 |
| DK | 0.4 | 31.7 | 38.2 | 38.2 | 38.2 |
| FR | 0 | 5.1 | 5.1 | 5.1 | 5.1 |
| IT | 0 | 4.0 | 4.0 | 4.0 | 4.0 |
| GR | 0 | 3.5 | 3.5 | 3.5 | 3.5 |
| ES, BG, HR, HU | 0 | 3.0 | 3.0 | 3.0 | 3.0 |
| total (with IS) | 13.8 | 263.2 | 358.5 | 358.5 | 363.5 |

Every other country gets 0 (no storage project, e.g. Belgium, Germany, Poland, Austria,
Ireland): its captured CO2 must go through the CO2 network (`co2_network`) to a country
with a site. Implementation: one `GlobalConstraint` per country (type
`co2_storage_limit`, `carrier_attribute` = country, `constant` in t over the modelled
period) in the composed network; `solve_network` holds the CO2 in **all** the country's
`co2 sequestered` stores at the last snapshot, whatever their build year, below it (the
stores start empty and only fill). The CO2StoP `e_nom_max` is removed (`inf`): the country
cap replaces it. Without `co2_spatial` (one EU store) the cap is the sum over the modelled
countries. Myopic and overnight only.

**`patex.co2_sequestration`** (default true with `patex.enable`): the total cap of each
horizon is PatEx's CO2 stored, summed over the modelled countries (bundle
`patex_parameters_{h}.csv`, column `co2 stored`, from `clm_total-emissions-CCS`: captured
− (CO2 use − direct air capture)), instead of `sector.co2_sequestration_potential`. It is
written as the same `co2_sequestration_limit` constraint as upstream's (PyPSA
`operational_limit` on the `co2 sequestered` carrier, which counts every store, so the
build-year problem does not arise there). PatEx books a CO2 deficit (use above capture
and DAC) as negative storage; the export sets such a country to 0 (a country cannot take
CO2 back out of the ground), with a warning. Fallback countries have no PatEx figure:
their sequestration counts in the total of the PatEx countries (logged).

Why: user's decision (2026-11-09) between three per-country options (CO2StoP clipped as in
PyPSA-Wal, CO2StoP neutral estimate, injection ramp from projects) and three totals (PatEx,
EU policy ramp, the lower of the two):

- the injection rate binds before 2050, not the geological stock: Europe's cumulative
  storage to 2050 is a few Gt against hundreds of Gt in CO2StoP; and CO2StoP's gaps would
  rule out Norway, which hosts Northern Lights;
- the IEA database is the one public source with type, status, FID and operation year for
  every European project (CC BY 4.0); a rule on it, refreshed by a script, instead of
  numbers by hand per country (as `nuclear_fleet` with PRIS);
- up to 2030 only sites with FID: a site without FID now is unlikely to inject by 2030
  (Porthos: FID 2023, operation 2026 in the database). For comparison, the EU Net-Zero
  Industry Act sets an objective of 50 Mt/a of injection capacity in the EU by 2030
  (an obligation on oil and gas producers, not capacity in place); the database's EU
  sites under construction reach 2.9 Mt/a;
- the total from PatEx: CCS is a lever of the PAC 2.0 scenario ("CCS, maximum level" in
  CAN's scenario note), so the amount follows PatEx while PyPSA-Eur decides where CO2 is
  captured, transported and stored.

Limits: the open copy of the database (KAPSARC data portal) has the IEA's 2025 statuses
(e.g. Northern Lights phase 1 still under construction); the IEA's 2026 file needs a free
IEA account and can be read with `--xlsx`. After 2030 the caps are announcements: the
British pipeline (183 Mt/a from 2040) is well above the UK government's ambition. Inside a
country, every node can store (no transport to the coast is costed within a country).
Legal bans are not modelled as such: the database has no site where storage is banned.

## Gas storage (data fix)

Existing gas storage comes from SciGRID_gas (`IGGIELGN_Storages`). Upstream sizes it with
`max_cushionGas_M_m3`, the gas that stays in the reservoir, and clips the nodes at the
98 % quantile. With `patex.enable` it uses `max_workingGas_M_m3` (usable volume) without
clipping: BE 720 instead of 48 Mm³ (Loenhout, ~8 TWh), NL 9 121 instead of 40 227 Mm³.
Why: a data bug, found in PyPSA-Wal (`TIMES2PYPSA/pypsa-wal`, commit `46c2f485`).

## Countries without PatEx data

`patex.fallback_countries` (AL, BA, CH, GB, ME, MK, NO, RS, XK on dataset 47.x.4) keep
PyPSA-Eur's own demands and shares for the `energy_totals_year`, the same for every
horizon; with `reduce_space_heat_exogenously: false` their heat stays at today's level
(Q8, T12). Any other modelled country missing from the bundle stops the workflow
(`build_patex_demands`).

## Network costs (2026-11-10)

PyPSA-Eur prices one distribution link per node (high to low voltage, sized at the
node's coincident LV peak) at technology-data's `electricity distribution grid`
(668 €/kW in 2025 €, i.e. the old undocumented 500 €/kW of PyPSA-Eur-Sec, source field
"TODO"), and transmission as inter-node lines and DC links (Danish Energy Agency unit
costs), all at the 7 % default discount rate. Method after the pypsa-wal network-cost
review (`TIMES2PYPSA/pypsa-wal/docs/network-costs-review-20260928.md`, calibrated on the
Walloon regulator's DSO accounts); changes in `config/config.patex.yaml`:

- **Regulated discount rate, 4 % real** (one central parameter,
  `network_costs.discount_rate` in `config.patex.yaml`; option of this fork, default
  off), applied before the annuity to every asset in `network_costs.technologies`:
  distribution grid, HVAC / HVDC lines, cables and converters (all inter-node branches,
  cross-border interconnectors included), offshore wind grid connections (export
  cables and substations, built by the TSOs in DE, NL, DK, BE and by regulated OFTOs in
  GB) and CH4 / H2 / CO2 pipelines. Why: networks are regulated monopolies financed at
  the regulated cost of capital, not at a merchant hurdle rate (generation keeps 7 %).
  Evidence (real, 2025–2031 decisions): Ofgem RIIO-3 Final Determinations (Dec 2025),
  Finance Annex Table 16, electricity transmission real WACC **4.46–4.67 %** (CPIH-real,
  vanilla: cost of equity 5.70 % after tax, gearing 55 %; nominal 6.65–6.86 %), read in
  the primary source; CWaPE 2025–29: 4.03 % after tax nominal on the asset base,
  ≈ 3.3 % real before tax (pypsa-wal review, primary source); CRU PR6 draft 3.85 % real,
  Ofgem RIIO-ED2 ≈ 3.9 % real, BNetzA 4th period 5.07 % nominal before corporate tax on
  new equity (search results only, to re-check). The model has no tax: the vanilla /
  after-tax rate is the resource cost (corporate tax is a transfer), the pre-tax rate
  what tariffs recover; recent decisions give 3.3–4.7 % real, older ones (before the
  2022 rate rise) lower. 4 % is the middle; range 3–5 %, `null` restores the 7 %
  default for a sensitivity. Annuity + 2 % FOM over 40 y: 9.5 % of the investment at
  7 %, 7.1 % at 4 % (−25 %).
  Note: `costs.overwrites: discount rate` is **not** applied by `process_cost_data`
  (it overwrites investment, lifetime, FOM, VOM, efficiency, fuel, standing losses
  only); the first attempt of 2026-11-10 used it and had no effect, hence the option.
- **Distribution unit cost 620 €/kW** of LV peak (range 410–960): pypsa-wal's
  calibration on the DSOs' transition-driven capex 2026–30 over the modelled LV peak
  increase, with a quarter of that capex attributed to PV (next item). Close to the
  default; the literature brackets 190 €/kW (DEA, local reinforcement per new
  connection) to ≈ 1 000 €/kW (US full-electrification studies).
- **Rooftop PV hosting 120 €/kWp** (range 0–250), added to the rooftop PV capital cost
  at the distribution grid's annuity (`distribution_grid.pv_hosting_cost`): at one LV
  bus per node rooftop PV never congests the modelled grid, while DSOs reinforce LV
  feeders for it (voltage, reverse flow).
- **Industry at transmission level off the LV bus** (`distribution_grid.
  industry_hv_share`): PyPSA-Eur puts all `industry electricity` behind the
  distribution link, so it sizes (and pays for) a grid it does not use. Share per
  country = Eurostat `nrg_pc_205_v` 2023, non-household consumers ≥ 70 GWh/a (bands
  IF + IG, about ≥ 10 MW average load, the size usually connected at ≥ 36–70 kV) ×
  non-household electricity ÷ industry electricity (Eurostat balances 2023): BE 0.64,
  DE 0.47, DK 0.62, FR 0.53, NL 0.55, NO 0.89. IE is not usable (its large consumers are
  data centres, booked as services: ratio > 1), LU is confidential, GB has no 2023 data:
  median of the others, 0.58. Cross-check: TIMES-WAL draws 70 % of Walloon industrial
  electricity at HV. With bands ≥ 20 GWh/a the shares would be 0.73–0.98 (upper case).
- **Bug fixed (with `patex.enable`)**: the zero-length `-reversed` twin of each lossy
  bidirectional DC link was priced a converter pair by `set_transmission_costs` in every
  myopic horizon after the first (24 links, 1.67 bn€/a in NW Europe 2040), and counted
  in the transmission-volume reference. The twins stay extendable (the bidirectional
  sync constraint needs them).

Not in the optimisation (reporting layers, to add in pypsa2html): the existing grid's
capital charges and the DSOs' non-capacity OPEX (calibrate per country on regulated
revenues or Eurelectric *Grids for Speed*), the intra-country transmission grid and
system services (TSO revenues). Side effect to know: the gas-boiler grid charge
(`sector.gas_distribution_grid_cost_factor: 1.0`) is the electricity distribution
capital cost, so it falls by about 30 % with the lower rate and unit cost.

## Ground-mounted PV potential (2026-11-10, rules 2026-11-12, EU28 2026-11-18)

PyPSA-Eur's utility PV potential: CORINE 2018 classes 1–20, 26, 31, 32 eligible (all
farmland, built-up land, natural grassland, bare rock), Natura 2000 excluded, 5.1 MW/km²
of eligible land (upstream since January 2024, 1.7 before; no source). In the NW Europe
run this makes 60–79 % of each country eligible and allows fenced plants on about 7–9 %
of the land: not binding (except LU), and not what national rules allow on farmland.

`renewable_limits.ground_pv_file` (`data/ground_pv_potential.csv`, written by
`scripts/update_ground_pv_potential.py`) caps utility + single-axis tracking PV
(existing and new) per country at every horizon. Cap = eligible farmland × national
share at 1 ha/MW + 10 % of brownfield and corridor land at 80 MW/km²; no natural land,
no protected areas, no High Nature Value farmland (user, 2026-11-12):

| country | farmland, all (km²) | farmland, eligible (km²) | farmland GW | brownfield & corridors GW | cap GW | PyPSA-Eur rule, land outside farmland GW |
|---|---|---|---|---|---|---|
| AT | 26,808 | 12,053 | 6.0 | 3.0 | 9.0 | 63.2 |
| BE | 17,643 | 11,575 | 5.8 | 5.5 | 11.2 | 31.1 |
| BG | 57,575 | 29,972 | 15.0 | 7.2 | 22.2 | 31.2 |
| CH | 11,861 | 10,629 | 5.3 | 1.8 | 7.1 | 66.8 |
| CZ | 45,206 | 28,547 | 28.6 | 7.1 | 35.7 | 24.5 |
| DE | 212,931 | 138,234 | 115.2 | 33.7 | 148.9 | 152.4 |
| DK | 32,533 | 26,854 | 53.7 | 2.9 | 56.6 | 16.9 |
| EE | 14,355 | 10,725 | 10.7 | 2.2 | 13.0 | 5.2 |
| ES | 237,689 | 142,390 | 142.4 | 29.2 | 171.6 | 196.0 |
| FI | 28,934 | 14,617 | 14.6 | 6.2 | 20.8 | 24.1 |
| FR | 327,573 | 229,461 | 114.7 | 35.5 | 150.2 | 203.1 |
| GB | 137,402 | 109,690 | 109.7 | 21.7 | 131.4 | 167.7 |
| GR | 48,903 | 28,259 | 28.3 | 6.4 | 34.7 | 48.0 |
| HR | 21,877 | 3,410 | 1.7 | 1.6 | 3.3 | 13.5 |
| HU | 62,035 | 47,199 | 47.2 | 6.2 | 53.5 | 29.3 |
| IE | 47,561 | 41,191 | 41.2 | 2.3 | 43.5 | 10.2 |
| IT | 157,275 | 115,167 | 57.6 | 24.9 | 82.5 | 129.6 |
| LT | 39,264 | 31,470 | 31.5 | 3.5 | 35.0 | 10.5 |
| LU | 1,402 | 767 | 0.8 | 0.3 | 1.1 | 1.2 |
| LV | 27,031 | 20,668 | 20.7 | 2.2 | 22.9 | 6.3 |
| NL | 24,316 | 18,797 | 9.4 | 8.0 | 17.4 | 25.8 |
| NO | 15,574 | 5,639 | 2.8 | 1.9 | 4.7 | 514.7 |
| PL | 187,464 | 107,631 | 107.6 | 13.4 | 121.0 | 82.8 |
| PT | 41,648 | 17,856 | 17.9 | 4.7 | 22.5 | 20.1 |
| RO | 136,491 | 89,670 | 89.7 | 10.3 | 99.9 | 76.6 |
| SE | 38,816 | 29,380 | 14.7 | 8.8 | 23.5 | 66.6 |
| SI | 7,046 | 1,599 | 0.8 | 0.7 | 1.5 | 2.9 |
| SK | 23,357 | 14,532 | 14.5 | 2.8 | 17.3 | 14.1 |

### Farmland

Eligible farmland: CORINE 12–20 (arable land, permanent crops, pastures, annual crops
with permanent crops, complex cultivation patterns) outside Natura 2000, outside WDPA
protected areas and outside High Nature Value farmland (EEA 2012). CORINE 21 (land
principally occupied by agriculture with significant areas of natural vegetation) and
22 (agro-forestry, e.g. dehesa) are out: semi-natural mosaics of high biodiversity.
On it, a share from the national rules at 1 ha/MW (100 MW/km² of fenced site). DE: the
EEG ceiling (177.5 GW) expressed as a share of all its farmland (0.83 %), applied to the
eligible farmland like the other shares. Rules read in the official texts on
2026-11-12, except where marked:

| country | farmland rule | share |
|---|---|---|
| DE | EEG §37(4): no tenders for ground PV on agricultural land above 80 GW, 177.5 GW after 2030; farmland only in less-favoured areas or as Agri-PV (§37(1)) | 177.5 GW (0.83 %) |
| FR | Code de l'urbanisme L.111-29 (loi APER art. 54), décret 2024-318: non-agrivoltaic solar on agricultural, natural or forest land only on the departmental document-cadre: land not farmable (R.111-56) **or** not farmed for ≥ 10 years before March 2023 (R.111-57), plus listed categories (R.111-58: brownfields, quarries, landfills, …). Agrivoltaics: yield > 90 % of a control plot (code de l'énergie R.314-114), coverage ≤ 40 % above 10 MWc for non-proven technologies (R.314-118). No area or capacity limit | 0.5 % |
| GB | Solar Roadmap 2025: 45–47 GW by 2030 on ≤ 0.4 % of UK land; best and most versatile land must be justified | 1 % |
| NL | Aangescherpte voorkeursvolgorde zon (Kamerstuk 32813 nr. 1310, Oct 2023): solar on farmland "in principe ongewenst"; exceptions: agri-PV with a substantial farming function, land in transition under binding agreements, grid-congestion relief. Binding through the provincial omgevingsverordeningen since early 2025 (nr. 1464) | 0.5 % |
| BE | Wallonia: circulaire photovoltaïque of 14 Mar 2024: farmland keeps its food function, ground PV on farmed parcels only as research pilots. Flanders: policy note "Zonneparken en agrivoltaïcs in agrarisch gebied", farming stays primary (6 projects advised negatively in 2025; minister's answers, secondary) | 0.5 % |
| IE | No limit on farmland; no national solar planning guidelines (2025); solar farms need full planning permission (S.I. 493/2022). 8 GW solar by 2030 (CAP25, secondary: gov.ie unreachable) | 1 % |
| DK | No national limit; municipal planning plus state-designated energy parks (lov 614/2024); ambition of a market-driven quadrupling of land-based solar and wind by 2030 (agreement of Oct 2025) | 2 % |
| LU | Agrivoltaic tenders on grassland and arable land (2022 pilot 50 MW; 2025 75 MWc, an active farmer in each project) | 1 % |
| NO | Jordlova §9: cultivated land kept for farming, dispensation only; not applicable to plants with a concession (energiloven §3-1) or zoned in a reguleringsplan (§2). National goal ≤ 2,000 daa (200 ha) of cultivated land converted per year, all uses (≈ 0.5 % of farmland to 2050) | 0.5 % |
| AT | No federal siting law; Länder zone it: NÖ Sektorales Raumordnungsprogramm PV (LGBl. 94/2022, Grünland PV > 2 ha only in 116 zones), Steiermark Entwicklungsprogramm Solarenergie (LGBl. 52/2023, 12/2026: > 10 ha in 36 zones), Burgenland RPG §22d (Eignungszonen); EAG §33: −25 % support on farmland except Agri-PV | 0.5 % |
| CH | RPG Art. 24ter / RPV Art. 32d (Mantelerlass): freestanding PV outside building zones only of national interest (EnV Art. 9a) or without harm to farming; Fruchtfolgeflächen excluded in principle (federal guide, July 2025) | 0.5 % |
| SI | ZKZ Art. 3.a (ZKZ-H, 2025): PV on farmland not allowed except priority areas, small farm objects, agri-PV on overgrowing land or grassland of bonitet ≤ 35, pilots (ministry presentation, secondary) | 0.5 % |
| IT | d.lgs. 190/2024 art. 11-bis (L. 4/2026): ground PV on agricultural zones only on listed sites (repowering, quarries, landfills, ≤ 350 m from industry, ≤ 300 m from motorways); elevated agrivoltaics allowed; regions designate 0.8–3 % of farmland (SAU) as suitable, agri-PV included (c.4 g); upheld by Corte cost. 127/2026, 184/2026 | 0.5 % |
| HR | Spatial Planning Act NN 155/2025 art. 19: solar only in plan-designated areas, business zones, P3 farmland next to a business zone, brownfields; agrosolar off P1/P2, tied to new orchards or vineyards | 0.5 % |
| BG | ZOZZ: land-use change for PV banned on categories I–IV and irrigated land (2011, secondary); Constitutional Court decision 3/2025 struck the agri-PV route and the renewables fast track | 0.5 % |
| SE | Miljöbalken 3 kap. 4 §: farmland of agricultural value built on only for essential public interests that cannot be met elsewhere; case law (MÖD M 13461-22): location study with 1–6 alternatives, agri-PV not exempt | 0.5 % |
| CZ | Act 334/1992 §4(4) (Act 183/2024): classes I–II closed to solar except agrivoltaics (§8a, Decree 425/2024); III–V with consent and fees | 1 % |
| SK | Act 220/2004 §12: non-farm use only when necessary, quality groups 1–4 protected; §17(9) temporary removal; no agri-PV framework | 1 % |
| HU | Act CXXIX/2007 §11: plants ≥ 0.5 MW only on land below the local average quality (2021); §9(2): agri-PV with cultivation is not "other use" | 1 % |
| PL | Planning act art. 14 ust. 6a (Dz.U. 2026 poz. 538): local plan for ground PV of any size on classes I–III, > 150 kW on IV, > 1 MW elsewhere; no total limit | 1 % |
| RO | Law 18/1991 art. 92 (Law 254/2022): renewables on extravilan farmland of classes III–V, ≤ 50 ha per project; I–II by exception (secondary) | 1 % |
| GR | Law 2637/1998 art. 56 §6a (law 4643/2019 art. 24): no PV ≥ 1 MW on high-productivity farmland, smaller up to 1 % of cultivated land per regional unit; spatial framework (FEK Δ' 694/2026, secondary): new PV ≤ 1.5 % of each regional unit | 1 % |
| ES | No national limit; rural land is regional; RDL 7/2026 acceleration zones (Natura 2000, protected areas out); e.g. Valencia DL 14/2020 art. 8.4.a: PV ≤ 10 % of non-buildable land per municipality | 1 % |
| PT | RAN (best soils) closed except by exception (DL 73/2009 art. 22; DL 99/2024: < 10 % of a plant, < 1 ha); acceleration zones (RCM 172-A/2026, ~154 kha solar, secondary) | 1 % |
| FI | No farmland rule; planning law; bill HE 70/2026 (plan for ≥ 50 ha, not on forest land) not adopted | 1 % |
| EE | No national limit; municipal plans designate valuable agricultural land (secondary) | 1 % |
| LV | No national limit outside the national-importance agricultural territories (MK 291/2013, ~67 kha, closed) | 1 % |
| LT | Renewable Energy Law art. 49 (2022): PV on non-urban farmland with the owner's consent (secondary); drained land protected (art. 110 Special Land Use Conditions Law); productivity caps rejected (2025) | 1 % |

**EU28 extension** (user, 2026-11-18): the 19 other EU28 countries with the same rasters,
exclusions, density and scale of shares; national rules read on 2026-11-18 (official
texts where reachable, "secondary" otherwise; details in `FARMLAND_RULES`). Strict "no,
unless" or zone-only regimes get 0.5 % (AT, CH, SI, IT, HR, BG, SE); quality filters
protecting the best soils, or planning-led regimes, 1 % (CZ, SK, HU, PL, RO, GR, ES, PT,
FI, EE, LV, LT); none is as open as DK. Texts with a quantity are looser than the share
and not used as a ceiling: IT regions must open 0.8–3 % of farmland incl. agri-PV
(0.5 % kept: plain ground PV on brownfield-type sites only); GR 1 % of cultivated land
per regional unit (= the share) and 1.5 % of all land; PT ~154 kha of acceleration zones
(not only farmland). Soil-class bans (CZ, SK, HU, PL, RO, BG, PT) are not mapped; the
share is applied to all eligible farmland as for the NWE countries. HNV farmland
removes most Croatian (83 %) and Slovenian (70 %) farmland. Existing ground PV is below
every cap.

**Why these shares:** apart from the EEG ceiling, no text sets an area or a capacity:
the rules are "no, unless" with exceptions (NL, BE, FR, NO), or leave siting to planning
(GB, IE, DK, LU). The shares are therefore a modelling choice: stricter rules get 0.5 %,
planning-led countries 1 %, DK (no limit, energy parks) 2 %. NO's 0.5 % matches its
farmland-conversion goal over 25 years. The share applies to the eligible farmland: the
protected and HNV parts are not counted, also in DE (115 GW instead of the legal 177.5).

**Why 1 ha/MW:** density of new German ground plants (UBA), what the 2040–2050 fleet will
look like. The median of existing UK sites, 2.25 ha/MW (older modules, wider rows),
halves the farmland GW: a sensitivity, not the base case. It does not change DE (legal
ceiling in GW).

### Other land: brownfield and corridors only

10 % at 80 MW/km² (share and density of Tröndle et al. 2019's technical-social
potential) of CORINE 3, 4, 7–9 (industrial or commercial units, road and rail networks
with their associated land, mineral extraction, dump sites, construction sites),
outside Natura 2000 and WDPA, slope ≤ 10°.

**Why no natural land** (user, 2026-11-12): natural grassland, moors and heathland,
sclerophyllous vegetation (garrigue, maquis), transitional woodland-shrub, bare rock and
sparse vegetation (CORINE 26–29, 31, 32) are habitats of high biodiversity or natural
interest; no national rule sends ground PV there (they send it to brownfield and
degraded land: FR R.111-58, NL zonneladder, Walloon circular, NO "grey areas" target),
and the Nature Restoration Regulation (EU 2024/1991) covers habitats outside Natura
2000 too. Tröndle's rule kept 10 % of them: FR 41, GB 101, NO 619 GW (mountain plateaus).
Settlements (CORINE 1, 2, 5, 6, 10, 11) are rooftop or urban land, not ground PV.

**Why protected areas and HNV farmland are out, also on farmland:** WDPA holds every
designated site (national parks and reserves, Natura 2000, Ramsar, Emerald, DK §3
habitats, Flemish ecological network, and landscape designations: DE
Landschaftsschutzgebiete, FR parcs naturels régionaux, UK national parks and AONBs,
biosphere reserves). HNV farmland (EEA, 100 m, 2012 accounting version: extensive
grassland, mosaics) is the farmland that carries a special biodiversity value. Variant:
`--keep-landscape` keeps IUCN V landscape designations and biosphere-reserve transition
areas eligible (lived-in farmland protected for scenery): DE 179, FR 165, GB 150 GW
(other countries unchanged within 0.2 GW).

**Grid rule:** a 250 m CORINE cell is excluded when its centre lies in a WDPA polygon or
most of it is Natura 2000 / HNV (100 m rasters, mode). "Any touching cell" would also
remove the farmland around small sites: DK's §3 habitats (ponds, meadows, streams) then
removed 43 % of Danish farmland.

### Data and how to rebuild

```
pixi run python scripts/update_ground_pv_potential.py \
    resources/<run>/country_shapes.geojson \
    --wdpa <wdpa.gpkg> --hnv <hnv-farmland-2012.tif> \
    --gebco <GEBCO_2014_2D.nc of rule retrieve_gebco>
```

- CORINE 2018 v18_5 (250 m), Natura 2000 (2025-08-15), GEBCO 2014 30″: PyPSA-Eur's
  retrieve rules. The slope (degrees) is computed by the script from GEBCO land
  elevation (sea at 0 m; x spacing scaled by cos(latitude)).
- WDPA (UNEP-WCMC / IUCN, Protected Planet), downloaded by hand:
  `WDPA_Nov2026_Public.zip` (2 GB, file geodatabase) from
  `https://d1gam3xoknrgr2.cloudfront.net/current/` (Protected Planet download page,
  free for non-commercial use). The script keeps polygons with status Designated,
  Inscribed or Established, non-marine realm. A country extract (`ogr2ogr -spat` on
  the region's bounding box, polygon layer) keeps the read fast.
- High Nature Value farmland 2012 (100 m) accounting version, Nov 2017 (EEA, GeoTIFF,
  1 = HNV), downloaded by hand from the EEA datastore share
  `eea_r_3035_100_m_hnv-farm-2012-acc_p_2012_v01_r00` (catalogue record
  82feb669-ebb9-4601-8a84-9e1fe0ae2e2c; take only that 70 MB file, the share as a whole is
  1.6 TB). The 2018 version (1 km, likelihood 0–100)
  needs a threshold; not used.
- Not used: Key Biodiversity Areas (BirdLife; data on request, restrictive terms).
- Rules and sources per country: `FARMLAND_RULES` in the script and the `rule`,
  `source` columns of the CSV.

Why not Tröndle et al. (2019, Zenodo 3533038) directly: its technical-social potential
bans farmland entirely (DE 90 GW, below the 177.5 GW the EEG allows), uses GlobCover 2009
at 300 m (IE 193 GW, NO 644 GW of "other land"), and gives totals per administrative
unit without resource quality. Its share and density are reused here; its numbers serve as a
cross-check. The cap is per country: within a country the model still places PV on
PyPSA-Eur's per-node potentials (per-node split: later).

## Rooftop PV potential (2026-11-12)

PyPSA-Eur caps the extendable `solar rooftop` generators of each region at 2 kW per
inhabitant (20 m² of usable roof per person × 0.1 kW/m², no source;
`build_solar_rooftop_potentials.py`). In the NW Europe runs this cap binds in 2050 in
BE, DE, DK, IE, LU and NL, and is already almost reached today in NL (about 23 GW on
roofs against a 31 GW cap).

`renewable_limits.rooftop_pv_file` (`data/rooftop_pv_potential.csv`, written by
`scripts/update_rooftop_pv_potential.py`) replaces it with a technical potential per
country, spread over the country's regions by population (as PyPSA-Eur does), times
`renewable_limits.rooftop_pv_share`: **50 % of the technical potential** in
`config.patex.yaml` (user, 2026-11-12; 100 % first the same day). Countries missing from
the file keep 2 kW per inhabitant.

| GW | 2 kW/inhabitant | ENSPRESO 2019 | **technical potential** (cap = 50 %) | national cross-check |
|---|---|---|---|---|
| BE | 23 | 15 | **72** (JRC 2026) | ~100 additional to 2018 (EnergyVille/VITO 2021) |
| DE | 163 | 107 | **429** (JRC 2026) | 409 (Agora Energiewende 2023), 504 (Fraunhofer ISE / IÖR 2020) |
| DK | 8 | 8 | **48** (JRC 2026) | ≤ 47 on roofs > 100 m², upper bound (Energistyrelsen) |
| FR | 125 | 86 | **386** (JRC 2026) | ~350–364 (ADEME 2018–2019) |
| GB | 124 | 82 | **369** (ENSPRESO × 4.51) | no national study |
| IE | 9 | 6 | **30** (JRC 2026) | 13 on homes + > 3 farm and business roofs |
| LU | 1.0 | 0.8 | **3.4** (JRC 2026) | no official study |
| NL | 31 | 21 | **92** (JRC 2026) | 66 (PBL 2014) – 145 roofs + facades (government, 2023) |
| NO | 10 | – | **77** (Multiconsult 2023) | NVE 2024: uncertain (roof load) |

Sources:

- **JRC 2026**: Kakoulaki et al., "Mapping Europe's rooftop photovoltaic potential with
  a building-level database", Nature Energy 11:324–333,
  doi:10.1038/s41560-025-01947-x (CC BY 4.0). Digital Building Stock Model R2025
  (EUBUCCO, OpenStreetMap, Microsoft footprints, cadastres; 271 million EU buildings);
  usable roof 25 % of the footprint on residential buildings, 40 % on others; modules
  facing south at 20°, 22 % efficiency; EU27 2,340 GWp. Used: the Wp per inhabitant of
  the paper's Fig. 7 source data (`Wp_per_capita_dbsm`) × ARDECO population 2024. The
  per-building GeoPackages (JRC data catalogue) would place the potential within a
  country more precisely than population: later.
- **GB** (not in JRC 2026): ENSPRESO 2019 rooftop (JRC, building areas of Bódis et al.
  2019, which covered the UK; residential + industrial roofs, all orientations,
  170 W/m²) × 4.51, the median ratio JRC 2026 / ENSPRESO of the seven EU countries
  modelled (4.0–4.7). Same order as the JRC per-inhabitant values of the neighbours
  (5.1–5.6 kW × 69 million).
- **NO** (not in JRC): Multiconsult (2023) for the Norwegian solar cluster and NHO
  Elektro, technical potential on roofs 76.8 GWp (facades 10.6 GWp not counted), as
  reported by NVE (2024).

**Why JRC 2026:** the newest and only pan-European building-level estimate, open data
and code, and within about ±30 % of the national building-level studies (DE, FR, BE,
NL, DK). ENSPRESO / Bódis 2019 are about 4× lower (older footprints, 18 % modules);
PyPSA-Eur's 2 kW per inhabitant sits between. **Why 50 %:** the technical potential
counts every roof (sheds, listed buildings, weak roofs, shaded or small parts), while the
deployable potential is lower (in NL, 8 % of the suitable roof area has no barrier such
as grid congestion or roof strength, 44 % has one; RVO 2023). Half of it: BE 36, DE
215, DK 24, FR 193, GB 185, IE 15, LU 1.7, NL 46, NO 38 GW (749 GW in total), still
above the national rooftop scenarios (e.g. RTE M1: 35 GW on houses in 2050). The cost
(and the hosting cost of `network_costs`) decides how much is built below the cap. The
JRC yields assume south-facing modules; only the GW cap is used, the profiles stay
PyPSA-Eur's. Facades are not counted.

## Existing PV: rooftop and ground (audit #6, 2026-11-17)

PyPSA-Eur takes the existing solar fleet of each country from IRENA (end-2024 here),
spreads it over the nodes by utility PV potential and gives half of it to `solar`
(ground) and half to `solar rooftop` (`existing_capacities.solar_rooftop_ratio: 0.5`, no
source). The ground half counts against the ground PV cap (`ground_pv_file`), the
rooftop half against the rooftop cap. Where most PV is on roofs, 50/50 eats ground-cap
headroom that is not used in reality: NL 12.0 GW counted as ground against 5.9 GW of
field plants (cap 17.4 GW).

`renewable_limits.existing_rooftop_share_file` (`data/existing_rooftop_share.csv`,
written by `scripts/update_existing_rooftop_share.py`, which holds every figure and its
source) gives the rooftop share of the existing stock per country, applied to every
vintage of the country's existing solar; countries not in the file keep
`solar_rooftop_ratio` (all 25 PatEx countries, GB, NO and CH are in it). Applies even
when `enable` is false (first horizon of a myopic run only, like all existing capacity). Where a source gives one segment only in MW, the
total is IRENA's of the same year, i.e. the stock that is split.

| country | rooftop share | year | basis | source |
|---|---|---|---|---|
| AT | 0.904 | 2024 | IEA distributed vs centralised | IEA PVPS NSR Austria 2024, Table 4 |
| CH | 0.995 | 2024 | site of 2024 additions (IEA stock all distributed) | BFE / Swissolar, *Statistik Sonnenenergie 2024*, 2.4 "nach Ort"; IEA PVPS NSR Switzerland 2024, Table 4 |
| CZ | 0.471 | 2024 | size: ≤ 100 kW = roof | ERÚ, *Roční zpráva o provozu ES ČR 2025*, 5.6 |
| DE | 0.675 | 2024 | mounting type; ground counted ≥ 500 kWp only | Fraunhofer ISE, *Aktuelle Fakten zur Photovoltaik* (11.11.2026), Abb. 17 (MaStR) |
| EE | 0.106 | 2024 | size: micro-producers ≤ 15 kW = roof (lower bound) | Eesti Taastuvenergia Koda, *Aastaraamat 2024*, 3.1.2 / 3.1.5 |
| ES | 0.211 | 2023 | IEA distributed vs centralised (DC) | IEA PVPS NSR Spain 2023, Table 4 |
| FI | 0.898 | 2024 | size: parks ≥ 1 MW = ground (upper bound) | Suomen uusiutuvat, *Teollisen kokoluokan aurinkovoima 2024*; IRENA total |
| FR | 0.546 | 2024 | IEA distributed vs centralised (DC) | IEA PVPS NSR France 2024, Table 4 |
| GB | 0.548 | 2024 | size: ≥ 5 MW = ground (UK) | DESNZ, *Solar photovoltaics deployment* ET 6.3 (Oct 2026), Table 1 |
| GR | 0.063 | 2023 | size: ≤ 10 kWp = roof (lower bound) | HELAPCO, *Greek PV market statistics 2023* |
| HU | 0.277 | 2023 | household plants ≤ 50 kVA = roof (lower bound) | KSH, *Napenergia infografika 2024* (MEKH data); IRENA total |
| IE | 0.432 | 2024 | mounting type (rooftop vs solar farm, AC) | SEAI, *Energy Supply & Security of Supply 2025*, Fig 4.12 (read on the chart) |
| IT | 0.687 | 2024 | mounting type ("a terra" vs "non a terra") | GSE, *Solare fotovoltaico – Rapporto statistico 2024* |
| LT | 0.705 | 2024 | owner: prosumers = roof (upper bound) | Lithuanian Energy Agency, *2024 energetikos duomenų apžvalga*, p. 7 |
| NL | 0.789 | 2024 | mounting type ("groot op veld" = ground) | CBS StatLine 85005NED |
| PL | 0.663 | 2023 | size: micro ≤ 50 kW = roof | IEO, *Rynek fotowoltaiki w Polsce 2024* (URE / ARE data) |
| DK | 0.432 | 2024 | support scheme: merchant plants (63 plants, 2,001 MW) and tenders (239 MW) = ground (upper bound) | Energistyrelsen, *Solcelleudbygningen pr. 4. kvartal 2024*, Tabel 1 |
| SE | 0.923 | 2024 | IEA distributed vs centralised (upper bound) | IEA PVPS NSR Sweden 2024 (summary): distributed 4,440.3 of 4,808.4 MW |
| PT | 0.482 | 2024 | IEA decentralised vs centralised | IEA PVPS Portugal country update 2024: 2.7 of 5.6 GW (secondary); APREN *Anuário 2025* parks ≥ 1 MW give ≤ 0.59–0.69 |
| RO | 0.559 | 2024 | owner: prosumers = roof | ANRE prosumers 31.12.2024, 2,379 MW (via Agerpres, secondary); IRENA total |
| SI | 0.545 | 2024 | self-consumption (individual + community) = roof | Ministry, gov.si (30 Jan 2026), Table 1: 776.3 of 1,424.5 MW |
| SK | 0.550 | 2025 | segment: households + local own-consumption = roof | SAPI via TASR (19 May 2026): 31 % + 24 % of 1,357 MW (secondary) |
| BE | 0.789 | – | proxy: NL | no national split; Wallonia (CWaPE 2024): ≤ 10 kVA alone ≥ 74 % |
| LU | 0.675 | – | proxy: DE | no split (ILR 2024: total only) |
| NO | 0.898 | – | proxy: FI | no split (NVE, SSB) |
| HR | 0.591 | – | proxy: mean AT, HU | no split (HEP ODS: distribution grid only, households 134 of 776 MW) |
| BG | 0.170 | – | proxy: mean GR, HU | no split |
| LV | 0.405 | – | proxy: mean LT, EE | no split |

Why:

- order of preference: national statistics typing the mounting (DE MaStR, IT GSE, NL CBS,
  IE SEAI); then the IEA PVPS National Survey Reports' distributed (BAPV, BIPV) vs
  centralised (ground, floating, agricultural), the one definition common to several
  countries (AT, ES, FR; CH); then a size or owner proxy from national statistics or
  associations (CZ, EE, FI, GB, GR, HU, LT, PL). A proxy's bias is noted: "lower bound"
  where commercial roofs fall in the ground class (EE, GR, HU), "upper bound" where
  small ground plants fall in the roof class (FI, LT);
- cross-checks: DE, BSW-Solar on MaStR, Q1 2026: ground incl. other structures and water
  42 of 122 GWp (34 %); GB, the accredited capacity with a type (RO and CfD
  ground-mounted, FiT standalone) is 7,732 MW (40 %), a lower bound because 6,929 MW of
  unaccredited capacity (post-2019 small-scale MCS and subsidy-free farms) has no type;
  the ≥ 5 MW band misses farms below 5 MW and counts few roofs, so 45 % ground is kept;
  GR, self-consumption systems 456.9 MW (6.4 %); IT, IEA NSR Italy 2024: 34 % ground in
  2024 additions;
- the share is on the stock, not per vintage: early PV was mostly on roofs in most
  countries, so the oldest (first retired) vintages carry slightly too much ground PV;
- DC/AC: the shares are ratios within one source, applied to IRENA's totals;
- countries without a national split (user, 2026-11-17): the share of the most similar
  country with data, or the mean of two, chosen by market type: BE like NL (dense,
  residential-led, few parks; Wallonia's ≤ 10 kVA band alone is ≥ 74 %), LU like DE
  (feed-in market on roofs), NO like FI (Nordic, roofs), HR between AT and HU, BG
  between GR and HU (park-led), LV between LT and EE. National data replaced the proxies
  of SE, PT, RO, SI and SK on 2026-11-18 (the proxies had been far off for PT, 0.211,
  SI, 0.904, and RO, 0.277); borrowing stays acceptable where no national split exists
  (user, 2026-11-18). Reasons per country in `PROXIES` of the script; a national
  source replaces the proxy when found (`TODO.md`; BE first, its ground cap binds).

## Bioenergy supply (`patex.bioenergy`, audit #7, 2026-11-17)

**PyPSA-Eur's domestic bioenergy** (`build_biomass_potentials.py`):

- *sustainable*: JRC ENSPRESO potentials per commodity and NUTS2 region (scenario
  `biomass.scenario: ENS_Med`, the reference "medium availability" case), grouped by
  `biomass.classes`: solid biomass = agricultural waste, fuelwood residues, secondary
  forestry residues, sawdust, landscape care; biogas = manure and sewage sludge; energy
  crops and stemwood not included; no liquid commodity. Share available: 33 % in 2030,
  100 % from 2040 (`share_sustainable_potential_available`);
- *"unsustainable"*: Eurostat primary production today (2019 when GB is modelled;
  option `patex.bio_phaseout_base_year`, below) of
  solid biofuels, biogases and liquid biofuels, × 66 % in 2030, 0 from 2040
  (`share_unsustainable_use_retained`). With the sustainable share it is a linear move
  from today's production (2020–2025) to the sustainable potential (2040); the shares
  sum to 1, so residues are not counted twice. Upstream forces this use (`e_sum_min =
  e_sum_max`; with faux biomass transport a `==` global constraint on solid biomass).

ENSPRESO's manure commodity (`MINBIOGAS1`, JRC EUR 27575, Ruiz et al. 2015, Table 26 and
§4.1.3.2): wet manure (pigs, dairy cows) for digestion is valued at 0.94 GJ/t
"corrected assuming wet manure and conversion to biogas", i.e. biogas energy, as
PyPSA-Eur takes it; the same commodity also holds dry poultry manure for incineration at
its heating value (9.44 GJ/t), which PyPSA-Eur counts as biogas too. ENS_Med counts the
manure of farms above 200 livestock units.

**Imported solid biomass emits no CO2 in the cap** (`sector.solid_biomass_import.
upstream_emissions_factor: 0` in `config.patex.yaml`, audit #13, 2026-11-19). Upstream
books 10 % of the imported biomass carbon to `co2 atmosphere` as emissions of harvest
and transport abroad (12 Mt in the audit's 2040 NWE run). The cap is territorial (1990
UNFCCC inventory baseline; carbon in products, waste and non-modelled items as in the
inventory: audits #2, #7, #10): these emissions are in the exporting country's
inventory. Imports stay capped at PatEx's (`import_limits`).

**`patex.bioenergy: self_sufficient`** (user, 2026-11-17; default `patex_imports`):

- no imports of solid biomass, biogas or bioliquids into the modelled region (PatEx
  and other countries; `import_limits` caps 0); trade between modelled countries stays
  (faux biomass transport, gas network, oil pool);
- domestic supply per carrier, summed over all modelled countries, ≤ min(PyPSA-Eur
  potential, PatEx domestic production + imports of the PatEx countries + PyPSA-Eur
  potential of the countries without PatEx data): `domestic_limit` constraints on the
  generators `solid biomass` + `unsustainable solid biomass`, `biogas` + `unsustainable
  biogas`, `unsustainable bioliquids` (bundle columns `<carrier> production` and
  `<carrier>`); logged by `prepare_sector_network.patex_bio_limits`;
- the "unsustainable" amounts (today's production × the retained share) are used in full,
  as upstream (`e_sum_min = e_sum_max`, global constraint `==`):
  `patex.unsustainable_bio_use: fixed` (default, user 2026-12-10). With
  `upper_bound` (audit #7, runs from 2026-11-17 to 2026-12-10) they are upper bounds
  (`e_sum_min = 0`, global constraint `<=`) and PyPSA-Eur decides how much it keeps.
  With `self_sufficient` and `fixed`, a PatEx cap below the forced amount stops
  `prepare_sector_network` with an error (the solve would be infeasible).

Why:

- imports: PatEx's bioenergy "import" is no trade flow but its balancing item per
  country (demand − domestic production, `bioenergy_balance/balance.py`); for solid
  biomass today it is several times the Eurostat imports (2021: EU production 1,176 TWh,
  imports 107 TWh, R5110-5150_W6000RI), so most of it stands for domestic biomass PatEx
  does not model. EU policy points to domestic supply: the 2040 impact assessment
  (SWD(2024) 63, §6.2.1) grows bioenergy through advanced biofuels and biomethane and
  caps primary biomass at 9 EJ (ESABCC risk level), without import volumes; REPowerEU's
  35 bcm of biomethane by 2030 is "domestically produced" (SWD(2022) 230). No EU law
  limits bio imports (they must meet RED Art. 29);
- min(PyPSA-Eur, PatEx): PyPSA-Eur's potentials follow its sustainability rules
  (residues only, no energy crops, no stemwood); PatEx's total binds where it is lower,
  so PatEx's scenario is never exceeded. Summed over the region because trade between
  modelled countries is allowed;
- forced use (2026-12-10): as an upper bound (audit #7 rationale: PatEx sets what is
  served, PyPSA-Eur how), the "unsustainable" part was not used in 2030 even after its
  price was lowered, so 2030 dropped most of today's bioenergy at once, inconsistent with
  the phase-out path (× 0.66 of today in 2030) and with the scenario's other figures
  (user). Fixed use keeps upstream's trajectory; its cost no longer changes the amount.
- not modelled: RED Art. 26 (food and feed crop fuels ≤ 7 % of transport energy, high
  ILUC to 0 % by 2030), ReFuelEU Aviation Art. 4(5) and FuelEU Maritime (crop fuels
  excluded or counted as fossil): crop-based liquids exist only as PyPSA-Eur's
  "unsustainable bioliquids" (2030) and are small; RED Art. 3(3c)-(3d) (no support for
  energy from saw logs, veneer logs, industrial roundwood, stumps and roots, nor for new
  electricity-only forest biomass plants without CCS) is met by PyPSA-Eur's classes and
  its CHP-only biomass power.

### Bioenergy potentials without the PatEx cap (`pypsa_potentials`, 2026-12-09)

`patex.bioenergy: pypsa_potentials` (user, 2026-12-09; run overlay
`…-pkl1203-hpt-tb-ens-oil.yaml`): as `self_sufficient` (no bio imports, "unsustainable"
amounts per `patex.unsustainable_bio_use`) without the PatEx cap. Domestic supply = PyPSA-Eur's potentials:
ENSPRESO `ENS_Med`, every residue class (agricultural waste, fuelwood residues,
secondary forestry residues, sawdust, landscape care; manure and sewage sludge for
biogas; municipal waste), no stemwood (`FuelwoodRW`, `C&P_RW`) and no energy crops.
EU27 ENSPRESO 2040 (TWh): solid residues Low 496 / Med 956 / High 2,405; biogas
157 / 308 / 458; excluded crops 747 / 903 / 1,264 and stemwood 572 / 632 / 740.

Why:

- the PatEx cap was PatEx's domestic production + its "imports" (its balancing item);
  PatEx's solid-biomass production is far below Eurostat's today and its import term
  falls to 0, so the cap shrank every horizon and bound with a rising marginal value:
  PatEx does not model biomass resources, so its total is no potential;
- ENS_Med is JRC's reference case. Forest residues in it (499 TWh in 2040) exceed the
  Commission's 2040 impact assessment (SWD(2024) 63, Annex 6: forest residues 20 Mtoe,
  233 TWh; stemwood 30 Mtoe); kept uncut (user): the Commission's figures are a scenario
  of use, and its total domestic bio and waste feedstock (210-230 Mtoe, about
  2,400-2,700 TWh in 2040, with stemwood and energy plantations) is above PyPSA-Eur's;
- stemwood and energy crops left out (user): stemwood lowers the forest carbon sink
  (the Commission limits it; RED Art. 3(3c) excludes saw and veneer logs from support),
  crops compete with food and land (RED Art. 26 caps crop fuels);
- no bio imports (CAN self-sufficiency, as `self_sufficient`).

### Base year of today's bioenergy (`patex.bio_phaseout_base_year`, 2026-12-09)

PyPSA-Eur moves from today's bioenergy ("unsustainable": × 0.66 in 2030, × 0.33 in
2035, 0 from 2040) to the sustainable potential (× 0.33, 0.66, 1). Upstream takes
today's production from Eurostat 2019 whenever GB is modelled (Eurostat has no UK data
after 2019; else 2021). With `bio_phaseout_base_year: 2023` (user, 2026-12-09): Eurostat
`nrg_bal_c` PPRD 2023 per country (the fork's `energy_totals_year`; a country without
2023 data: its latest earlier year), GB = Eurostat 2019 × DUKES 2026 Table 1.1
"Bioenergy & waste" production 2023 / 2019 = 1.190 (`data/gb_bioenergy_production_
dukes.csv`; DUKES gives no split by fuel, so one ratio for solid, gaseous and liquid).
EU27 2023: solid biofuels 1,088 TWh (2019: 1,105), biogases 184, liquid biofuels 188.
Code: `build_biomass_potentials.eurostat_bio_production`.

### Biogas costs (`patex.biogas_costs`, 2026-12-09)

Upstream (technology-data v0.15.0) charges biomethane ~113 EUR/MWh: biogas "fuel" 78.8
EUR/MWh ("JRC and Zappa, from old pypsa cost assumptions", input 59 EUR/MWh, origin not
found) + the digester and upgrading investment on the `biogas to gas` link (1,201 +
214 EUR/kW in 2030, an earlier Danish Energy Agency edition; ~30 EUR/MWh at full load) +
4.6 EUR/MWh VOM. The DEA digester cost excludes feedstock ("all costs are without costs
for biomass and transport", sheet 81, note L), so the 78.8 looks like a full biogas cost
counted on top of the plant. Published biomethane production costs: ACER 2025 market
data average 61 EUR/MWh (40-86, capex + opex + feedstock, no subsidy); Ifri (June 2026,
quoting EBA) 75-80 on average, anaerobic digestion plants 54-91, large plants with the
best feedstock 45-60, small plants 90-130.

`biogas_costs: dea_v0015` (user, 2026-12-09; `process_cost_data.apply_biogas_costs`,
`data/biogas_costs_dea_v0015.csv`): feedstock = technology-data's "biogas manure" fuel
(25.2 EUR/MWh, JRC ENSPRESO cost of `MINBIOGAS1`; the potential is manure and sewage
sludge); digester ("biogas", "biogas CC") and upgrading investment, fixed O&M, VOM and
lifetime from the DEA *Technology Data – Renewable fuels* data sheets v0015 (sheets
"81 Biogas, Basic Plant, small" and "91 Upgrading Biogas, small", central values, linear between the DEA years; published
in EUR2020, converted to EUR2025, the currency year of technology-data v0.15.0, with the
euro-area HICP: × 1.2257, Eurostat `prc_hicp_aind` CP00 EA20, 128.76 / 105.05; user,
2026-12-10; runs before -ens-oil-sur-imp used the EUR2020 values): digester 1,265 / 1,101
/ 1,063 EUR/kW (2025 / 2030 / 2040; EUR2020 1,032 / 898 / 867), FOM 7.78 %/a; upgrading
237 / 184 / 157 EUR/kW, FOM 17.0 %/a, VOM 5.1 / 4.0 / 3.5 EUR/MWh. The manure feedstock
(technology-data "biogas manure", 25.2 EUR/MWh) is already EUR2025. Result ~56 EUR/MWh
of biomethane in 2030 (7 %, 20 y, full load; ~51 with the EUR2020 values), within
ACER's range. Not changed: the CO2 credit of the captured or vented
biogenic CO2, the biogas potential.

## Countries outside PatEx (2026-11-12)

Modelled countries without PatEx data (`patex.fallback_countries`: GB, NO, CH…) used to
keep PyPSA-Eur's own pathways: 2023 demand with PyPSA-Eur's fixed EU-wide shares per
horizon (EVs 20/70/100 %, methanol ships, steel and plastics routes) and, with
`reduce_space_heat_exogenously: false`, heat frozen at 2023. That is not PAC 2.0.

With `patex.fallback_demand: eu_trend` (user, 2026-11-12) they start from **their own
data** and follow **PatEx's EU trend in relative terms** ("EU" = the sum over the 25
countries of the PatEx bundle). `build_patex_demands` adds their rows to the PatEx
tables (`patex_pypsa.fallback`), so every soft-link hook treats them like PatEx
countries; import caps and the CO2-storage total still treat them as fallback.

| Item | Base year | Horizon |
|---|---|---|
| sector totals (heat, cooking, road, rail, aviation, navigation, agriculture) | PyPSA-Eur energy totals 2023 (Eurostat, JRC-IDEES) | × EU(h) / EU(2023) |
| fuel shares in a sector (electric / hydrogen / gas road, electric heat, cooking fuels…) | the country's 2023 share; PatEx-only fuels (hydrogen road, cooking per fuel…): none | EU share falling: × its relative change; rising: the country keeps its relative position in what is left to switch, 1 − s = (1 − s₂₀₂₃) × (1 − s_EU(h)) / (1 − s_EU(2023)); no base value: the EU share. Shares of one total ≤ 1 together |
| industry energy per carrier, feedstock (gas, naphtha) | Eurostat final energy (+ blast-furnace input for coal) and non-energy use, latest year with data (GB 2019), **relative to the EU sum in the same year**, × PatEx's EU values | total × EU(h)/EU(2023); carrier shares as above, renormalised to 100 %; hydrogen: EU share |
| process emissions | UNFCCC CRF 2 CO2 relative to the EU (2018, latest in the v23 file) × PatEx EU | × EU trend |
| ammonia (NH3 demand) and its route | own ammonia production (PyPSA-Eur's USGS data, latest year) | × EU ammonia production trend; the route's energy and process CO2 per tonne (PatEx EU) are taken out of the industry rows, as for PatEx countries (industry trend computed on PatEx's industry with the route added back, the scope of Eurostat) |
| electricity base load | the measured residual load in the network (the same in every horizon, audit #5; electric cooling stays in it, audit #5b) | × EU(h)/EU(2023) (`electricity base load factor`): PyPSA-Eur's electric heating exceeds NO's building electricity, so no absolute value |
| district heat share | PyPSA-Eur's 2023 share | × EU relative change (proportional, ≤ 1: full district heating is no end state) |
| district heating loss rate | — | EU rate |
| EV fleet | — | EU EVs per TWh of electric passenger-car energy × the country's |
| non-modelled CO2 (audit #10) | UNFCCC CO2 (EEA v23, latest year: 2018) of CRF 1.A.1.c, 1.B, 3.G + 3.H, **relative to the sum over the PatEx countries in that year** | × PatEx's EU value |
| waste-to-energy (non-renewable waste in power and heat plants, audit #2) | Eurostat input of non-renewable waste to electricity and heat generation (TI_EHG_E, W6100_6220), same year as the industry balance (GB 2019), **relative to the EU sum in that year** | × PatEx's EU fuel; CO2 at PatEx's EU factor |

**Why relative:** the country keeps its own starting point (GB's gas heating, NO's
electric heating and aluminium) and decarbonises at PatEx's European pace. **Why the
catch-up rule for rising shares:** multiplying a tiny base share (GB electric road
0.1 % in the 2023 data) by the EU's growth would leave it near zero in 2050; on what is
left to switch, a late starter converges as the EU approaches full adoption. **Why
industry relative to the EU in one source:** Eurostat's and PatEx's carrier
definitions differ (PatEx coal includes coke, process CO2 includes waste); the
country's position against the EU in the same source and year carries over to PatEx's
definitions. Countries without Eurostat industry data (CH) keep PyPSA-Eur's industry;
without 2023 energy totals, all of PyPSA-Eur's demand.
