#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm array job (nic6): OSM building footprints of one Geofabrik extract per task
# (line SLURM_ARRAY_TASK_ID of <list>, "<geofabrik-name> <key> <ISO2>"; md5-checked, the
# .pbf is deleted afterwards) -> resources/dwellings/<key>_bld.parquet
# (prepare_dwellings.py osm_bld), then the calibration table on the large existing
# turbines resources/dwellings/checks/<key>.csv (osm_check); and the military areas
# (landuse=military, military=*) -> resources/military/<key>.geojsonseq. Outputs that
# exist are not redone. Run from workflow_onwind_eu/.
# Usage: sbatch -J onwind-dwosm --array=1-28%4 --cpus-per-task=8 --mem=15200M --time=3:00:00 \
#          scripts/cluster/osm_dwellings_job.sh resources/osm_dwellings.txt
set -euo pipefail
read -r c key iso < <(sed -n "${SLURM_ARRAY_TASK_ID}p" "$1")
[ -n "${c:-}" ] || exit 0
PY=../.pixi/envs/default/bin/python
export PROJ_DATA=$PWD/../.pixi/envs/default/share/proj
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
T=tmp_osm/$key
mkdir -p resources/dwellings resources/military "$T"
if [ ! -s resources/dwellings/${key}_bld.parquet ] || [ ! -e resources/military/$key.geojsonseq ]; then
  url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
  curl -sSL --retry 5 -o $T/$c-d.osm.pbf.md5 "$url.md5"
  sed -i "s/$c-latest/$c-d/" $T/$c-d.osm.pbf.md5
  curl -sSL -C - --retry 5 -o $T/$c-d.osm.pbf "$url"
  (cd $T && md5sum -c $c-d.osm.pbf.md5)
  $OSMIUM fileinfo -e $T/$c-d.osm.pbf | grep -m1 -i timestamp | sed "s/^/$c extract /" || true
  $OSMIUM tags-filter $T/$c-d.osm.pbf wr/landuse=military wr/military -o $T/mil.osm.pbf --overwrite
  $OSMIUM export $T/mil.osm.pbf -f geojsonseq --geometry-types=polygon -o resources/military/$key.geojsonseq --overwrite
  if [ ! -s resources/dwellings/${key}_bld.parquet ]; then
    $OSMIUM tags-filter $T/$c-d.osm.pbf w/building r/building -o $T/bld.osm.pbf --overwrite
    # PostgreSQL COPY format (hex WKB + the two tags of the config): read in chunks
    $OSMIUM export $T/bld.osm.pbf -f pg -c scripts/cluster/osmium_export_bld.json --geometry-types=polygon -o $T/bld.pg --overwrite
    $OSMIUM tags-filter $T/$c-d.osm.pbf n/addr:housenumber -o $T/adn.osm.pbf --overwrite
    $OSMIUM export $T/adn.osm.pbf -f pg -c scripts/cluster/osmium_export_bld.json --geometry-types=point -o $T/adn.pg --overwrite
    rm -f $T/*.osm.pbf
    $PY -I scripts/prepare_dwellings.py osm_bld $T/bld.pg $T/adn.pg $key
  fi
fi
rm -rf "$T"
$PY -I scripts/prepare_dwellings.py osm_check $key $iso
echo "$key done"
