#!/usr/bin/env bash
# Regenerates public/styles/*.json — the Tuiles en Liberté styles that ship
# without POI layers, with extra POI symbol layers injected:
#   1. OSM Liberty's four POI layers (poi_z14, poi_z15, poi_z16 ranked by
#      importance, plus poi_transit for bus/rail/airport).
#   2. The amenity layers defined in scripts/extra-poi-layers.json (bike
#      parking, bike rental, drinking water — edit that file to add more).
#
# Injected layers are text-only: all icon-* layout/paint properties are
# stripped because every style keeps its own sprite (Liberty's POI icons are
# not in the other styles' sprites, so icons would not render). Layers with a
# "paintDark" object get it merged into "paint" for Dark Matter (dark
# background) and the key is removed everywhere else. Dark Matter also gets
# light text and a dark halo on Liberty's layers so labels stay readable.
# Basic is left untouched: it already has its own POI layer (from z14), and
# injecting Liberty's would duplicate labels.
#
# Usage: scripts/add-liberty-poi.sh [workdir]   (default: /tmp/pheme-poi-styles)
# Requires: curl, jq. Upstream styles: https://tuiles.enliberte.fr/styles/
# Existing files in the workdir are reused (offline regeneration).
# Customization recipes (zoom ranges, filters, colors): docs/map-styles.md
set -euo pipefail
cd "$(dirname "$0")/.."
WORK="${1:-/tmp/pheme-poi-styles}"
BASE="https://tuiles.enliberte.fr/styles"
EXTRA="scripts/extra-poi-layers.json"
mkdir -p "$WORK" public/styles
for f in liberty positron fiord-color toner dark-matter maptiler-3d; do
  if [ ! -s "$WORK/$f.json" ]; then
    curl -s -o "$WORK/$f.json" "$BASE/$f.json"
  fi
done

# Shared jq programs. $lib = liberty.json, $extra = extra-poi-layers.json,
# $dark = whether the target style is Dark Matter.
read -r -d '' INJECT <<'JQ' || true
def poi: $lib[0].layers | map(select(.["source-layer"]=="poi")
  | .layout |= with_entries(select(.key | startswith("icon-") | not))
  | if .paint then .paint |= with_entries(select(.key | startswith("icon-") | not)) else . end);
def extra: $extra[0] | map(
  if $dark then (.paint += (.paintDark // {}) | del(.paintDark)) else del(.paintDark) end);
JQ

for f in positron fiord-color toner maptiler-3d; do
  jq --slurpfile lib "$WORK/liberty.json" --slurpfile extra "$EXTRA" --argjson dark false \
    "$INJECT"'.layers += poi | .layers += extra' \
    "$WORK/$f.json" > "public/styles/$f.json"
done
jq --slurpfile lib "$WORK/liberty.json" --slurpfile extra "$EXTRA" --argjson dark true \
  "$INJECT"'.layers += (poi | map(.paint["text-halo-color"] = "#121212" | if .id == "poi_transit" then . else .paint["text-color"] = "#e8e8e8" end)) | .layers += extra' \
  "$WORK/dark-matter.json" > public/styles/dark-matter.json
echo "Wrote public/styles/: positron, fiord-color, toner, dark-matter, maptiler-3d (Liberty POI + scripts/extra-poi-layers.json)"
