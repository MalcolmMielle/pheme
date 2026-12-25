import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addProtocol,
  setWorkerUrl,
  type GeoJSONSource,
  type StyleSpecification,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { Protocol } from "pmtiles";
import Map, {
  Marker,
  NavigationControl,
  Popup,
  type MapRef,
} from "react-map-gl/maplibre";
import type { Feature, Polygon } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";

import { formatRating, ratingColor } from "../api";
import { registerMissingStyleImageResolver } from "../missingStyleImages";
import { useMapStyleUrl } from "../mapStyle";
import { buildPoiFilteredStyle } from "../poiStyle";
import { usePoiTypesCatalog, useVisiblePoiTypes } from "../poiTypes";
import { groupReviewsByPlace, placeKey, type ReviewPlace } from "../places";
import MapStylePicker from "./MapStylePicker";
import PoiTypePicker from "./PoiTypePicker";
import Stars from "./Stars";
import type {
  Draft,
  FocusTarget,
  MapBounds,
  Me,
  PlaceSelection,
  PoiTypeMatch,
  Review,
  SearchMarker,
} from "../types";

// Bundle the WebGL worker locally (Vite) instead of MapLibre's default
// runtime URL — no third-party CDN request, no version mismatch.
setWorkerUrl(workerUrl);

// The Tuiles en Liberté styles source their vector tiles from a single
// planet.pmtiles file via HTTP range requests (pmtiles:// source URLs).
const pmtilesProtocol = new Protocol();
addProtocol("pmtiles", pmtilesProtocol.tile);

/** Default view: all of France, until the device or network resolves a position. */
const DEFAULT_CENTER = { lat: 46.603354, lng: 1.888334 };
const DEFAULT_ZOOM = 6;
/** Zoom used once the user's position has been detected. */
const LOCATED_ZOOM = 13;
/** Give up on device / network geolocation after this long. */
const LOCATE_TIMEOUT_MS = 8000;
/** Only re-focus the map if the target is further away than this (degrees). */
const FOCUS_EPSILON = 0.001;
/** Always zoom in to at least this level when focusing a target. */
const FOCUS_MIN_ZOOM = 14;

/** The user's own position, once detected — displayed as a blue dot. */
interface UserPosition {
  lat: number;
  lng: number;
  /** GPS accuracy in meters; absent for a network (IP) position. */
  accuracy?: number;
}

/**
 * Resolve the user position: prefer the device location (GPS / Wi-Fi, tens
 * of meters), and only fall back to the network (IP geolocation — city-level
 * at best) when the device unavailable, denied, or timed out. Returns null
 * when both fail.
 */
async function detectStartPosition(): Promise<UserPosition | null> {
  const gps = await new Promise<UserPosition | null>((resolve) => {
    if (!("geolocation" in navigator)) {
      // Typically a non-secure context (plain HTTP, not localhost) — browsers
      // only expose the Geolocation API over HTTPS/localhost.
      console.warn(
        "Geolocation API unavailable (insecure context?); falling back to IP geolocation.",
      );
      resolve(null);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) =>
        resolve({
          lat: pos.coords.latitude,
          lng: pos.coords.longitude,
          accuracy: pos.coords.accuracy,
        }),
      (err) => {
        // 1 = permission denied (blocked for this site), 2 = position
        // unavailable, 3 = timeout.
        console.warn(
          `Device geolocation failed (code ${err.code}: ${err.message}); falling back to IP geolocation.`,
        );
        resolve(null);
      },
      { timeout: LOCATE_TIMEOUT_MS, maximumAge: 10 * 60 * 1000 },
    );
  });
  if (gps) return gps;
  return new Promise<UserPosition | null>((resolve) => {
    // AbortSignal.timeout would do, but keep the manual controller so the
    // request is actually cancelled, not just ignored.
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), LOCATE_TIMEOUT_MS);
    fetch("https://ipapi.co/json/", { signal: controller.signal })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        const lat = Number(data?.latitude);
        const lng = Number(data?.longitude);
        resolve(
          Number.isFinite(lat) && Number.isFinite(lng) ? { lat, lng } : null,
        );
      })
      .catch(() => resolve(null))
      .finally(() => clearTimeout(timer));
  });
}

/**
 * Crosshair button that re-detects and centers on the user's position.
 * Rendered as a sibling overlay of the map canvas (not inside it), so its
 * clicks never reach the map — no propagation guard needed.
 */
function LocateButton({
  locating,
  onClick,
}: {
  locating: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      className={locating ? "locate-btn locating" : "locate-btn"}
      title="Center on my position"
      aria-label="Center on my position"
      onClick={onClick}
    >
      <svg
        viewBox="0 0 24 24"
        width="18"
        height="18"
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        aria-hidden="true"
      >
        <circle cx="12" cy="12" r="6.5" />
        <circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none" />
        <path d="M12 1.5v4M12 18.5v4M1.5 12h4M18.5 12h4" />
      </svg>
    </button>
  );
}

/**
 * Teardrop pin colored by (possibly fractional) average rating — the color
 * comes from the nearest whole star, the label shows the average. The
 * `marker-pin` div carries the pop-in animation; the MapLibre marker owns
 * positioning.
 */
function PlacePin({ avgRating }: { avgRating: number | null }) {
  // Unrated place (only federated posts without a rating): neutral pin, no label.
  const label = avgRating == null ? "" : formatRating(avgRating);
  const color = avgRating == null ? "#5b5bd6" : ratingColor(avgRating);
  return (
    <div
      className="marker-pin"
      style={{
        width: 32,
        height: 32,
        borderRadius: "50% 50% 50% 0",
        background: color,
        color: "white",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        fontWeight: 700,
        fontSize: 13,
        boxShadow: "0 2px 6px rgba(0,0,0,.3)",
        transform: "rotate(-45deg)",
        border: "2px solid white",
      }}
    >
      <span style={{ transform: "rotate(45deg)" }}>{label}</span>
    </div>
  );
}

/**
 * One marker per place, colored by the average rating of all its reviews.
 * Clicking the marker toggles its popup and opens the place panel (left
 * sidebar). Popup content stays React JSX — place names come from
 * federated (untrusted) content and must stay escaped.
 */
function PlaceMarker({
  place,
  userId,
  formOpen,
  onSelectPlace,
  onRatePlace,
}: {
  place: ReviewPlace;
  /** Logged-in user's actor id, or null when logged out (popup edit button). */
  userId: number | null;
  /** True while the review form is open — hide the popup's rate button. */
  formOpen: boolean;
  onSelectPlace: (place: PlaceSelection) => void;
  onRatePlace: (place: PlaceSelection, existingReview?: Review) => void;
}) {
  const [popupOpen, setPopupOpen] = useState(false);
  /** The logged-in user's own review at this place, if they have one. */
  const myReview = userId
    ? place.reviews.find((r) => r.actor_id === userId)
    : undefined;
  return (
    <>
      <Marker
        longitude={place.lng}
        latitude={place.lat}
        anchor="bottom"
        className="custom-marker"
        onClick={() => {
          setPopupOpen((open) => !open);
          // Pass a review's coordinates (same place bucket as the group) so
          // the place panel finds this place's reviews and no extra marker
          // is drawn.
          onSelectPlace({
            lat: place.reviews[0].latitude,
            lng: place.reviews[0].longitude,
            name: place.name,
            address: place.address,
          });
        }}
      >
        <PlacePin avgRating={place.avgRating} />
      </Marker>
      {popupOpen && (
        <Popup
          longitude={place.lng}
          latitude={place.lat}
          anchor="bottom"
          offset={32}
          maxWidth="300px"
          focusAfterOpen={false}
          onClose={() => setPopupOpen(false)}
        >
          <strong>{place.name || "Unnamed place"}</strong>
          <br />
          {place.avgRating != null && (
            <>
              <Stars value={place.avgRating} size={13} />{" "}
              <small>
                {formatRating(place.avgRating)} avg · {place.reviews.length}{" "}
                review{place.reviews.length !== 1 ? "s" : ""}
              </small>
            </>
          )}
          {place.avgRating == null && (
            <small>
              {place.reviews.length} review{place.reviews.length !== 1 ? "s" : ""}
            </small>
          )}
          {!formOpen && (
            <button
              type="button"
              className="popup-rate-btn"
              onClick={() =>
                onRatePlace(
                  {
                    lat: place.lat,
                    lng: place.lng,
                    name: place.name,
                    address: place.address,
                  },
                  myReview,
                )
              }
            >
              {myReview ? "✎ Edit your review" : "＋ Add your review"}
            </button>
          )}
        </Popup>
      )}
    </>
  );
}

/** A place picked in the global map search — default pin with an open popup. */
function SearchMarkerView({ marker }: { marker: SearchMarker }) {
  const [popupOpen, setPopupOpen] = useState(true);
  return (
    <>
      <Marker
        longitude={marker.lng}
        latitude={marker.lat}
        anchor="bottom"
        onClick={() => setPopupOpen(true)}
      />
      {popupOpen && (
        <Popup
          longitude={marker.lng}
          latitude={marker.lat}
          anchor="bottom"
          offset={40}
          maxWidth="300px"
          focusAfterOpen={false}
          onClose={() => setPopupOpen(false)}
        >
          <strong>{marker.name}</strong>
          <br />
          {marker.address}
        </Popup>
      )}
    </>
  );
}

/**
 * GeoJSON polygon approximating a circle of `radiusM` meters around a point
 * (haversine destination formula) — the GPS accuracy halo, drawn on the
 * canvas under the DOM markers and correct at every zoom level.
 */
function accuracyPolygon(
  lat: number,
  lng: number,
  radiusM: number,
): Feature<Polygon> {
  const ring: [number, number][] = [];
  const segments = 64;
  const angular = radiusM / 6371000;
  const lat1 = (lat * Math.PI) / 180;
  const lng1 = (lng * Math.PI) / 180;
  for (let i = 0; i <= segments; i++) {
    const bearing = ((i * 360) / segments) * (Math.PI / 180);
    const lat2 = Math.asin(
      Math.sin(lat1) * Math.cos(angular) +
        Math.cos(lat1) * Math.sin(angular) * Math.cos(bearing),
    );
    const lng2 =
      lng1 +
      Math.atan2(
        Math.sin(bearing) * Math.sin(angular) * Math.cos(lat1),
        Math.cos(angular) - Math.sin(lat1) * Math.sin(lat2),
      );
    ring.push([(lng2 * 180) / Math.PI, (lat2 * 180) / Math.PI]);
  }
  return {
    type: "Feature",
    properties: {},
    geometry: { type: "Polygon", coordinates: [ring] },
  };
}

const HALO_SOURCE = "user-accuracy";
const HALO_FILL_LAYER = "user-accuracy-fill";
const HALO_LINE_LAYER = "user-accuracy-line";

interface MapViewProps {
  reviews: Review[];
  draft: Draft | null;
  searchMarker: SearchMarker | null;
  /** The logged-in user, or null when logged out (popup edit button +
   *  account-synced POI type subset). */
  me: Me | null;
  formOpen: boolean;
  focus: FocusTarget | null;
  onBoundsChange: (bounds: MapBounds) => void;
  onMapClick: (lat: number, lng: number) => void;
  onMapSelect: (lat: number, lng: number) => void;
  onDraftMove: (lat: number, lng: number) => void;
  onSelectPlace: (place: PlaceSelection) => void;
  onRatePlace: (place: PlaceSelection, existingReview?: Review) => void;
}

/**
 * The MapLibre map: Tuiles en Liberté vector basemap (chosen with the style
 * picker — "auto" follows the app theme), one avg-colored marker per place,
 * placement marker.
 */
export default function MapView({
  reviews,
  draft,
  searchMarker,
  me,
  formOpen,
  focus,
  onBoundsChange,
  onMapClick,
  onMapSelect,
  onDraftMove,
  onSelectPlace,
  onRatePlace,
}: MapViewProps) {
  const mapStyle = useMapStyleUrl();
  const mapRef = useRef<MapRef | null>(null);
  // Callback ref (not a plain ref object) so the missing-style-image
  // resolver is registered the moment the map instance exists — before the
  // first tiles are parsed (see missingStyleImages.ts). Stable identity so
  // React does not detach/reattach it on every render.
  const setMapRef = useCallback((instance: MapRef | null) => {
    mapRef.current = instance;
    const map = instance?.getMap();
    if (map) registerMissingStyleImageResolver(map);
  }, []);
  const [loaded, setLoaded] = useState(false);
  /** Logged-in user's actor id, or null when logged out (popup edit button). */
  const userId = me?.id ?? null;

  // One marker per place, colored by the place's average rating.
  const places = useMemo(() => groupReviewsByPlace(reviews), [reviews]);

  // The user's own position, drawn as a blue dot once detected.
  const [userPosition, setUserPosition] = useState<UserPosition | null>(null);
  // Re-run detection when the locate button is pressed; `locating` spins it.
  const [locateTrigger, setLocateTrigger] = useState(0);
  const [locating, setLocating] = useState(false);

  // Keep the latest callbacks in a ref so the stable map handlers never go stale.
  const latest = useRef({ formOpen, onBoundsChange, onMapClick, onMapSelect });
  useEffect(() => {
    latest.current = { formOpen, onBoundsChange, onMapClick, onMapSelect };
  });

  /** Report the visible bounds (initial load + every completed camera move). */
  const reportBounds = () => {
    const map = mapRef.current?.getMap();
    if (map) latest.current.onBoundsChange(map.getBounds());
  };

  // Focus a point (review selected / place picked), padding so the point
  // lands in the visible area even with the sidebar / a panel open.
  useEffect(() => {
    if (!loaded || !focus) return;
    const map = mapRef.current?.getMap();
    if (!map) return;
    const center = map.getCenter();
    const dist =
      Math.abs(center.lat - focus.lat) + Math.abs(center.lng - focus.lng);
    // Only move the map if we're not already looking at this spot.
    if (dist > FOCUS_EPSILON || map.getZoom() < FOCUS_MIN_ZOOM) {
      map.easeTo({
        center: [focus.lng, focus.lat],
        zoom: focus.zoom,
        duration: 300,
        padding: {
          top: focus.padTop,
          bottom: focus.padBottom,
          left: focus.padLeft,
          right: focus.padRight,
        },
      });
    }
  }, [focus, loaded]);

  // Detect the user's position (device preferred, network fallback) and pan
  // there as soon as it is known — except on the initial automatic detection,
  // which leaves the map alone if the user already moved it. Bumping
  // `locateTrigger` re-runs the detection (the locate button).
  useEffect(() => {
    if (!loaded) return;
    let cancelled = false;
    const auto = locateTrigger === 0;
    detectStartPosition().then((pos) => {
      if (cancelled) return;
      if (pos) setUserPosition(pos);
      setLocating(false);
      if (!pos) return;
      const map = mapRef.current?.getMap();
      if (!map) return;
      if (auto) {
        // Skip if the user already moved (or focused) the map meanwhile.
        const center = map.getCenter();
        const stillDefault =
          Math.abs(center.lat - DEFAULT_CENTER.lat) < FOCUS_EPSILON &&
          Math.abs(center.lng - DEFAULT_CENTER.lng) < FOCUS_EPSILON;
        if (!stillDefault) return;
      }
      map.easeTo({
        center: [pos.lng, pos.lat],
        zoom: LOCATED_ZOOM,
        duration: 500,
      });
    });
    return () => {
      cancelled = true;
    };
  }, [loaded, locateTrigger]);

  // GPS accuracy halo: a GeoJSON circle on the canvas (the dot itself is a
  // DOM marker below). Style switches (theme toggle) wipe sources and
  // layers, so re-add on every style.load.
  useEffect(() => {
    if (!loaded) return;
    const map = mapRef.current?.getMap();
    if (!map) return;
    const update = () => {
      if (!map.isStyleLoaded()) return;
      const source = map.getSource(HALO_SOURCE) as GeoJSONSource | undefined;
      if (!userPosition || userPosition.accuracy == null) {
        if (source) {
          if (map.getLayer(HALO_FILL_LAYER)) map.removeLayer(HALO_FILL_LAYER);
          if (map.getLayer(HALO_LINE_LAYER)) map.removeLayer(HALO_LINE_LAYER);
          map.removeSource(HALO_SOURCE);
        }
        return;
      }
      const data = accuracyPolygon(
        userPosition.lat,
        userPosition.lng,
        userPosition.accuracy,
      );
      if (source) {
        source.setData(data);
        return;
      }
      map.addSource(HALO_SOURCE, { type: "geojson", data });
      map.addLayer({
        id: HALO_FILL_LAYER,
        type: "fill",
        source: HALO_SOURCE,
        paint: { "fill-color": "#4285f4", "fill-opacity": 0.1 },
      });
      map.addLayer({
        id: HALO_LINE_LAYER,
        type: "line",
        source: HALO_SOURCE,
        paint: { "line-color": "#4285f4", "line-width": 1, "line-opacity": 0.3 },
      });
    };
    update();
    map.on("style.load", update);
    return () => {
      map.off("style.load", update);
    };
  }, [loaded, userPosition, mapStyle]);

  // ── POI type filtering ──────────────────────────────────────────────
  // The catalog (the single source of truth, shared with the backend's
  // reviewable filter) plus the user's visible subset decide which poi
  // source-layer features are drawn. Non-catalog POIs are hidden too, so
  // what is shown is exactly what can be clicked and reviewed.
  const catalog = usePoiTypesCatalog();
  const { enabled, toggle, showAll, hideAll } = useVisiblePoiTypes(me, catalog);
  const poiMatches = useMemo<PoiTypeMatch[] | null>(() => {
    if (!catalog || enabled === null) return null; // not ready — no filtering
    return catalog.filter((t) => enabled.has(t.id)).flatMap((t) => t.match);
  }, [catalog, enabled]);

  // The filter is pre-composed into the style object BEFORE MapLibre loads
  // it (see poiStyle.ts) instead of setFilter at runtime — runtime filter
  // changes re-parse tiles, and until the missing pedestrian_polygon
  // pattern image was supplied (see missingStyleImages.ts) every re-parse
  // reshuffled the stale-uniform garbage of the broken road_area_pattern
  // layer (the tiled-POI-icon grid bug). Subset changes rebuild the style
  // — camera preserved, tiles from cache — debounced so toggle bursts
  // don't thrash.
  const [filteredStyle, setFilteredStyle] = useState<string | StyleSpecification>(mapStyle);
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      buildPoiFilteredStyle(mapStyle, poiMatches)
        .then((style) => {
          if (!cancelled) setFilteredStyle(style);
        })
        .catch(() => {
          // Style fetch/parse failed (offline, or the server answered
          // with HTML instead of the style JSON). Keep the current
          // style — retrying the same URL would fail identically and
          // leave the map without a style. Failures are evicted from
          // the cache, so the next subset/style change retries.
        });
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [mapStyle, poiMatches]);

  // The selected place's own marker is enough when it coincides with a
  // reviewed place — don't draw a second marker on top.
  const showSearchMarker =
    searchMarker != null &&
    !places.some(
      (p) =>
        p.key === placeKey(searchMarker.lat, searchMarker.lng, searchMarker.name),
    );

  // Memoized so the draggable marker isn't snapped back mid-drag.
  const draftPos = useMemo<{ lat: number; lng: number } | null>(
    () =>
      draft?.lat != null && draft?.lng != null
        ? { lat: draft.lat, lng: draft.lng }
        : null,
    [draft?.lat, draft?.lng],
  );

  return (
    <div className="map">
      <Map
        ref={setMapRef}
        initialViewState={{
          longitude: DEFAULT_CENTER.lng,
          latitude: DEFAULT_CENTER.lat,
          zoom: DEFAULT_ZOOM,
        }}
        mapStyle={filteredStyle}
        // Full style reload on every switch (picker / theme toggle): diffed
        // setStyle transitions rendered these pmtiles-backed styles
        // incompletely. A full reload is reliable and preserves the camera.
        styleDiffing={false}
        maxZoom={19}
        style={{ width: "100%", height: "100%" }}
        attributionControl={{
          // Style credits are static: the picker can select any style, and
          // attribution control options only apply at map construction.
          customAttribution:
            '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · <a href="https://tuiles.enliberte.fr/">Tuiles en Liberté</a> · Styles: CARTO · MapTiler · OpenMapTiles · OSM Liberty',
        }}
        onLoad={() => {
          setLoaded(true);
          reportBounds();
        }}
        onMoveEnd={reportBounds}
        onClick={(e) => {
          // Marker clicks DO reach this handler: MapLibre appends marker
          // elements to the canvas container, which is where it listens for
          // map clicks, and nothing stops propagation. The marker's own
          // onClick fires first (the bubble phase reaches the marker element
          // before the canvas container) and owns the selection — ignore
          // marker-originated clicks here so this handler cannot override
          // them. Popup and control clicks live outside the canvas container
          // and never reach this handler.
          const target = e.originalEvent.target;
          if (target instanceof Element && target.closest(".maplibregl-marker")) return;
          const { formOpen, onMapClick, onMapSelect } = latest.current;
          if (formOpen) onMapClick(e.lngLat.lat, e.lngLat.lng);
          else onMapSelect(e.lngLat.lat, e.lngLat.lng);
        }}
      >
        <NavigationControl position="top-left" showCompass={false} />

        {places.map((p) => (
          <PlaceMarker
            key={p.key}
            place={p}
            userId={userId}
            formOpen={formOpen}
            onSelectPlace={onSelectPlace}
            onRatePlace={onRatePlace}
          />
        ))}

        {/* Placement pin only for a free draft — a place-bound draft is
            locked and already marked by the place / search marker. Default
            MapLibre pin, visually distinct from the place teardrops. */}
        {draftPos && !draft?.locked && (
          <Marker
            longitude={draftPos.lng}
            latitude={draftPos.lat}
            anchor="bottom"
            draggable
            onDragEnd={(e) => onDraftMove(e.lngLat.lat, e.lngLat.lng)}
          />
        )}

        {showSearchMarker && searchMarker && (
          <SearchMarkerView
            key={`${searchMarker.lat},${searchMarker.lng}`}
            marker={searchMarker}
          />
        )}

        {/* The user's own position: blue dot; pointer-events none so clicks
            fall through to the map. The accuracy halo is on the canvas. */}
        {userPosition && (
          <Marker
            longitude={userPosition.lng}
            latitude={userPosition.lat}
            anchor="center"
            style={{ pointerEvents: "none" }}
          >
            <div className="user-dot" />
          </Marker>
        )}
      </Map>

      <LocateButton
        locating={locating}
        onClick={() => {
          setLocating(true);
          setLocateTrigger((n) => n + 1);
        }}
      />
      <MapStylePicker />
      {poiMatches !== null && catalog && enabled && (
        <PoiTypePicker
          catalog={catalog}
          enabled={enabled}
          synced={me !== null}
          onToggle={toggle}
          onShowAll={showAll}
          onHideAll={hideAll}
        />
      )}
    </div>
  );
}
