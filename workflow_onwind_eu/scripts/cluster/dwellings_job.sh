#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): dwelling points from the national registers (prepare_dwellings.py):
# NL (Kadaster BAG extract), BE-VLG (GRAR), BE-WAL (SPW ICAR), and OpenStreetMap addresses for the countries
# given (Geofabrik extract downloaded, md5-checked, filtered with osmium, deleted).
# Run from workflow_onwind_eu/ of the worktree.
# Usage: sbatch -J onwind-dwell --cpus-per-task=8 --mem=15200M --time=1:00:00 \
#          scripts/cluster/dwellings_job.sh "nl vlg wal" "denmark:DK luxembourg:LU"
# (2026-11-26: NL + VLG + DK in 3 min, 2 GB on 16 cores)
set -euo pipefail
REG=${1:-"nl vlg"}; OSMC=${2:-""}
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
mkdir -p resources/dwellings tmp_osm
for k in $REG; do
  case $k in
    nl)  $PY -I scripts/prepare_dwellings.py nl data/registers/NL/lvbag-extract-nl.zip --procs ${SLURM_CPUS_PER_TASK:-4}
         $PY -I scripts/prepare_dwellings.py filter NL NL ;;
    vlg) $PY -I scripts/prepare_dwellings.py vlg data/registers/BE-VLG/GRAR.zip
         $PY -I scripts/prepare_dwellings.py filter BE-VLG BE ;;
    wal) $PY -I scripts/prepare_dwellings.py wal data/registers/BE-WAL/icar_adpt_csv.zip
         $PY -I scripts/prepare_dwellings.py filter BE-WAL BE ;;
  esac
done
for pair in $OSMC; do
  c=${pair%%:*}; key=${pair##*:}
  url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
  curl -sSL --retry 5 -o tmp_osm/$c-a.osm.pbf.md5 "$url.md5"
  sed -i "s/$c-latest/$c-a/" tmp_osm/$c-a.osm.pbf.md5
  curl -sSL -C - --retry 5 -o tmp_osm/$c-a.osm.pbf "$url"
  (cd tmp_osm && md5sum -c $c-a.osm.pbf.md5)
  $OSMIUM fileinfo -e tmp_osm/$c-a.osm.pbf | grep -m1 -i timestamp | sed "s/^/$c extract /" || true
  $OSMIUM tags-filter tmp_osm/$c-a.osm.pbf nwr/addr:housenumber -o tmp_osm/$c.addr.osm.pbf --overwrite
  $OSMIUM export tmp_osm/$c.addr.osm.pbf -f geojsonseq --geometry-types=point,polygon -o tmp_osm/$c.addr.geojsonseq --overwrite
  $PY -I scripts/prepare_dwellings.py osm tmp_osm/$c.addr.geojsonseq $key
  $PY -I scripts/prepare_dwellings.py filter $key $key
  rm -f tmp_osm/$c-a.osm.pbf tmp_osm/$c.addr.osm.pbf tmp_osm/$c.addr.geojsonseq
done
ls -l resources/dwellings
