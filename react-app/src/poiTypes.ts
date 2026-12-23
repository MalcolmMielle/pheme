/**
 * POI type catalog + the user's visible subset (which place types are
 * drawn on the map). The catalog (GET /api/poi-types) is the single source
 * of truth shared with the backend's reviewable filter — see
 * app/places/poi_types.py and docs/poi-types.md.
 *
 * Logged-in users: the subset is stored on their account (PUT
 * /api/me/poi-types) and follows them across devices. Anonymous users:
 * localStorage, per device.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import { fetchPoiTypes, updateMyPoiTypes } from "./api";
import type { Me, PoiType } from "./types";

const STORAGE_KEY = "pheme-poi-types";
/** Debounce for account saves — toggling several boxes quickly shouldn't
 *  spam the API. */
const SAVE_DEBOUNCE_MS = 400;

/** The POI type catalog, or null while loading (or if the fetch failed). */
export function usePoiTypesCatalog(): PoiType[] | null {
  const [catalog, setCatalog] = useState<PoiType[] | null>(null);
  useEffect(() => {
    let cancelled = false;
    fetchPoiTypes()
      .then((types) => {
        if (!cancelled) setCatalog(types);
      })
      .catch(() => {
        // Offline or server error — the map keeps its unfiltered style;
        // a remount retries (fetchPoiTypes clears its cache on failure).
      });
    return () => {
      cancelled = true;
    };
  }, []);
  return catalog;
}

export interface VisiblePoiTypes {
  /** Enabled catalog ids, or null while loading. */
  enabled: Set<string> | null;
  toggle: (id: string) => void;
  showAll: () => void;
  hideAll: () => void;
}

/** The user's visible POI type subset (see module docstring). */
export function useVisiblePoiTypes(
  me: Me | null,
  catalog: PoiType[] | null,
): VisiblePoiTypes {
  const [enabled, setEnabled] = useState<Set<string> | null>(null);
  const saveTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  // (Re)initialize when the account or the catalog arrives. A stored
  // subset may reference ids the catalog no longer has — drop those.
  useEffect(() => {
    if (!catalog) return;
    const all = new Set(catalog.map((t) => t.id));
    if (me) {
      setEnabled(
        me.poi_types === null
          ? all
          : new Set(me.poi_types.filter((id) => all.has(id))),
      );
      return;
    }
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const parsed: unknown = raw ? JSON.parse(raw) : null;
      setEnabled(
        Array.isArray(parsed)
          ? new Set(parsed.filter((id): id is string => typeof id === "string" && all.has(id)))
          : all,
      );
    } catch {
      setEnabled(all);
    }
  }, [me, catalog]);

  // Flush a pending debounced save on unmount.
  useEffect(
    () => () => {
      if (saveTimer.current) clearTimeout(saveTimer.current);
    },
    [],
  );

  /** Apply a new subset: update state, then persist (account or local). */
  const apply = useCallback(
    (next: Set<string>) => {
      setEnabled(next);
      const allIds = catalog?.map((t) => t.id) ?? [];
      // "Everything enabled" is stored as null/removed — the server default.
      const stored = next.size === allIds.length ? null : [...next];
      if (me) {
        if (saveTimer.current) clearTimeout(saveTimer.current);
        saveTimer.current = setTimeout(() => {
          updateMyPoiTypes(stored).catch(() => {
            // Save failed (offline, session expired) — the in-memory
            // subset still applies for this session.
          });
        }, SAVE_DEBOUNCE_MS);
      } else {
        try {
          if (stored === null) localStorage.removeItem(STORAGE_KEY);
          else localStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
        } catch {
          // Storage unavailable (private mode) — session-only subset.
        }
      }
    },
    [me, catalog],
  );

  const toggle = useCallback(
    (id: string) => {
      if (!enabled) return;
      const next = new Set(enabled);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      apply(next);
    },
    [enabled, apply],
  );

  const showAll = useCallback(() => {
    if (catalog) apply(new Set(catalog.map((t) => t.id)));
  }, [catalog, apply]);

  const hideAll = useCallback(() => {
    apply(new Set());
  }, [apply]);

  return { enabled, toggle, showAll, hideAll };
}
