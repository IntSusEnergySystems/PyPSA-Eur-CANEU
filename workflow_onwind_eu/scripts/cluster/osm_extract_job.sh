#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): download Geofabrik extracts (sequentially, md5-checked), filter them
# to the lines of the onshore-wind method (same tags as scripts/prepare_osm.sh) and
# export GeoJSON sequences; the large .pbf files are deleted afterwards.
# Usage: sbatch -J onwind-osm --cpus-per-task=4 --mem=7600M --time=3:00:00 \
#          osm_extract_job.sh <workdir> <geofabrik-name> [...]
set -euo pipefail
WORK=$1; shift
mkdir -p "$WORK/pbf" "$WORK/osm"
cd "$WORK"
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
for c in "$@"; do
  out=osm/$c.geojsonseq
  if [ -s "$out" ]; then echo "$c: already done"; continue; fi
  url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
  curl -sSL --retry 5 -o pbf/$c-latest.osm.pbf.md5 "$url.md5"
  t0=$(date +%s)
  curl -sSL -C - --retry 5 -o pbf/$c-latest.osm.pbf "$url"
  (cd pbf && md5sum -c $c-latest.osm.pbf.md5)
  echo "$c: $(du -h pbf/$c-latest.osm.pbf | cut -f1) in $(( $(date +%s) - t0 )) s"
  $OSMIUM tags-filter pbf/$c-latest.osm.pbf \
    w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link \
    w/railway=rail w/waterway=canal,river w/power=line \
    -o pbf/$c.filtered.osm.pbf --overwrite
  $OSMIUM export pbf/$c.filtered.osm.pbf -f geojsonseq --geometry-types=linestring -o "$out" --overwrite
  $OSMIUM fileinfo -e pbf/$c-latest.osm.pbf | grep -m1 -i "timestamp" | sed "s/^/$c extract /" || true
  rm -f pbf/$c-latest.osm.pbf pbf/$c.filtered.osm.pbf
  echo "$c: $(wc -l < "$out") lines"
done
echo ALL_DONE
