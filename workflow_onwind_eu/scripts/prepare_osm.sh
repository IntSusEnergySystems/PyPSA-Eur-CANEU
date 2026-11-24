#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Filter the Geofabrik country extracts (data/osm_pbf/*.osm.pbf) to the lines the
# method needs (roads motorway..secondary, railways, canals and rivers, power
# lines) and export them as GeoJSON sequences; scripts/osm_to_gpkg.py then writes
# resources/osm_lines.gpkg. Run from workflow_onwind_eu/.
set -euo pipefail
OSMIUM="${OSMIUM:-$HOME/.pixi/bin/pixi exec --spec osmium-tool osmium}"
mkdir -p resources/osm
for f in data/osm_pbf/*-latest.osm.pbf; do
  c=$(basename "$f" -latest.osm.pbf)
  out=resources/osm/$c.geojsonseq
  [ -s "$out" ] && continue
  $OSMIUM tags-filter "$f" \
    w/highway=motorway,motorway_link,trunk,trunk_link,primary,primary_link,secondary,secondary_link \
    w/railway=rail w/waterway=canal,river w/power=line \
    -o resources/osm/$c.filtered.osm.pbf --overwrite
  $OSMIUM export resources/osm/$c.filtered.osm.pbf -f geojsonseq \
    --geometry-types=linestring -o "$out" --overwrite
  rm resources/osm/$c.filtered.osm.pbf
  echo "$c done: $(wc -l < "$out") lines"
done
