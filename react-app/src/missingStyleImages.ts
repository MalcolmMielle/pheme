/**
 * Supply style images that a basemap style references but its sprite does
 * not contain — currently `pedestrian_polygon`, the fill pattern of the
 * `road_area_pattern` layer in the Tuiles en Liberté "OSM Liberty" style
 * (pedestrian / platform / bridge polygons of the `transportation`
 * source-layer). The upstream sprite (tuiles.enliberte.fr/sprites/liberty)
 * dropped the image while the style still references it.
 *
 * Why this matters beyond a missing texture: when a fill-pattern image is
 * absent, MapLibre's `updatePatternPositionsInProgram` returns without
 * setting the pattern uniforms, and the fill-pattern program draws with
 * whatever uniforms a previous draw left behind — applied to the current
 * tile's sprite atlas. The polygons then get tiled with whatever icon
 * happens to sit at those atlas pixels, which changes with the visible POI
 * subset (the per-tile atlas packs the icons of the features that pass the
 * POI filter). Supplying the image through the missing-image resolver (the
 * mechanism MapLibre's own warning recommends) lets the layer render its
 * intended pattern instead; the resolver is awaited before the tile atlas
 * is packed, so the image is included from the first parse.
 *
 * The artwork is cropped from the original OSM Liberty sprite
 * (maputnik/osm-liberty, design licensed CC-BY 3.0 — OSM Liberty is credited
 * in the map attribution). Registration persists across setStyle (the Style
 * constructor re-reads it from the map), so it is done once per map.
 */

import type { Map as MapLibreMap } from "maplibre-gl";

const PATTERN_ID = "pedestrian_polygon";

/** Fetched artwork, cached per pixel ratio — shared by concurrent requests. */
const artworkCache = new Map<number, Promise<ImageBitmap>>();

function loadArtwork(pixelRatio: number): Promise<ImageBitmap> {
  let p = artworkCache.get(pixelRatio);
  if (!p) {
    const url = `/sprites/${PATTERN_ID}${pixelRatio > 1 ? "@2x" : ""}.png`;
    p = fetch(url).then((resp) => {
      if (!resp.ok) throw new Error(`GET ${url} failed: ${resp.status}`);
      return resp.blob();
    }).then((blob) => createImageBitmap(blob));
    artworkCache.set(pixelRatio, p);
    // A failed fetch must not poison the cache — the next miss retries.
    p.catch(() => artworkCache.delete(pixelRatio));
  }
  return p;
}

export function registerMissingStyleImageResolver(map: MapLibreMap): void {
  map.setMissingStyleImageResolver(async (id) => {
    if (id !== PATTERN_ID || map.hasImage(id)) return;
    // Mirror MapLibre's sprite choice (@2x when pixelRatio > 1; the app
    // never overrides the map pixelRatio, so it is devicePixelRatio).
    const pixelRatio = window.devicePixelRatio > 1 ? 2 : 1;
    try {
      const bitmap = await loadArtwork(pixelRatio);
      // check-then-add is atomic between microtasks: concurrent resolvers
      // awaiting the same artwork see the image added by the first one.
      if (!map.hasImage(id)) map.addImage(id, bitmap, { pixelRatio });
    } catch {
      // Asset unavailable (offline) — leave the image unresolved; MapLibre
      // logs its usual warning.
    }
  });
}
