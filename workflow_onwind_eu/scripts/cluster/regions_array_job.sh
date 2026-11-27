#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm array job (nic6): one region per task, line SLURM_ARRAY_TASK_ID of <regions.txt>.
# MODE potential -> region_potential.py (extra arguments in RP_ARGS), MODE sample ->
# sample_turbines.py. A task that already has its output is skipped.
# Run from workflow_onwind_eu/ of the worktree.
# Usage: sbatch -J onwind-pot --array=1-140%40 --cpus-per-task=4 --mem=7600M --time=0:40:00 \
#          --export=ALL,MODE=potential,OUT=results/x,RP_ARGS="--variant national" \
#          scripts/cluster/regions_array_job.sh resources/regions.txt
set -euo pipefail
LIST=$1
r=$(sed -n "${SLURM_ARRAY_TASK_ID}p" "$LIST")
[ -n "$r" ] || exit 0
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
mkdir -p "$OUT"
if [ "$MODE" = potential ]; then
  [ -s "$OUT/$r.json" ] && exit 0
  $PY -I scripts/region_potential.py --region "$r" --out "$OUT" ${RP_ARGS:-} > /dev/null
else
  [ -e "$OUT/$r.csv" ] && exit 0
  $PY -I scripts/sample_turbines.py --region "$r" --out "$OUT" > /dev/null
fi
echo "$r done"
