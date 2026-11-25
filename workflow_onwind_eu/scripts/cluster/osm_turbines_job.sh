#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Slurm job (nic6): download one Geofabrik extract (md5-checked), keep the wind
# generators (power=generator + generator:source=wind, nodes) and export them as a
# GeoJSON sequence; the .pbf is deleted afterwards.
# Usage: sbatch -J onwind-turb --cpus-per-task=1 --mem=3800M --time=1:30:00 \
#          osm_turbines_job.sh <workdir> <geofabrik-name>
set -euo pipefail
WORK=$1; c=$2
mkdir -p "$WORK/pbf" "$WORK/turbines"
cd "$WORK"
OSMIUM="$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium"
url=https://download.geofabrik.de/europe/$c-latest.osm.pbf
curl -sSL --retry 5 -o pbf/$c-t.osm.pbf.md5 "$url.md5"
sed -i "s/$c-latest/$c-t/" pbf/$c-t.osm.pbf.md5
curl -sSL -C - --retry 5 -o pbf/$c-t.osm.pbf "$url"
(cd pbf && md5sum -c $c-t.osm.pbf.md5)
$OSMIUM tags-filter pbf/$c-t.osm.pbf n/generator:source=wind -o pbf/$c.wind.osm.pbf --overwrite
$OSMIUM export pbf/$c.wind.osm.pbf -f geojsonseq --geometry-types=point -o turbines/$c.geojsonseq --overwrite
$OSMIUM fileinfo -e pbf/$c-t.osm.pbf | grep -m1 -i timestamp | sed "s/^/$c extract /" || true
rm -f pbf/$c-t.osm.pbf pbf/$c.wind.osm.pbf
echo "$c: $(wc -l < turbines/$c.geojsonseq) turbines"
