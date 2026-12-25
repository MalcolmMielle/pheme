# Map styles: customizing *when* features are shown

The basemap is a **style JSON**: an ordered list of *layers* drawn over the
vector tiles from [Tuiles en Liberté](https://tuiles.enliberte.fr) (one
`planet.pmtiles` file, OpenMapTiles schema, updated weekly, max zoom 14 —
deeper zooms are overzoomed from z14 data). Each layer says *which* features
to draw (filter), *when* (zoom range), and *how* (layout/paint). This document
covers the "when" part; for the layer model itself, see the style JSONs
themselves — they are the reference.

Three things decide whether a feature is visible at a given moment:

1. **Zoom range** — the layer's `minzoom` / `maxzoom`.
2. **Filter** — whether the feature's attributes match the layer's `filter`.
3. **Label collision** — for `symbol` layers, MapLibre hides labels that would
   overlap higher-priority ones, so dense areas show fewer labels even when
   zoom and filter match.

## Where the rules live

| File | Role |
| ---- | ---- |
| `react-app/scripts/extra-poi-layers.json` | The amenity layers injected into the five vendored styles (bike parking, bike rental, drinking water). **Edit this to change when they appear.** |
| `react-app/public/styles/*.json` | Generated output (upstream style + injected layers). Do not edit by hand — regenerate. |
| `react-app/scripts/add-liberty-poi.sh` | Regenerates `public/styles/` from upstream + the two inputs above. |
| `react-app/src/mapStyle.ts` | Style list, picker labels, and the per-theme defaults (`AUTO_LIGHT` / `AUTO_DARK`). Not per-feature timing. |
| Bright, Basic, OSM Liberty | Loaded remotely from upstream; to customize them, vendor them first (see below). |
| `app/places/poi_types.py` + `react-app/src/poiStyle.ts` | **POI type filtering** — which place types are drawn at all (the catalog + each user's visible subset). Pre-composed into the style object before load; no regeneration needed. See [POI types](poi-types.md). |

The vendored styles are Positron, Fiord Color, Toner, Dark Matter and
MapTiler 3D (the "+ POI" entries in the picker). Basic keeps its own single
POI layer and is not modified.

The vendored styles are referenced as `/styles/<id>.json`, so the server
must serve that path from `react-app/dist/styles/` (the Vite dev server does
this automatically from `public/`; the FastAPI backend mounts `dist/styles`
at `/styles` — see `app/main.py`). If a deployment serves the SPA but not
`/styles/*`, those styles fail to load and the map is left without a style.

### Broken sprite reference upstream (worked around in the app)

The remotely-loaded OSM Liberty style references a fill-pattern image,
`pedestrian_polygon` (its `road_area_pattern` layer fills pedestrian,
platform and bridge polygons with it), that the upstream sprite
(`tuiles.enliberte.fr/sprites/liberty`) does not contain. With the image
missing, MapLibre draws the layer with **stale pattern uniforms** left over
from earlier draws, applied to the current tile's sprite atlas — the
polygons get tiled with whatever icon sits at those atlas pixels, which
changes with the visible POI subset (a screen-filling grid of POI icons).
`react-app/src/missingStyleImages.ts` supplies the image through MapLibre's
missing-style-image resolver (registered in `MapView` when the map instance
is created; it persists across style switches). The artwork is cropped from
the original OSM Liberty sprite (`public/sprites/pedestrian_polygon[@2x].png`,
maputnik/osm-liberty, design CC-BY 3.0 — OSM Liberty is credited in the map
attribution). If upstream ever fixes their sprite, the resolver never fires
and the workaround can be deleted.

Note the two filtering levels compose: the runtime POI type filter (above)
restricts *which types* are drawn, while the layer rules below control *when*
(zoom, rank) and *how* each type is drawn. A type hidden by the user stays
hidden regardless of its layer's zoom range.

## Mechanism 1: zoom range — `minzoom` / `maxzoom`

A layer renders only when `minzoom ≤ zoom < maxzoom`. `minzoom` defaults to 0
(always visible); `maxzoom` is optional (no upper bound). Current values of
the injected layers:

| Layer id | minzoom | What it shows |
| -------- | ------- | ------------- |
| `poi_transit` | 0 (omitted) | bus / rail / airport POIs, `{name_en}` |
| `poi_z14` | 14 | POIs with rank 1–6 (most important) |
| `poi_z15` | 15 | POIs with rank 7–19 |
| `poi_z16` | 16 | POIs with rank ≥ 20 |
| `bicycle_parking_name` | 15 | named bike parkings, label = name |
| `bicycle_parking_generic` | 16 | unnamed bike parkings, label = "Bike parking" |
| `bicycle_rental` | 15 | name, else "Bike rental" |
| `drinking_water` | 16 | name, else "Drinking water" |

Notes:

- **Rank**: lower = more important. Liberty's layers use rank 1–6 at z14,
  7–19 at z15, ≥ 20 at z16, so important POIs appear earlier. In the current
  tiles rank runs from 1 to ~761.
- **Overzoom**: tiles stop at z14, so layers with `minzoom` 15/16 draw from
  overzoomed z14 data. That works, but the underlying feature set is the
  z14 one.
- Named/unnamed splits (e.g. the two bike-parking layers) exist to avoid
  duplicate labels: one layer matches `["has", "name"]`, the other
  `["!", ["has", "name"]]`.

## Mechanism 2: filters — which features qualify

`filter` is a MapLibre expression array. The patterns used in this project:

```jsonc
["==", ["get", "class"], "bicycle_parking"]        // attribute equals value
["has", "name"]                                     // attribute present
["!", ["has", "name"]]                              // attribute absent
[">=", ["get", "rank"], 20]                         // numeric comparison
["in", "class", "bus", "rail", "airport"]           // one of several values
["all", /* … */]                                    // combine conditions
```

`layout.text-field` accepts either a token string (`"{name}"`) or an
expression, e.g. `["coalesce", ["get", "name"], "Bike rental"]` (fallback
label when the feature is unnamed).

To discover which `class` values exist in the data, inspect a tile (the `poi`
source-layer) or the OpenMapTiles schema. In the current tiles, frequent
classes include `shop`, `restaurant`, `bicycle_parking`, `waste_basket`,
`cafe`, `bollard`, `toilets`, `drinking_water`, `parking`, `bicycle_rental`,
`motorcycle_parking`.

## Recipes

All recipes edit `react-app/scripts/extra-poi-layers.json` (or a vendored
style JSON), then regenerate — see [Workflow](#workflow-after-any-edit).

**Show bike parking earlier.** Lower `minzoom` on `bicycle_parking_name`
(15 → 14) and/or `bicycle_parking_generic` (16 → 15). Expect more clutter in
dense areas.

**Show fewer POI labels (declutter).** Add a rank cap to the layer's filter,
e.g. keep only important features:

```jsonc
"filter": ["all",
  ["==", ["get", "class"], "bicycle_parking"],
  ["<=", ["get", "rank"], 50]]
```

or simply raise `minzoom`.

**Hide a layer without deleting it.** Set `"minzoom": 25`, or add
`"layout": { "visibility": "none", … }`. Deleting the entry from
`extra-poi-layers.json` is the clean way.

**Show something only at low zoom.** Add `"maxzoom": 6` (exclusive) — e.g. a
country-label layer that must disappear once you zoom in.

**Add a new POI type.** Copy an entry in `extra-poi-layers.json`, change its
`id`, `filter` (the `class` value), labels and colors. Named + unnamed
variants need two entries with complementary `["has", "name"]` /
`["!", ["has", "name"]]` filters to avoid double labels. `paintDark` is
optional: it is merged into `paint` for Dark Matter and removed elsewhere.

**Force a label to always draw, even on collision.** Add
`"text-allow-overlap": true` to the layer's `layout` (advanced: clutters
dense areas).

**Customize a remote style (Bright, Basic, OSM Liberty).** Vendor it first:
download its JSON into `react-app/public/styles/`, point its entry in
`src/mapStyle.ts` at `/styles/<id>.json`, then edit the layers directly — or
extend the loop in `scripts/add-liberty-poi.sh` so it is regenerated like the
others.

## Workflow after any edit

```sh
cd react-app
scripts/add-liberty-poi.sh     # regenerate public/styles/*.json
npm run build                  # production build
```

- With the dev server (`npm run dev`), `public/` is served directly: after
  regenerating, just reload the page — no build needed.
- The script reuses already-downloaded upstream files in its workdir
  (default `/tmp/pheme-poi-styles`, override with a first argument), so it
  works offline once cached.
- After reloading, check the browser console: layers referencing missing
  fonts, sprites or source-layers log errors there.
- Data limits: a layer can only show what the tiles contain. Tile data
  updates weekly upstream and flows in automatically (subject to the CDN's
  7-day browser cache); regenerating styles is only needed when the *rules*
  change, not the data.

## Related knobs (not "when")

- Label colors and dark-mode variants: `paint` / `paintDark` in
  `extra-poi-layers.json`.
- Default style per theme: `AUTO_LIGHT` / `AUTO_DARK` in
  `react-app/src/mapStyle.ts`.
- Review pins, popups, the position dot and the accuracy halo are **DOM /
  runtime overlays**, not style layers — see `react-app/src/components/MapView.tsx`.
