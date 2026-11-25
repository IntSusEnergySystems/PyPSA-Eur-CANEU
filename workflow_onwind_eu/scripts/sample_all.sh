#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# sample_turbines.py for every region of the countries that have data/wind_turbines/<ISO2>.csv,
# N in parallel (data script, no model). Run from workflow_onwind_eu/.
# Usage: scripts/sample_all.sh <outdir> [N=6]
set -euo pipefail
OUT=${1:?outdir}; N=${2:-6}
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
mkdir -p "$OUT"
cc=$(ls data/wind_turbines/*.csv | xargs -n1 basename | sed 's/.csv//' | tr '\n' ' ')
$PY -c "
import geopandas as gpd
r = gpd.read_file('resources/regions.gpkg')
print('\n'.join(r[r.country.isin('$cc'.split())].sort_values('area_km2', ascending=False)['region']))" 2>/dev/null > "$OUT/regions.txt"
xargs -a "$OUT/regions.txt" -P "$N" -I{} sh -c \
  "[ -e '$OUT/{}.csv' ] || $PY -I scripts/sample_turbines.py --region {} --out '$OUT' > /dev/null 2>&1 || echo 'FAILED {}'"
