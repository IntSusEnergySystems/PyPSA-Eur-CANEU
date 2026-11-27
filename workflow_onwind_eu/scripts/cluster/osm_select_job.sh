#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): dwelling points <key>.parquet from the OSM building tables
# (prepare_dwellings.py osm_select --mode addr_res, then filter: points within 30 m of a
# turbine dropped) for the "<key> <ISO2>" pairs given. Run from workflow_onwind_eu/.
# Usage: sbatch -J onwind-dwsel --cpus-per-task=4 --mem=7600M --time=0:30:00 \
#          scripts/cluster/osm_select_job.sh "DE DE" "FR FR" ...
set -euo pipefail
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
for pair in "$@"; do
  read -r key iso <<< "$pair"
  $PY -I scripts/prepare_dwellings.py osm_select $key --mode addr_res
  $PY -I scripts/prepare_dwellings.py filter $key $iso
done
ls -l resources/dwellings
