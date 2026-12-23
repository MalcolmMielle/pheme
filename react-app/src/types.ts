/** Shared TypeScript types for the Pheme SPA. */

/** Review list scope: everything, own + followed actors, or local server only. */
export type ReviewScope = "all" | "following" | "local";

/** One attachment of a federated post (e.g. a Pixelfed photo). */
export interface ReviewAttachment {
  type?: string;
  mediaType?: string;
  url: string;
  name?: string;
}

/** A review as returned by `GET /api/reviews`. */
export interface Review {
  id: number;
  actor_id: number;
  ap_id: string;
  content: string;
  rating: number;
  /** False for federated posts that carried no rating (e.g. Pixelfed photos) —
   *  `rating` is then only a placeholder; don't render stars. */
  has_rating: boolean;
  /** Attached media (images, …) of a federated post; empty for local reviews. */
  attachments: ReviewAttachment[];
  latitude: number;
  longitude: number;
  place_name: string;
  place_address: string;
  created_at: string;
  username: string;
  display_name: string;
  actor_uri: string;
}

/** The logged-in user, from `GET /api/me`. */
export interface Me {
  id: number;
  username: string;
  display_name: string;
  /** True for admin accounts — the SPA shows the admin panel to them. */
  is_admin: boolean;
  /** This server's actor URI for the user, e.g. "http://localhost:8000/actor/alice". */
  actor_uri: string;
  /** The user's visible POI type subset (catalog ids), or null when they
   *  never chose one — all types visible. Saved via PUT /api/me/poi-types. */
  poi_types: string[] | null;
}

/** One tile match of a POI type — the OpenMapTiles `poi` source-layer
 *  `class`, optionally narrowed by `subclass` (the specific OSM value when
 *  the class is a broad group like "shop" or "lodging"). */
export interface PoiTypeMatch {
  class: string;
  subclass?: string;
}

/** One entry of the POI type catalog, from `GET /api/poi-types` — the
 *  single source of truth for which place types are displayed on the map
 *  and reviewable (app/places/poi_types.py, docs/poi-types.md). */
export interface PoiType {
  id: string;
  label: string;
  group: string;
  match: PoiTypeMatch[];
  /** OSM tag specs (key or key=value) — the backend reviewable filter. */
  specs: string[];
}

/** One entry of the logged-in user's following list, from `GET /api/me/following`. */
export interface FollowingEntry {
  actor_uri: string;
  username: string;
  display_name: string;
}

/** One entry of the logged-in user's follower list, from `GET /api/me/followers`. */
export interface FollowerEntry {
  actor_uri: string;
  username: string;
  display_name: string;
}

/** Public profile of any actor (local or federated), from `GET /api/users/{id}` —
 *  shown at the SPA route `/u/<id>`, reached by clicking a review's author. */
export interface UserProfile {
  id: number;
  username: string;
  display_name: string;
  actor_uri: string;
  is_admin: boolean;
  is_local: boolean;
  review_count: number;
  reviews: Review[];
}

/** A local account as listed by `GET /api/admin/users` (admin only). */
export interface AdminUser {
  id: number;
  username: string;
  display_name: string;
  is_admin: boolean;
  /** Suspended accounts can't log in and their sessions are invalidated. */
  is_suspended: boolean;
  created_at: string;
}

/** A Nominatim search / reverse-geocode result. */
export interface NominatimResult {
  lat: string;
  lon: string;
  display_name: string;
  type?: string;
  category?: string;
  /** Structured address parts (road, city, postcode, country, …) — the
   * search proxy requests `addressdetails=1`. */
  address?: Record<string, string>;
}

/** A reviewable place near a clicked point, from the server's OSM-API
 * lookup — one entry of the `candidates` list in a reverse-geocode
 * response, sorted by distance. */
export interface PoiCandidate {
  name: string;
  /** OSM tag key that made it reviewable, e.g. "shop" or "amenity". */
  type: string;
  /** Value of that tag — the category, e.g. "cafe" for amenity=cafe. */
  value?: string;
  lat: number;
  lon: number;
  distance_m: number;
  /** Whitelisted OSM tags of the place (website, phone, opening_hours,
   * cuisine, wheelchair, ele, …) — the panel renders these. */
  tags?: Record<string, string>;
}

/** `GET /api/reverse-geocode` — Nominatim reverse geocode enriched with the
 * distance-sorted reviewable candidates around the point, so the UI can let
 * the user pick the exact place when several share one spot. */
export interface ReverseGeocodeResult {
  display_name: string;
  name?: string;
  /** The Nominatim display name without the prepended POI label. */
  address?: string;
  /** Nominatim's structured address parts (road, city, postcode, country, …),
   * from `addressdetails=1` on the reverse call. */
  address_details?: Record<string, string>;
  candidates?: PoiCandidate[];
  /** Nominatim's class/type of the clicked object, e.g. "highway". */
  class?: string;
  type?: string;
}

/** Where a new review is being placed (review-form state). */
export interface Draft {
  lat: number | null;
  lng: number | null;
  placeName: string;
  placeAddress: string;
  /** Label for the "selected location" chip: place name or coordinates. */
  label: string;
  /**
   * True when the draft is bound to a picked place — map clicks and pin
   * dragging must not move it. False for a blank form, where the location
   * is chosen by clicking the map.
   */
  locked: boolean;
}

/** A place picked in the global map search — shown as a marker + popup. */
export interface SearchMarker {
  lat: number;
  lng: number;
  name: string;
  address: string;
}

/**
 * A place (from the global search or a map place marker) used to pre-fill
 * the review form, so the user doesn't have to search for it again.
 */
export interface PlaceSelection {
  lat: number;
  lng: number;
  name: string;
  address: string;
  /** Category label from the OSM tag that made the place reviewable,
   * e.g. "Cafe" — only set when the place came from the OSM candidate list. */
  category?: string;
  /** Whitelisted OSM tags of the place (website, phone, opening_hours, …). */
  tags?: Record<string, string>;
  /** Nominatim's structured address parts, when a geocode provided them. */
  addressDetails?: Record<string, string>;
}

/**
 * MapPage asks the map to focus this point, with padding so the point lands
 * in the visible area (desktop: beside the sidebar/panel; mobile: above the
 * bottom sheet and below the floating search bar).
 */
export interface FocusTarget {
  lat: number;
  lng: number;
  zoom: number;
  padLeft: number;
  padTop: number;
  padRight: number;
  padBottom: number;
}

/**
 * Structural subset of MapLibre's LngLatBounds (avoids importing MapLibre
 * here) — map.getBounds() satisfies it directly.
 */
export interface MapBounds {
  getSouth(): number;
  getNorth(): number;
  getWest(): number;
  getEast(): number;
}
