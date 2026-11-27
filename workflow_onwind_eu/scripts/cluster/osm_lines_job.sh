#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): append the line layers of the given countries (resources/osm/<c>.geojsonseq,
# osm_countries_job.sh) to resources/osm_lines.gpkg (osm_to_gpkg.py --append). Run from workflow_onwind_eu/.
# Usage: sbatch -J onwind-lines --cpus-per-task=4 --mem=7600M --time=2:00:00 scripts/cluster/osm_lines_job.sh poland estonia ...
set -euo pipefail
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
args=(); for c in "$@"; do args+=(resources/osm/$c.geojsonseq); done
../.pixi/envs/default/bin/python -I scripts/osm_to_gpkg.py "${args[@]}" --append
