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

## Pipeline (summary; details in the branch's scripts)

1. **Lever-response grid** (nic6 Slurm array): from the scenario's EU lever settings,
   one lever at a time is moved over its values (static) or over target × end year
   (dynamic levers, timing); 25 single-country PatEx runs per grid point, joined and
   exported. PatEx does not support dynamic levers with several regions, so countries
   always run one by one.
2. **Selection** (`select_levers.py`): per country and lever, a value (or a dynamic
   path), fitted on the EU totals of the bundle rows, under:
   - catch-up: countries behind the EU on a lever's indicator close part of the gap,
     countries ahead do not regress;
   - no regression in ambition (indicator not below the scenario lever's) or in
     competence (state indicators never step back);
   - EU law floors: EPBD 2024/1275 Art. 9(2) (residential primary energy use, here
     heat per m²), RED III 2023/2413 Art. 23 (renewable heating and cooling share,
     ambient heat counted, Annex VII);
   - district heat share under PyPSA-Eur's upstream ceiling (or today's share).
   Industry activity stays at the scenario's levels (user, 2026-11-28).
3. **Verification**: PatEx runs with the selected per-country lever files, one export
   per country, compared with the EU27 run; residual correction rounds for lever
   interactions.
4. **Bundle**: the verified country runs exported as a usual coupling bundle.

The fit method is being revised (joint optimisation over countries and levers,
electrification levers; rows the fork does not read, such as PatEx's heating
electricity, left out of the fit): see the branch's TODO (T39).
