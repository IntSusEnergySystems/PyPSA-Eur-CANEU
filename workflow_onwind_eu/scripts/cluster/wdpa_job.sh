#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): national protected areas of the given countries (WDPA polygons in
# data/wdpa/<ISO3>/unzipped/part_*/) appended to resources/wdpa_national.gpkg
# (prepare_wdpa.py --append). Run from workflow_onwind_eu/.
# Usage: sbatch -J onwind-wdpa --cpus-per-task=4 --mem=7600M --time=1:00:00 scripts/cluster/wdpa_job.sh AUT BGR ...
set -euo pipefail
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
../.pixi/envs/default/bin/python -I scripts/prepare_wdpa.py "$@" --append
