/**
 * Basemap style choice — independent of the UI theme. The default "auto"
 * follows the theme (OSM Liberty / Dark Matter); an explicit pick is persisted
 * (localStorage) and wins. Styles are served by Tuiles en Liberté (free, no
 * key, weekly OSM updates). Styles that ship without POI layers are vendored
 * in public/styles/ with OSM Liberty's POI layers injected (see MAP_STYLES
 * and scripts/add-liberty-poi.sh); the rest are referenced remotely (upstream
 * URLs stable but unversioned).
 */

import { useSyncExternalStore } from "react";
import type { StyleSpecification } from "maplibre-gl";

import { useTheme } from "./theme";

export interface MapStyleOption {
  id: string;
  label: string;
  url: string;
}

const STYLE_BASE = "https://tuiles.enliberte.fr/styles";

/**
 * All basemap styles offered by Tuiles en Liberté (each upstream URL verified).
 * The "+ POI" styles are vendored in public/styles/: upstream style JSON with
 * OSM Liberty's four POI layers plus the amenity layers from
 * scripts/extra-poi-layers.json appended (text labels only, icon-* properties
 * stripped since each style keeps its own sprite; Dark Matter gets light text
 * and a dark halo). Regenerate with scripts/add-liberty-poi.sh.
 */
export const MAP_STYLES: MapStyleOption[] = [
  { id: "bright", label: "Bright", url: `${STYLE_BASE}/bright.json` },
  { id: "basic", label: "Basic", url: `${STYLE_BASE}/basic.json` },
  { id: "positron", label: "Positron + POI", url: "/styles/positron.json" },
  { id: "liberty", label: "OSM Liberty", url: `${STYLE_BASE}/liberty.json` },
  { id: "fiord-color", label: "Fiord Color + POI", url: "/styles/fiord-color.json" },
  { id: "toner", label: "Toner + POI", url: "/styles/toner.json" },
  { id: "dark-matter", label: "Dark Matter + POI", url: "/styles/dark-matter.json" },
  { id: "maptiler-3d", label: "MapTiler 3D + POI", url: "/styles/maptiler-3d.json" },
];

/** Style ids used when "auto" follows the UI theme. Liberty has the densest
 *  POI and label layers of the available styles, so it is the light default. */
const AUTO_LIGHT = "liberty";
const AUTO_DARK = "dark-matter";

const STORAGE_KEY = "pheme-map-style";
const listeners = new Set<() => void>();

/** Session override — set on every explicit pick so the choice applies even
 *  when localStorage is unavailable (private mode). undefined = none. */
let sessionId: string | null | undefined;

/** The persisted explicit pick, or null for "auto" (also when the stored id
 *  no longer matches a known style). */
function storedId(): string | null {
  if (sessionId !== undefined) return sessionId;
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return v && MAP_STYLES.some((s) => s.id === v) ? v : null;
  } catch {
    return null;
  }
}

/** Persist an explicit choice; null restores "auto" (follow the theme). */
export function setMapStyle(id: string | null): void {
  sessionId = id;
  try {
    if (id === null) localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // Storage unavailable (private mode) — the session override still applies.
  }
  for (const listener of listeners) listener();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** The selected style id, or "auto" when following the UI theme. */
export function useMapStyleId(): string {
  return useSyncExternalStore(subscribe, () => storedId() ?? "auto", () => "auto");
}

/** The basemap style URL to render: the explicit pick, else theme-following. */
export function useMapStyleUrl(): string {
  const id = useMapStyleId();
  const theme = useTheme();
  const resolved = id === "auto" ? (theme === "dark" ? AUTO_DARK : AUTO_LIGHT) : id;
  return MAP_STYLES.find((s) => s.id === resolved)?.url ?? MAP_STYLES[0].url;
}

/** Style JSONs fetched for pre-composing POI filters (see poiStyle.ts) —
 *  cached per URL; failures are evicted so the next call retries. */
const styleJsonCache = new Map<string, Promise<StyleSpecification>>();

export function fetchStyleJson(url: string): Promise<StyleSpecification> {
  const cached = styleJsonCache.get(url);
  if (cached) return cached;
  const p = fetch(url)
    .then((resp) => {
      if (!resp.ok) throw new Error(`GET ${url} failed: ${resp.status}`);
      return resp.json() as Promise<StyleSpecification>;
    })
    .catch((err) => {
      styleJsonCache.delete(url);
      throw err;
    });
  styleJsonCache.set(url, p);
  return p;
}
