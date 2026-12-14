# EU-level PatEx runs → countries (downscaling)

Some PatEx scenarios come as **one EU27 region** (e.g. Climact's S2 / S2-enhanced runs),
without country results and without their lever file. This page describes how
`patex_pypsa` splits such a run over the countries so that the fork reads it like any
country-level bundle (same files, same columns). The code is in the PatEx-PyPSA package
(`patex_pypsa/downscale.py`, `patex_pypsa/downscale_bundle.py`), separate from the
country-level export; nothing changes in this fork.

**Under comparison** (user, 2026-11-30) with two other methods, each on its own
PatEx-PyPSA branch: shares of country runs ([downscaling_pac.md](downscaling_pac.md),
T38b) and a fit of country levers ([lever_fit.md](lever_fit.md), T39). This one is on
branch `feature/eu-downscale`; run overlays `config/patex/s2-downscale-eu28-3h-co2-90.yaml`
and `config/patex/s2-enhanced-downscale-eu28-3h-co2-90.yaml`. Variant with no-regression
floors: [below](#no-regression-variant---no-regression), run overlays
`config/patex/s2-downscale-nr-eu28-3h-co2-98.yaml` and
`config/patex/s2-enhanced-downscale-nr-eu28-3h-co2-98.yaml` (2050 cap −98 % of 1990,
user 2026-11-30).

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

Industry solid waste (kiln and boiler fuel) is an energy-group carrier like the others;
the bundle turns it into CO2 (`waste fuel emission`, own bus in this fork since
2026-12-02). Its subset burned in cement and lime kilns (`solid waste kilns` →
`waste fuel emission kilns`, not in the energy balance) keeps each country's base-year
share of its solid waste, scaled to the EU total and capped at the country's solid waste
(`downscale.split_subset`).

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
     weighted by population. Upstream takes today's share from `energy_totals`
     (`energy_totals_year`), spreads it over the nodes by urban population and closes the
     gap to the maximum along `sector.district_heating.progress`; with
     `patex.district_heating` the PatEx share replaces that path, so only the maximum
     and the node split are used here. Where PatEx's base-year share is above this
     maximum (different source and year), the plain method lowers it; the no-regression
     variant raises the ceiling to it (below);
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
| `heat pump heat` (cap of `patex.heat_pump_cap`) | EU value × the country's share of the downscaled electricity for residential and services space and water heat, at most the country's decentral useful heat (useful heat × (1 − district heat share)); what a capped country cannot take goes to the others by the same key (`downscale_bundle.split_capped`; user, 2026-12-03). Why: the downscaling's electricity for building heat already carries the drivers and no-regression floors; its weak point is direct-electric heating counted as a heat-pump driver (FR), and the electricity key alone gave the Nordic countries more heat-pump heat than their decentral heat demand |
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

## No-regression variant (`--no-regression`)

Option of `downscale-eu` (user, 2026-11-30; default off). A country's transition
indicators never step back from one year written to the next (base year, then each
extra year and horizon), so that the split cannot move a country that is ahead (e.g.
in rail and bus use, in district heating) backwards while the EU moves forward:

| Indicator | Direction | Where it is enforced |
|---|---|---|
| Collective passenger modes: (rail + bus) / (rail + bus + cars + two-wheel), energy; rail includes freight (no split in the bundle) | not lower | the four mode totals: RAS with floors |
| Electric share of each electricity column of `fallback.ENERGY_SHARES` (cars, other road passenger, light road freight, road, rail, building space / water heat, cooking; not bunkers) | not lower | fuel shares: RAS with a floor on electricity |
| Electric share of industry energy (energy group, without feedstock) | not lower | industry fuel shares |
| District heat share of useful heat | not lower | district heat allocation; ceiling raised to the country's base-year share |

Rules:

- **Monotonic**: the floor is the country's value of the previous year. Floors are lower
  bounds only: countries behind still catch up faster than the EU.
- **Where the EU run itself steps back**, no country steps back more than the EU: floors
  are multiplied by the EU's own ratio (≤ 1).
- **Active set**: countries below their floor are set to it and the rest of the EU
  total is shared over the other countries as in the plain method (RAS or
  proportional), repeated until no country is below. Every category still sums to the
  EU (same checks). If the floors cannot all hold, they are scaled together by the
  largest common factor that fits (bisection, logged).

Not an indicator: **useful heat per capita (× HDD)**. Tried and dropped (user,
2026-11-30): a ceiling on it ("not higher than the previous year, or than the EU's own
rise") stops countries with low values today from converging upwards, so the gap
between countries is frozen and the EU total moves to the high-intensity countries.
Low values reflect comfort, income and climate (hot water, services space heat in
south and south-east Europe) more than efficiency; residential space heat would not
have been affected. A renovation indicator would need heat per m², which the bundle
does not carry.

Limits:

- The electric share of building heat is a share of final heat. From the base year to
  the first year written, final heat changes basis (PatEx's country efficiencies, then
  the EU decentral efficiency), so the share can dip slightly in that first step (logged
  floor factor); from the first horizon on it holds.
- District heat stays at the EU total of every year: a country held at its floor takes
  district heat from the countries above theirs.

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
| Continuity (warning, does not stop the build): per target, category and country, the change from the last observed year (base, history) to the first downscaled year against the EU's change; flagged when the ratios differ by > 0.3 and the deviation is ≥ 0.2 % of the EU value of the category | — |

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
