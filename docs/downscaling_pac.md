# EU-level PatEx runs → countries with the shares of country runs (PAC shares, T38b)

**Under comparison** with the driver-based split ([downscaling.md](downscaling.md), T38) and
the country lever fit ([lever_fit.md](lever_fit.md), T39), on separate PatEx-PyPSA branches
(user, 2026-11-30). Code: `patex_pypsa/downscale_pac.py`, PatEx-PyPSA branch
`feature/eu-downscale-pac` (built on `feature/eu-downscale`, whose EU27 export, inputs and
checks it reuses). Run overlays: `config/patex/s2-pac-eu28-3h-co2-90.yaml`,
`config/patex/s2-enhanced-pac-eu28-3h-co2-90.yaml`.

Climact also delivered the PAC scenario as 27 **country runs**, each with its own lever
file, made country by country (some countries with more care than others, Climact
2026-11-27), next to one EU27 PAC run with a single lever set. The EU27 PAC run is not
the sum of the country runs (same history, different levers from 2025), so the
country runs are used only for their **distribution** (user, 2026-11-27).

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
  taken over the bundle countries (CY, MT not removed, as in downscaling.md). The EU value is the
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
- Everything else as `downscale-eu` ([downscaling.md](downscaling.md)) (EU27 CO2 intensities, no per-country CO2 weights).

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
