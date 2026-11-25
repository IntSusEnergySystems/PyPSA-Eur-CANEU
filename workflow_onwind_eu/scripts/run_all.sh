#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run region_potential.py for every region of resources/regions.gpkg (largest first),
# N in parallel, then compare.py. A data script: no model is solved (~1-2 min and
# <= 5 GB per region). Run from workflow_onwind_eu/.
# Usage: scripts/run_all.sh <outdir> [N=6]
# Extra region_potential.py arguments in RP_ARGS, e.g.
#   RP_ARGS='--variant national --override variants.national.slope_pct_glo90=15'
# Set NO_COMPARE=1 to skip compare.py.
set -euo pipefail
OUT=${1:?outdir}; N=${2:-6}
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
mkdir -p "$OUT"
$PY -c "
import geopandas as gpd
r = gpd.read_file('resources/regions.gpkg').sort_values('area_km2', ascending=False)
print('\n'.join(r['region']))" 2>/dev/null > "$OUT/regions.txt"
grep -c . "$OUT/regions.txt"
xargs -a "$OUT/regions.txt" -P "$N" -I{} sh -c \
  "[ -s '$OUT/{}.json' ] || $PY -I scripts/region_potential.py --region {} --out '$OUT' ${RP_ARGS:-} > /dev/null 2>&1 || echo 'FAILED {}'"
ls "$OUT"/*.json | wc -l
[ -n "${NO_COMPARE:-}" ] && exit 0
$PY -I scripts/compare.py --results "$OUT" \
  --enspreso ../../PATEX2PYPSA/private_notes/onshore_research/ENSPRESO_WIND_ONSHORE_OFFSHORE.XLSX \
  --caps ../data/onshore_wind_potential.csv --out "$OUT/comparison"
