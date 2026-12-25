/**
 * Build the map style with the POI type filter pre-composed into the
 * `poi` layers' filters — BEFORE MapLibre loads the style.
 *
 * Why not `map.setFilter()` at runtime: runtime filter changes re-parse
 * tiles, and until the missing `pedestrian_polygon` pattern image was
 * supplied (see missingStyleImages.ts) each re-parse reshuffled the stale
 * pattern uniforms of the broken `road_area_pattern` layer — the
 * tiled-POI-icon grid bug. Composing the filters into the style JSON up
 * front keeps tile re-parses rare; subset changes rebuild the style object
 * (MapLibre preserves the camera, tiles come from cache).
 */

import type { FilterSpecification, StyleSpecification } from "maplibre-gl";

import { fetchStyleJson } from "./mapStyle";
import { composePoiFilter } from "./poiFilter";
import type { PoiTypeMatch } from "./types";

export async function buildPoiFilteredStyle(
  styleUrl: string,
  matches: PoiTypeMatch[] | null,
): Promise<string | StyleSpecification> {
  // Catalog not loaded yet (or failed) — render the raw style unfiltered
  // rather than blocking the map.
  if (matches === null) return styleUrl;
  const raw = await fetchStyleJson(styleUrl);
  // Deep clone — the cached raw style must stay pristine.
  const style = JSON.parse(JSON.stringify(raw)) as StyleSpecification;
  for (const layer of style.layers) {
    const l = layer as { "source-layer"?: string; filter?: unknown };
    if (l["source-layer"] !== "poi") continue;
    l.filter = composePoiFilter(l.filter, matches) as FilterSpecification;
  }
  return style;
}
