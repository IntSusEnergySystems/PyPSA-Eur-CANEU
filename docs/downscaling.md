# EU-level PatEx runs → countries (downscaling)

Some PatEx scenarios come as **one EU27 region** (e.g. Climact's S2 / S2-enhanced runs),
without country results and without their lever file. This page describes how
`patex_pypsa` splits such a run over the countries so that the fork reads it like any
country-level bundle (same files, same columns). The code is in the PatEx-PyPSA package
(`patex_pypsa/downscale.py`, `patex_pypsa/downscale_bundle.py`), separate from the
country-level export; nothing changes in this fork.

## Pipeline

```
patex-pypsa export-coupling --pkl <eu_run>.pkl --coupling-dir runs/<s>/eu27 \
    --horizons 2023,2030,2035,2040,2050 --levers-default 2 --levers-file <levers.json>
                                     EU27 bundle with the usual mapping (one region)
patex-pypsa downscale-base --pkl <country_run>.pkl --coupling-dir runs/<country_run> \
    --year 2021                      base-year country files of a country-level PatEx run
patex-pypsa downscale-eu --eu-dir runs/<s>/eu27 --base-dir runs/<country_run> \
    --out-dir runs/<s> --horizons 2030,2035,2040,2050 --hdd nrg_chdd_a.csv \
    --pop-hist demo_pjan.csv --pop-proj proj_23np.csv --dh-resources resources/<run>
                                     per-country bundle runs/<s>/pypsa_inputs
                                     + runs/<s>/downscale_checks.csv
```

`patex.coupling_dir` then points to `runs/<s>` (e.g.
`config/patex/s2-enhanced-eu28-3h-co2-90.yaml`).

## Inputs

| Input | Source | Used for |
|---|---|---|
| EU27 bundle | PatEx EU run, exported with the usual extraction rules | every EU total per category and horizon |
| Base-year country data | a country-level PatEx run, **year 2021 only** (last observed year in PatEx, `RunContext.base_year`; identical whatever the levers) | country shares, base intensities, base fuel shares, base district heat, base useful heat |
| Heating degree days | Eurostat `nrg_chdd_a` (downloaded 2026-11-25, last update 2026-05-08); normal = 1991–2020 mean | weather correction of the base space heat, heat driver |
| Population | Eurostat `demo_pjan` (to 2021) and EUROPOP2023 baseline `proj_23np` (from 2022), downloaded 2026-11-25 | drivers, CO2-storage key |
| District heating ceiling | this fork's `resources/<run>/pop_layout.csv` and `district_heat_share.csv` (PyPSA-Eur upstream data, `energy.energy_totals_year`) | maximum district-heat share per country |
| Heating levers of the EU run | inferred when the run comes without its lever file (below) | heating efficiencies of the EU27 export |

No projection of another PatEx scenario is used: the country run only provides
observed-year values (user, 2026-11-25).

## Method

### Sector totals: driver × intensity, partial convergence

For each energy-totals total (all fuels of a use), the country's intensity per driver
relative to the EU's, `r_c = (x_c / d_c) / (X_EU / D_EU)` in the base year, closes part
of its gap to 1 by the horizon:

    r_c(t) = 1 + (r_c(t0) − 1) · (1 − α · min(1, (t − t0) / (T − t0)))
    x_c(t) = X_EU(t) · r_c(t) d_c(t) / Σ_k r_k(t) d_k(t)

with α = 0.5 and T = 2050 (user, 2026-11-25), t0 the base year. Drivers:

| Totals | Driver | Convergence |
|---|---|---|
| space heat (residential, services) | population × normal HDD (base values weather-corrected: × HDD_normal / HDD_base) | yes |
| other building uses, road, rail, domestic aviation and navigation, base load, cooling | population | yes |
| international aviation and navigation, agriculture | base shares (fixed) | no |
| industry (energy, feedstock, process emissions), ammonia production | base shares (fixed) | no: where industry sits is structure, not a lag |
| supply (imports, domestic production by fuel) | base shares (fixed) | no |

### Fuel shares: catch-up

Within each total, a country's fuel share follows the EU with the rule of
`fallback.relative_share`: a share the EU raises closes the country's gap as fast as the
EU closes its own, `1 − s_c(t) = (1 − s_c(t0)) (1 − s_EU(t)) / (1 − s_EU(t0))`; a share the
EU lowers falls in proportion, `s_c(t) = s_c(t0) s_EU(t) / s_EU(t0)`. Countries behind in
electrification therefore catch up instead of keeping a small absolute value.

### Reconciliation

Totals are scaled to the EU value. Fuels × countries are fitted by iterative
proportional fitting (RAS) on the country totals and the EU fuel totals, so that every
fuel adds up to the EU in every category.

### Building heat: useful basis and district heating

Heat is split on **useful heat** (what the buildings need), not final energy, whose value
depends on the share of heat pumps (the country-level export does the same, audit #4):

1. Base useful heat per country and use = PatEx 2021 carriers × PatEx 2021 efficiencies
   (`heat.useful_heat`; observed year, lever-independent); EU useful heat at the horizon =
   EU final × EU efficiency of the export.
2. Useful heat per country and use = driver × intensity with convergence (above).
3. District heat per country, horizon after horizon from the base year (user,
   2026-11-25):
   - ceiling per country = PyPSA-Eur upstream maximum
     (`build_district_heat_share`): per node max(urban fraction × `potential` (0.6),
     today's share), the urban fraction raised to today's share where lower; nodes
     weighted by population;
   - each country keeps its previous district heat, capped at ceiling × its useful heat;
   - an EU increase is shared in proportion to each country's room,
     (ceiling − share) × useful heat, so no country passes its ceiling; an EU decrease is
     taken in proportion to each country's district heat;
   - EU district heat the ceilings cannot take (surplus) is served by decentral heating
     (logged; the countries' final heat then rises).
4. Decentral efficiency per use = (EU useful − EU district heat) / (EU final − EU district
   heat), with the district heat split over the uses as allocated. Country final heat =
   district heat (efficiency 1) + decentral useful / decentral efficiency; the country's
   heating efficiency (`total {sector} {use} efficiency`) = useful / final, so that the
   fork's heat demand (final × efficiency) is the downscaled useful heat.

### Other items

| Item | Rule |
|---|---|
| District heating delivered, losses | district heat × EU ratios |
| EV fleets (BEV, PHEV) | EU fleet × the country's share of electric passenger-car energy |
| `co2 stored` | EU value split by population: the fork uses only the total over the PatEx countries (`_co2_storage.py`); storage sites come from its own data |
| Waste to energy, non-modelled CO2 | EU value × the country's base-year share (PatEx country run, same items) |
| Agriculture | carriers at base shares with catch-up, then split into PyPSA-Eur uses with each country's use shares (as the country export) |
| Ammonia route | production at base shares; carriers and process CO2 at the EU's per-tonne values |
| CO2 intensities | EU27 values; no per-country CO2 weights (the fork then uses EU27's) |
| CO2 factors | the country run's (dataset values per country) |
| Years ≤ base year | the country run's values (history); `--extra-years` (the fork's `energy_totals_year`, used by the fallback countries' EU trend) are downscaled like the horizons |
| Cyprus, Malta | in EU27, not modelled: not taken out, their demand is spread over the other countries (user, 2026-11-25) |

### Heating levers of an EU run without lever file

The heating efficiencies of the EU27 export depend on the levers of the run
(`heat.load_heat_technologies`). `scripts/infer_heat_levers.py` fits the levers
`energy-efficiency`, `technology-mix_heating_hotwater_{residential,non-residential}` and
`solid-biomass_{residential,non-residential}` to the run's final building energy by
carrier, with PatEx's calibration rates (frozen at the last observed year, so
lever-independent) taken from a reference run with known levers. The result is checked
with a PatEx run at the inferred levers (carrier shares must match) and passed to the
export with `--levers-file`.

## Variant: shares of a sister scenario's country runs (T38b, under comparison)

Climact also delivered the PAC scenario as 27 **country runs**, each with its own lever
file, made country by country (some countries with more care than others, Climact
2026-11-27), next to one EU27 PAC run with a single lever set. The EU27 PAC run is not
the sum of the country runs (same history, different levers from 2025), so the
country runs are used only for their **distribution** (user, 2026-11-27). Code:
`patex_pypsa/downscale_pac.py` (PatEx-PyPSA branch `feature/eu-downscale-pac`).

```
patex-pypsa export-coupling --pkl PAC/<CC>.pkl --levers-file PAC/<CC>.json \
    --coupling-dir runs/PAC/countries/<CC> ...      one bundle per country run, own levers
patex-pypsa merge-bundles --out-dir runs/PAC/merged --scenario-id PAC runs/PAC/countries/*
patex-pypsa export-coupling --pkl <s>.pkl --levers-file <s>.json --coupling-dir runs/<s>-pac/eu27 ...
patex-pypsa downscale-pac --eu-dir runs/<s>-pac/eu27 --share-dir runs/PAC/merged \
    --out-dir runs/<s>-pac --horizons 2030,2035,2040,2050 --dh-resources resources/<run> \
    --pop-hist demo_pjan.csv --pop-proj proj_23np.csv [--compare-dir runs/<s>-old]
```

- **Every row of the long table** (target, category, year written): country value = EU
  value × the country's share of the same row and year in the country runs, the share
  taken over the bundle countries (CY, MT not removed, as above). The EU value is the
  only thing taken from the EU run; the distribution, fuel mix within a country
  included, is the country runs'.
- **Coarser key** where the country runs hold less than 1 % of the EU value
  (`--min-cover`): the category's parents (e.g. `hydrogen road` → `total road`,
  industry carrier → its group, ammonia route carrier → ammonia production), then the
  whole target. Every such row is listed in the diagnostics.
- **Carriers within one total** (`ENERGY_SHARES`, e.g. electricity / hydrogen / gas of
  `total road`): split row by row, a carrier and its total follow different country
  shares, so a country's carriers could exceed its total (the fork takes road oil as
  total − carriers). Per group and year, RAS keeps the country totals (country-run
  shares) and the EU carriers, starting from each country run's own mix (plus 1e-3 ×
  the EU mix so that RAS stays feasible where the country runs have zeros).
- **Heating efficiencies**: the country run's own (its levers) × one factor per use and
  year, so that useful heat adds up to the EU run's. A country-run efficiency outside
  0.3–6 is replaced by the EU run's first (e.g. one country run with ambient heat for
  hot water far above its whole hot-water demand), so that one run does not move the
  factor of all the others.
- **Agriculture uses** split like every row (each country run's export already applied
  that country's JRC-IDEES use shares).
- **District heat**: the country runs' shares, no ceiling (the scenario's choice); the
  fork's hard limit (no node share above 1 once spread by urban population,
  `build_district_heat_share`) stops the build, PyPSA-Eur's upstream ceiling is only
  reported.
- **History** (≤ 2021): the country runs' (the same in every PatEx run of one dataset).
- Everything else as `downscale-eu` (EU27 CO2 intensities, no per-country CO2 weights).

**Diagnostics** (`runs/<s>-pac/distribution_checks/`, page *Distribution checks* of the
data report): negative values in the country runs; carriers moved by the RAS by more than
5 % of the country total; carriers above their total after it (stops the build); rows on
a coarser key; rows where the EU value is more than 3× or less
than ⅓ of the country runs' sum (the distribution of a small quantity then carries a
large one); a country's sector share changing by more than 40 % between two written
years (discontinuities of single country runs); per-capita sector energy changing more
than 2× (or less than ½) the EU's change since 2021; heating-efficiency factors outside
0.8–1.25 and replaced country efficiencies; district heat vs the ceilings; sector totals vs the other method.

**Why.** The country runs carry what a split by drivers cannot know (national choices on
heat pumps, district heating, refinery closures, industry relocation), set by the
scenario's authors. Their weakness: where the EU run departs strongly from the sister
scenario in one row, the sister's distribution of that row may not fit it; the
amplification check lists those rows.

## Checks

`downscale-eu` stops if a check fails and writes them all to `downscale_checks.csv`:

| Check | Tolerance |
|---|---|
| Every **energy vector** (electricity, hydrogen, gas, oil, coal, solid biomass, waste, low-temperature heat, district heat, process CO2, CO2 stored, supply per fuel): Σ countries = EU, every year written | 1e-6 relative |
| Every (target, category, year) of the long table, sector totals included | 1e-6; agriculture uses 1e-2 (per-country use shares, by design); final heat per use 5e-3 (only with a district-heat surplus) |
| Every column of the bundle files per horizon | 1e-6 or 1e-5 TWh per country (6-decimal files) |
| Useful heat: Σ countries (final × efficiency) = EU | 1e-6 |
| District heat share of useful heat ≤ ceiling, every country | 1e-6 |
| No NaN, no negative value | — |

The fork's own checks still apply after a run (`check_network_ledger.py`: network vs
bundle per country and carrier).

## Validation (backtest)

`scripts/backtest_downscale.py` sums a country-level PatEx run to the EU, downscales it
back with several settings (frozen shares, drivers with α = 0 / 0.5 / 1, catch-up or
proportional fuel shares) and compares with PatEx's country values (results in the
private findings, not here). The catch-up rule matched the country run better than
proportional fuel shares; intensity convergence lowered the match with the country run,
whose levers keep per-capita differences; α = 0.5 is a scenario choice (convergence of
countries lagging behind), not a calibration.

## Why

- **Observed base year only.** PatEx's years after 2021 depend on the levers (e.g.
  transport in 2023 differs between lever settings), so a country run of another scenario
  would carry its own projection into the split.
- **Drivers and convergence.** Downscaling regional scenario results to countries with
  activity drivers and converging intensities is the usual approach for integrated
  assessment scenarios: Gidden et al. (2019) distribute regional values to countries with
  country emission intensities converging within each region; van Vuuren et al. (2007)
  introduced convergence-based downscaling of GDP and emissions from world regions to
  countries. Here the intensity is energy per driver (population, population × HDD),
  and the convergence keeps countries that lag behind today from keeping very small
  values while others grow.
- **Useful heat.** Final heat depends on the heat-pump share; useful heat follows
  buildings and climate. With one EU efficiency per country, district-heated countries
  would get an inflated heat demand.
- **District heating ceiling from PyPSA-Eur.** The same maximum the model applies to its
  own countries (`sector.district_heating.potential`), so the allocation never asks a
  country for more district heating than PyPSA-Eur deems possible.
- **Fixed shares for industry, bunkers and supply.** Their location is structure
  (plants, ports, resources), not a gap to close.

## References

- Gidden, M. J., Riahi, K., Smith, S. J., et al. (2019). Global emissions pathways under
  different socioeconomic scenarios for use in CMIP6: a dataset of harmonized emissions
  trajectories through the end of the century. *Geoscientific Model Development* 12(4),
  1443–1475. https://doi.org/10.5194/gmd-12-1443-2019
- van Vuuren, D. P., Lucas, P. L., Hilderink, H. (2007). Downscaling drivers of global
  environmental change: Enabling use of global SRES scenarios at the national and grid
  levels. *Global Environmental Change* 17(1), 114–130.
  https://doi.org/10.1016/j.gloenvcha.2006.04.004
- Eurostat: `nrg_chdd_a` (cooling and heating degree days), `demo_pjan` (population on
  1 January), `proj_23np` (EUROPOP2023 population projections), SDMX API, retrieved
  2026-11-25.
