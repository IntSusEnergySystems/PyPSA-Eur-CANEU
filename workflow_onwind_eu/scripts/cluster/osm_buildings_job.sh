#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): OSM building footprints and address nodes of one Geofabrik extract
# (md5-checked; the .pbf is deleted afterwards) -> resources/dwellings/<key>_bld.parquet
# and <key>_addr.parquet (prepare_dwellings.py osm_bld), then the dwelling points
# <key>.parquet (osm_select, then filter: turbine addresses dropped). Run from workflow_onwind_eu/.
# Usage: sbatch -J onwind-bld --cpus-per-task=4 --mem=7600M --time=1:00:00 \
#          scripts/cluster/osm_buildings_job.sh denmark DK
set -euo pipefail
c=$1; key=$2
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
mkdir -p resources/dwellings tmp_osm
url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
curl -sSL --retry 5 -o tmp_osm/$c-b.osm.pbf.md5 "$url.md5"
sed -i "s/$c-latest/$c-b/" tmp_osm/$c-b.osm.pbf.md5
curl -sSL -C - --retry 5 -o tmp_osm/$c-b.osm.pbf "$url"
(cd tmp_osm && md5sum -c $c-b.osm.pbf.md5)
$OSMIUM fileinfo -e tmp_osm/$c-b.osm.pbf | grep -m1 -i timestamp | sed "s/^/$c extract /" || true
$OSMIUM tags-filter tmp_osm/$c-b.osm.pbf w/building r/building -o tmp_osm/$c.bld.osm.pbf --overwrite
$OSMIUM export tmp_osm/$c.bld.osm.pbf -f geojsonseq --geometry-types=polygon -o tmp_osm/$c.bld.geojsonseq --overwrite
$OSMIUM tags-filter tmp_osm/$c-b.osm.pbf n/addr:housenumber -o tmp_osm/$c.adn.osm.pbf --overwrite
$OSMIUM export tmp_osm/$c.adn.osm.pbf -f geojsonseq --geometry-types=point -o tmp_osm/$c.adn.geojsonseq --overwrite
rm -f tmp_osm/$c-b.osm.pbf tmp_osm/$c.bld.osm.pbf tmp_osm/$c.adn.osm.pbf
$PY -I scripts/prepare_dwellings.py osm_bld tmp_osm/$c.bld.geojsonseq tmp_osm/$c.adn.geojsonseq $key
rm -f tmp_osm/$c.bld.geojsonseq tmp_osm/$c.adn.geojsonseq
$PY -I scripts/prepare_dwellings.py osm_select $key
$PY -I scripts/prepare_dwellings.py filter $key $key
ls -l resources/dwellings
