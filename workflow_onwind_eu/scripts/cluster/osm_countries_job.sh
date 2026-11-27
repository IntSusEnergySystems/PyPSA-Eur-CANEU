#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): per Geofabrik country extract (downloaded once, md5-checked, deleted
# afterwards): the lines of the onshore-wind method (tags of prepare_osm.sh) ->
# resources/osm/<c>.geojsonseq, and the wind generators -> data/wind_turbines/<ISO2>.csv.
# Run from workflow_onwind_eu/. Arguments: <geofabrik-name>:<ISO2> pairs.
# Usage: sbatch -J onwind-osm --cpus-per-task=4 --mem=7600M --time=4:00:00 \
#          scripts/cluster/osm_countries_job.sh poland:PL estonia:EE
set -euo pipefail
PY=../.pixi/envs/default/bin/python
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
mkdir -p resources/osm data/wind_turbines tmp_osm
for pair in "$@"; do
  c=${pair%%:*}; iso=${pair##*:}
  if [ -s resources/osm/$c.geojsonseq ] && [ -s data/wind_turbines/$iso.csv ]; then echo "$c: done before"; continue; fi
  url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
  curl -sSL --retry 5 -o tmp_osm/$c-c.osm.pbf.md5 "$url.md5"
  sed -i "s/$c-latest/$c-c/" tmp_osm/$c-c.osm.pbf.md5
  t0=$(date +%s)
  curl -sSL -C - --retry 5 -o tmp_osm/$c-c.osm.pbf "$url"
  (cd tmp_osm && md5sum -c $c-c.osm.pbf.md5)
  echo "$c: $(du -h tmp_osm/$c-c.osm.pbf | cut -f1) in $(( $(date +%s) - t0 )) s"
  $OSMIUM fileinfo -e tmp_osm/$c-c.osm.pbf | grep -m1 -i timestamp | sed "s/^/$c extract /" || true
  $OSMIUM tags-filter tmp_osm/$c-c.osm.pbf \
    w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link \
    w/railway=rail w/waterway=canal,river w/power=line \
    -o tmp_osm/$c.lines.osm.pbf --overwrite
  $OSMIUM export tmp_osm/$c.lines.osm.pbf -f geojsonseq --geometry-types=linestring -o resources/osm/$c.geojsonseq --overwrite
  $OSMIUM tags-filter tmp_osm/$c-c.osm.pbf n/generator:source=wind -o tmp_osm/$c.wind.osm.pbf --overwrite
  $OSMIUM export tmp_osm/$c.wind.osm.pbf -f geojsonseq --geometry-types=point -o tmp_osm/$c.wind.geojsonseq --overwrite
  $PY -I scripts/osm_turbines_to_csv.py tmp_osm/$c.wind.geojsonseq data/wind_turbines/$iso.csv | sed "s/^/$c turbines: /"
  rm -f tmp_osm/$c-c.osm.pbf tmp_osm/$c.lines.osm.pbf tmp_osm/$c.wind.osm.pbf tmp_osm/$c.wind.geojsonseq
  echo "$c: $(wc -l < resources/osm/$c.geojsonseq) lines"
done
echo ALL_DONE
