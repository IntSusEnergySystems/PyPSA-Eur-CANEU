# EU-level PatEx scenarios as country runs with fitted levers (T39)

**Under comparison** (user, 2026-11-30) with the driver-based split
([downscaling.md](downscaling.md), T38) and the split with the shares of country runs
([downscaling_pac.md](downscaling_pac.md), T38b). Code: PatEx-PyPSA branch
`feature/lever-fit` (`scripts/lever_grid.py`, `scripts/select_levers.py`,
`scripts/cluster/patex_grid_job.sh`). Run overlays: `config/patex/s2-levers-eu28-3h-co2-90.yaml`,
`config/patex/s2-enhanced-levers-eu28-3h-co2-90.yaml`.

Climact's S2 and S2-enhanced come as one EU27 PatEx run. Instead of splitting their
results, this method reruns PatEx for each of the 25 PatEx countries with its own
lever settings, chosen so that the countries add up to the EU27 run on every quantity
the fork reads from the bundle. Each country's result is then a genuine PatEx run
(internally consistent: stocks, efficiencies, carriers).

## Pipeline

1. **Lever-response grid** (nic6 Slurm array, `scripts/lever_grid.py`,
   `scripts/cluster/patex_grid_job.sh`): from the scenario's own lever file, one lever at
   a time is moved over 1, 1.5 … 4 (static) or over target × end year (dynamic levers:
   main building levers, linear from 2022 to 2030 … 2050); 25 single-country PatEx runs
   per grid point, joined and exported. PatEx does not support dynamic levers with several
   regions, so countries always run one by one. Lever sets: demand drivers (buildings,
   transport, industry), building levers (renovation depth, comfort temperature, hot-water
   needs, renovation obligations by class, floor area, equipment efficiency, demolition),
   timing variants, and electrification levers (electricity for cooking and other uses,
   services cooling, hydrogen in buildings, low-emission trucks, retrofits of combustion
   vehicles, road electrification).
2. **Joint fit** (`scripts/fit_levers.py`, Gurobi on nic6 or HiGHS): one mixed-integer
   linear programme over every (country, lever) choice: a static value anywhere in
   [1, 4] (grid responses interpolated between breakpoints, in binary SOS2 form) or one
   dynamic variant. Country totals = baseline + additive lever effects. Objective:
   - every bundle row the fork reads, per horizon, in units of its tolerance (2 % of the
     EU value, floors per unit), cheap inside the tolerance and expensive beyond it;
     aggregate rows (electricity loads, building useful heat, hydrogen, methane) weighted
     5×;
   - catch-up as a soft term: each country's lever indicator close to a target where
     countries behind the EU27 run close part of their gap (α technology 0.6, efficiency
     0.4, structural 0);
   - EPBD 2024/1275 Art. 9(2) on each country's combined residential heat per m²
     (−16 % by 2030, −20 % by 2035 vs 2021), excess penalised;
   - small tie-breaks: static values before dynamic ones, the scenario's value where a
     lever does not move its indicator.
   Hard rules, per option and country: no regression in ambition (indicator at every
   horizon at least as ambitious as with the scenario's lever value) or competence (state
   indicators never step back), RED III 2023/2413 Art. 23 floor to 2030 (renewable heat
   share, ambient heat counted, Annex VII), district-heat share under PyPSA-Eur's
   upstream ceiling (or today's share). Where no option meets every rule, rules are
   relaxed in this order: law floors, competence, district-heat ceiling, ambition (logged).
   Industry activity stays at the scenario's levels.
3. **Verification and correction**: PatEx runs with the fitted per-country lever files,
   one export per country (`scripts/cluster/verify_levers_job.sh`); the verified −
   estimated residual (lever interactions: effects of several heat levers do not add up)
   is added to the baseline and the fit is solved again, until estimate and verification
   agree. Corrections accumulate over rounds (previous baseline + its residual), and
   each (country, lever) stays within ±0.5 lever units of its previous choice
   (`--trust`): without it, a correction round picked a more aggressive set of heat
   levers whose interactions were larger again.
4. **Bundle**: the verified country runs exported as a usual coupling bundle.

## Why

- **Only rows the fork reads.** PatEx's electricity for space and water heating, and the
  building electricity totals that include it, are not PyPSA demand: the fork builds its
  own heat pumps and resistive heaters from useful heat, and the building load is
  `electricity base load` plus the cooling columns ([energy.md](energy.md), audit #5).
  Fitting them set a false target that worked against the heat reduction.
- **Joint choice instead of one shift per lever.** With every (country, lever) chosen at
  once, the fit can trade levers: cut heat with renovation and hot-water levers, which
  leave electricity alone, rather than with comfort temperature and floor area, which also
  cut cooling and base load; raise electricity with electrification levers, which raise
  ambition, rather than by lowering efficiency.
- **Cooling penetration without an ambition order.** Building cooling follows climate and
  comfort (adaptation), not decarbonisation ambition; the levers stay free in [1, 4]
  (user, 2026-11-30).
- **Law floors.** EPBD and RED III are the binding EU targets for building energy and
  renewable heat over the horizons modelled; they apply per Member State.

## Known limits

The grid levers cannot reach some EU27-run quantities without a regression: services
cooling (cooling penetration already at its maximum), light road freight (activity and
its electricity: the EU27 run's light-truck share differs and the freight-demand lever
would have to lower ambition), and S2-enhanced's 2050 residential space heat (the EU27
run's EU-average stock is near passive-house level). These go to Climact; the fit
leaves them outside the tolerance rather than distorting other levers. Figures: private
findings.
