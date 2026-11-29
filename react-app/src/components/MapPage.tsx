import type { LatLngBounds } from "leaflet";
import { useCallback, useEffect, useRef, useState, type CSSProperties } from "react";

import {
  ApiError,
  createReview,
  deleteReview,
  errorFromResponse,
  fetchMeta,
  fetchReviews,
  reverseGeocode,
  updateReview,
} from "../api";
import { useBottomSheet } from "../hooks/useBottomSheet";
import { useMediaQuery } from "../hooks/useMediaQuery";
import {
  addressDetailsFromTags,
  addressFromTags,
  humanizeTag,
  nearestReview,
  reviewsAtPlace,
} from "../places";
import MapView from "./MapView";
import PlacePanel from "./PlacePanel";
import ReviewFilter from "./ReviewFilter";
import ReviewForm from "./ReviewForm";
import ReviewList from "./ReviewList";
import SearchBox from "./SearchBox";
import ThemeToggle from "./ThemeToggle";
import type {
  Draft,
  FocusTarget,
  Me,
  NominatimResult,
  PlaceSelection,
  PoiCandidate,
  Review,
  ReviewScope,
  SearchMarker,
} from "../types";

const SIDEBAR_W = 380;

interface MapPageProps {
  user: Me | null;
  userLoaded: boolean;
  onOpenProfile: () => void;
  /** Open another actor's public profile page (/u/<id>). */
  onOpenUserProfile: (actorId: number) => void;
}

/**
 * The map page — layout, state and data flow for the whole app.
 * Ported from app/static/app.js.
 */
export default function MapPage({
  user,
  userLoaded,
  onOpenProfile,
  onOpenUserProfile,
}: MapPageProps) {
  const [reviews, setReviews] = useState<Review[]>([]);
  /** True while a review load is in flight (drives skeleton cards). */
  const [loading, setLoading] = useState(true);
  /** "all" = everything in bounds; "following" = own + followed; "local" = this server. */
  const [scope, setScope] = useState<ReviewScope>("all");
  /** Text of the sidebar filter input; `appliedFilter` is its debounced value
   *  that actually drives the query. */
  const [filterText, setFilterText] = useState("");
  const [appliedFilter, setAppliedFilter] = useState("");
  /** Minimum rating filter (stars), null = any. */
  const [minRating, setMinRating] = useState<number | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  /**
   * The review being edited, when the form was opened from a place the
   * logged-in user already reviewed — null for a brand-new review.
   */
  const [editingReview, setEditingReview] = useState<Review | null>(null);
  /**
   * Place picked via the global search: shown as a map marker and as the
   * place panel in the sidebar. Cleared when the search text is removed
   * or the panel is closed.
   */
  const [selectedPlace, setSelectedPlace] = useState<PlaceSelection | null>(null);
  /**
   * Distance-sorted POI candidates around the selected map point (from the
   * reverse geocode) — shown in the place panel so the user can pick the
   * exact place when several share one ~11 m bucket; the first (closest) is
   * auto-selected. ``poiBaseAddress`` is the Nominatim display name without
   * the POI label, used as the address when a candidate is picked.
   */
  const [poiCandidates, setPoiCandidates] = useState<PoiCandidate[]>([]);
  const [poiBaseAddress, setPoiBaseAddress] = useState("");
  /**
   * Candidate currently hovered (or focused) in the place panel's list —
   * the map marker moves to it, so the user sees where each candidate sits
   * before picking one.
   */
  const [hoveredCandidate, setHoveredCandidate] = useState<PoiCandidate | null>(
    null,
  );
  const [focus, setFocus] = useState<FocusTarget | null>(null);
  /**
   * A freshly picked point awaiting reverse geocoding — the effect below
   * fills in the name/address of the draft or selected place that still
   * matches these coordinates. ``target`` is "draft" (review form), "place"
   * (map click / search pick — the candidate picker is shown) or "review"
   * (panel opened from a review card / marker — enriched, but no picker).
   */
  const [pendingGeocode, setPendingGeocode] = useState<{
    lat: number;
    lng: number;
    target: "draft" | "place" | "review";
  } | null>(null);
  /** Registration mode from /api/meta — hides the Register button when "closed". */
  const [registrationMode, setRegistrationMode] = useState("open");
  /** Error from a card-initiated delete (no form is open to show it in). */
  const [listError, setListError] = useState<string | null>(null);

  useEffect(() => {
    if (user) return;
    fetchMeta()
      .then((m) => setRegistrationMode(m.registration_mode))
      .catch(() => {});
  }, [user]);

  const isMobile = useMediaQuery("(max-width: 768px)");
  const {
    sheet,
    dragDy,
    onPointerDown: onSheetPointerDown,
    onPointerMove: onSheetPointerMove,
    onPointerUp: onSheetPointerUp,
    onPointerCancel: onSheetPointerCancel,
    onHandleClick: onSheetHandleClick,
  } = useBottomSheet();

  const lastBounds = useRef<LatLngBounds | null>(null);
  /** Aborts the in-flight review load when the bounds change again. */
  const reviewsAbort = useRef<AbortController | null>(null);

  /**
   * Padding for map focus: desktop keeps the point clear of the sidebar;
   * mobile keeps it clear of the floating search bar and the account /
   * contribute / deploy / zoom / locate rows below it (they end at ~258 px)
   * and the bottom sheet.
   */
  const makeFocus = useCallback(
    (lat: number, lng: number, zoom: number): FocusTarget =>
      isMobile
        ? { lat, lng, zoom, padLeft: 30, padTop: 268, padRight: 30, padBottom: 164 }
        : {
          lat,
          lng,
          zoom,
          padLeft: SIDEBAR_W + 30,
          padTop: 30,
          padRight: 30,
          padBottom: 30,
        },
    [isMobile],
  );

  /**
   * Sheet state as shown — an open review form lives at the bottom of the
   * sheet, so the sheet is forced expanded on mobile to give it room.
   */
  const shownSheet = formOpen ? "expanded" : sheet;

  /** Live height while the mobile bottom sheet is being dragged. */
  const sheetBase = shownSheet === "expanded" ? "85dvh" : "var(--sheet-peek)";
  const sheetStyle =
    dragDy != null
      ? {
        height: `max(64px, min(calc(${sheetBase} - ${dragDy}px), 92dvh))`,
        transition: "none",
      }
      : undefined;

  // Debounce the filter text so we don't refetch on every keystroke.
  useEffect(() => {
    const t = setTimeout(() => setAppliedFilter(filterText), 300);
    return () => clearTimeout(t);
  }, [filterText]);

  const loadReviews = useCallback(
    async (bounds: LatLngBounds) => {
      lastBounds.current = bounds;
      // Cancel any in-flight load — only the response for the latest
      // bounds/scope/filter may update the map.
      reviewsAbort.current?.abort();
      const ctrl = new AbortController();
      reviewsAbort.current = ctrl;
      setLoading(true);
      try {
        setReviews(
          await fetchReviews(bounds, ctrl.signal, scope, {
            q: appliedFilter.trim() || undefined,
            minRating,
          }),
        );
      } catch (err) {
        if ((err as Error).name === "AbortError") return;
        if (err instanceof ApiError && err.status === 401) {
          // Session expired while filtering by "following" — re-login.
          window.location.href = "/login";
          return;
        }
        console.error("Failed to load reviews", err);
      } finally {
        if (reviewsAbort.current === ctrl) setLoading(false);
      }
    },
    [scope, appliedFilter, minRating],
  );

  /** Refetch at the current bounds when the scope or filters change. */
  useEffect(() => {
    if (lastBounds.current) void loadReviews(lastBounds.current);
  }, [loadReviews]);

  /**
   * Select a place (review card, place marker): open the place panel. The
   * stored review only carries name/address, so the reverse geocode is
   * fired too — it fills in the category, OSM tags and structured address
   * when it resolves. Target "review": no candidate picker is shown.
   */
  const selectPlace = useCallback(
    (place: PlaceSelection) => {
      setSelectedPlace(place);
      setPoiCandidates([]);
      setPoiBaseAddress("");
      setPendingGeocode({ lat: place.lat, lng: place.lng, target: "review" });
      setFocus(makeFocus(place.lat, place.lng, 16));
    },
    [makeFocus],
  );

  /** A review card was clicked — open the panel of its place. */
  const selectReview = useCallback(
    (review: Review) => {
      selectPlace({
        lat: review.latitude,
        lng: review.longitude,
        name: review.place_name,
        address: review.place_address,
      });
    },
    [selectPlace],
  );

  /**
   * A review's author was clicked: if it's the logged-in user, open their own
   * /profile page; otherwise open that actor's public profile (/u/<id>).
   */
  const openActorProfile = useCallback(
    (review: Review) => {
      if (user && review.actor_id === user.id) onOpenProfile();
      else onOpenUserProfile(review.actor_id);
    },
    [user, onOpenProfile, onOpenUserProfile],
  );

  /**
   * Open the review form for a specific place (place panel / place marker
   * "add your review" / "edit your review"). When the logged-in user already
   * reviewed this place, `existingReview` is passed and the form opens in
   * edit mode for that review. The draft is pre-filled with the place and
   * locked, so map clicks can't move the location.
   */
  const openForm = useCallback(
    (place: PlaceSelection, existingReview?: Review) => {
      if (!user) {
        // Logged out — send to /login.
        window.location.href = "/login";
        return;
      }
      setDraft({
        lat: place.lat,
        lng: place.lng,
        placeName: place.name,
        placeAddress: place.address,
        label: place.name,
        locked: true,
      });
      setEditingReview(existingReview ?? null);
      // The form sits inside the sidebar, so only the sidebar width needs
      // padding.
      setFocus(makeFocus(place.lat, place.lng, 16));
      setFormOpen(true);
    },
    [user, makeFocus],
  );

  const closeForm = useCallback(() => {
    setFormOpen(false);
    setDraft(null);
    setEditingReview(null);
  }, []);

  const onDraftMove = useCallback((lat: number, lng: number) => {
    setDraft((d) =>
      d && !d.locked
        ? { ...d, lat, lng, label: `${lat.toFixed(4)}, ${lng.toFixed(4)}` }
        : d,
    );
  }, []);

  /**
   * Reverse-geocode the pending point and fill in the name/address of
   * whichever state (draft or selected place) still matches the coordinates.
   * One effect owns the async lookup; the coordinate guard covers the case
   * where the user picked a different spot before it resolved.
   */
  useEffect(() => {
    if (!pendingGeocode) return;
    const { lat, lng, target } = pendingGeocode;
    let cancelled = false;
    reverseGeocode(lat, lng)
      .then((result) => {
        if (cancelled || !result) return;
        const displayName = result.display_name;
        const name = displayName.split(",")[0];
        const top = result.candidates?.[0];
        if (target === "draft") {
          setDraft((d) => {
            if (!d || d.locked || d.lat !== lat || d.lng !== lng) return d;
            // Snap the placement pin to the nearest reviewable place too, so
            // a review started from a map click lands in the same bucket as
            // the place panel / search pick of that POI.
            if (top) {
              return {
                ...d,
                lat: top.lat,
                lng: top.lon,
                placeName: top.name,
                placeAddress: displayName,
              };
            }
            return { ...d, placeName: name, placeAddress: displayName };
          });
        } else {
          // The candidate picker only makes sense for a fresh map click /
          // search pick — a panel opened from an existing review is just
          // enriched, without a "several places here" list.
          if (target === "place") {
            setPoiCandidates(result.candidates ?? []);
            setPoiBaseAddress(result.address ?? displayName);
          }
          setSelectedPlace((p) => {
            if (!p || p.lat !== lat || p.lng !== lng) return p;
            // Opened from an existing review/marker: keep the review's own
            // coordinates and name. Reviews live in the bucket of their own
            // coordinates — snapping to a nearby POI would look up a
            // different bucket and hide the review (e.g. a city-level
            // federated post snapped onto a street address).
            if (target === "review") {
              return { ...p, addressDetails: result.address_details };
            }
            // When the candidate list appears, auto-select the first (closest)
            // element: the marker moves to it and the panel names that exact
            // place. For a road this snaps to its canonical (centroid) point,
            // so every review of the same road lands in the same bucket.
            if (top) {
              return {
                ...p,
                lat: top.lat,
                lng: top.lon,
                name: top.name,
                // Label-included display ("Indian Zayeka, Life School
                // Lausanne, 8, …") — same format as a search pick's address.
                address: displayName,
                category: top.value ? humanizeTag(top.value) : undefined,
                tags: top.tags,
                // The candidate's own addr:* address wins over the clicked
                // point's reverse-geocoded address in the panel.
                addressDetails:
                  addressDetailsFromTags(top.tags) ?? result.address_details,
              };
            }
            return {
              ...p,
              name,
              address: displayName,
              addressDetails: result.address_details,
            };
          });
        }
      })
      .catch((err) => console.error("Reverse geocode failed", err));
    return () => {
      cancelled = true;
    };
  }, [pendingGeocode]);

  /**
   * Map click while the form is open: drop the draggable placement marker
   * and reverse-geocode to fill the place name / address fields. Ignored
   * when the draft is locked to a specific place.
   */
  const onMapClick = useCallback((lat: number, lng: number) => {
    const label = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
    setDraft((d) =>
      d?.locked
        ? d
        : { lat, lng, placeName: "", placeAddress: "", label, locked: false },
    );
    setPendingGeocode({ lat, lng, target: "draft" });
  }, []);

  /**
   * Place picked in the global map search: drop the map marker, open the
   * place panel in the sidebar, and move the map to the place.
   */
  const onSearchPlaceSelected = useCallback(
    (result: NominatimResult) => {
      const lat = parseFloat(result.lat);
      const lng = parseFloat(result.lon);
      setSelectedPlace({
        lat,
        lng,
        name: result.display_name.split(",")[0],
        address: result.display_name,
        addressDetails: result.address,
      });
      setPoiCandidates([]);
      setPoiBaseAddress("");
      // Reverse-geocode the search pick too, so it snaps to the same
      // reviewable candidate a map click at that spot would pick — the same
      // POI then always lands in the same place bucket (no duplicate
      // reviews whether you arrive by search or by click).
      setPendingGeocode({ lat, lng, target: "place" });
      setFocus(makeFocus(lat, lng, 16));
    },
    [makeFocus],
  );

  /**
   * Pick one of the candidate POIs at the selected spot: the place panel
   * (and any review started from it) then names that exact place, with the
   * street address behind it. The position snaps to the candidate's exact
   * marker coordinates, so every pick of the same POI lands in the same
   * place bucket — a duplicate review is impossible (409 from the server).
   */
  const onSelectCandidate = useCallback(
    (c: PoiCandidate) => {
      setSelectedPlace((p) =>
        p
          ? {
              ...p,
              lat: c.lat,
              lng: c.lon,
              name: c.name,
              // The picked place's own address (addr:* tags) when it has
              // one, else the clicked point's address.
              address: `${c.name}, ${addressFromTags(c.tags, poiBaseAddress)}`,
              category: c.value ? humanizeTag(c.value) : undefined,
              tags: c.tags,
              addressDetails: addressDetailsFromTags(c.tags) ?? p.addressDetails,
            }
          : p,
      );
      // The pick is final: close the picker, so the panel shows the chosen
      // place in full (info, reviews, rate button) — same as a search pick.
      setPoiCandidates([]);
      setPoiBaseAddress("");
      setHoveredCandidate(null);
    },
    [poiBaseAddress],
  );

  /**
   * Close the place panel (✕ button or cleared search text): back to the
   * standard sidebar, map marker removed — and the review form (which is
   * bound to that place) closes too.
   */
  const closePlacePanel = useCallback(() => {
    setSelectedPlace(null);
    setPoiCandidates([]);
    setPoiBaseAddress("");
    closeForm();
  }, [closeForm]);

  /**
   * Map click while no form is open: select the clicked spot as a place and
   * open the place panel, like a search pick. The panel opens immediately
   * with the coordinates — the real name/address are filled in when the
   * reverse geocode resolves. The spot is already in view, so the map
   * doesn't need to move.
   */
  const onMapSelect = useCallback(
    (lat: number, lng: number) => {
      // A click near an existing review opens that review's place (with its
      // reviews) instead of snapping to a fresh POI — otherwise a click at a
      // review's marker can open a nearby POI panel with an empty list (e.g.
      // a city-level federated post next to a street address). A marker is
      // much wider than one ~11 m bucket, so match by distance, not bucket.
      const hit = nearestReview(reviews, lat, lng, 30);
      if (hit) {
        selectPlace({
          lat: hit.latitude,
          lng: hit.longitude,
          name: hit.place_name,
          address: hit.place_address,
        });
        return;
      }
      const coords = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
      setSelectedPlace({ lat, lng, name: coords, address: coords });
      setPoiCandidates([]);
      setPoiBaseAddress("");
      setPendingGeocode({ lat, lng, target: "place" });
    },
    [reviews, selectPlace],
  );

  /** Submit the review form (create, or update when editing). Returns success
   *  or an error message. */
  const submitReview = useCallback(
    async (
      content: string,
      rating: number,
    ): Promise<{ ok: boolean; error?: string }> => {
      if (!draft || draft.lat == null || draft.lng == null) {
        return { ok: false, error: "Please search for and select a place first." };
      }
      // When editing, keep the review at its original place — the form's
      // location is only the picked place, not editable.
      const lat = editingReview?.latitude ?? draft.lat;
      const lng = editingReview?.longitude ?? draft.lng;
      const placeName = editingReview?.place_name ?? draft.placeName;
      const placeAddress = editingReview?.place_address ?? draft.placeAddress;
      let resp: Response;
      try {
        resp = editingReview
          ? await updateReview(editingReview.id, {
              content,
              rating,
              latitude: lat,
              longitude: lng,
              place_name: placeName,
              place_address: placeAddress,
            })
          : await createReview({
              content,
              rating,
              latitude: lat,
              longitude: lng,
              place_name: placeName,
              place_address: placeAddress,
            });
      } catch (err) {
        return {
          ok: false,
          error: `Error ${editingReview ? "updating" : "creating"} review: ${(err as Error).message}`,
        };
      }
      if (resp.status === 401) {
        // Logged out (or session expired) — send the user to the login page.
        window.location.href = "/login";
        return { ok: false };
      }
      if (!resp.ok) {
        return { ok: false, error: await errorFromResponse(resp) };
      }
      // Success — close the form and refresh the list at the current bounds.
      setFormOpen(false);
      setDraft(null);
      setEditingReview(null);
      if (lastBounds.current) await loadReviews(lastBounds.current);
      return { ok: true };
    },
    [draft, editingReview, loadReviews],
  );

  /** Delete the review being edited. Returns success or an error message. */
  const deleteEditingReview = useCallback(async (): Promise<{
    ok: boolean;
    error?: string;
  }> => {
    if (!editingReview) {
      return { ok: false, error: "No review is being edited." };
    }
    let resp: Response;
    try {
      resp = await deleteReview(editingReview.id);
    } catch (err) {
      return { ok: false, error: `Error deleting review: ${(err as Error).message}` };
    }
    if (resp.status === 401) {
      // Logged out (or session expired) — send the user to the login page.
      window.location.href = "/login";
      return { ok: false };
    }
    if (!resp.ok) {
      return { ok: false, error: await errorFromResponse(resp) };
    }
    // Success — close the form and refresh the list at the current bounds.
    setFormOpen(false);
    setDraft(null);
    setEditingReview(null);
    if (lastBounds.current) await loadReviews(lastBounds.current);
    return { ok: true };
  }, [editingReview, loadReviews]);

  /**
   * Delete a review from its card (own review, or any review as admin).
   * Confirms first, then deletes via the API and refreshes the list.
   */
  const handleDeleteReview = useCallback(
    async (review: Review) => {
      if (!user) return;
      const who = review.display_name || review.username;
      const question =
        review.actor_id === user.id
          ? "Delete your review? This cannot be undone."
          : `Delete ${who}'s review? This cannot be undone.`;
      if (!window.confirm(question)) return;
      setListError(null);
      let resp: Response;
      try {
        resp = await deleteReview(review.id);
      } catch (err) {
        setListError(`Error deleting review: ${(err as Error).message}`);
        return;
      }
      if (resp.status === 401) {
        // Logged out (or session expired) — send the user to the login page.
        window.location.href = "/login";
        return;
      }
      if (!resp.ok) {
        setListError(await errorFromResponse(resp));
        return;
      }
      // If the deleted review was open in the edit form, close the form.
      if (editingReview?.id === review.id) {
        setFormOpen(false);
        setDraft(null);
        setEditingReview(null);
      }
      if (lastBounds.current) await loadReviews(lastBounds.current);
    },
    [user, editingReview, loadReviews],
  );

  // The candidate under the pointer in the list, if it is still in the
  // current list (identity check — a stale hover from a previous list falls
  // back to the selected place).
  const hovered =
    hoveredCandidate && poiCandidates.some((c) => c === hoveredCandidate)
      ? hoveredCandidate
      : null;
  // The map marker: at the hovered candidate while the pointer is over the
  // candidate list, otherwise at the selected place. The hovered row's
  // bubble shows that place's own address (addr:* tags), not the clicked
  // point's.
  const mapMarker: SearchMarker | null = hovered
    ? {
        lat: hovered.lat,
        lng: hovered.lon,
        name: hovered.name,
        address: addressFromTags(
          hovered.tags,
          poiBaseAddress || selectedPlace?.address || "",
        ),
      }
    : selectedPlace;
  // The panel shows the selected place only — hovering a candidate row moves
  // just the map marker, so the header and info don't flicker between places
  // while the pointer crosses the list. Clicking a row selects that place,
  // and the panel then shows it in full, like a search pick.
  const panelPlace: PlaceSelection | null = selectedPlace;

  return (
    <div className="app">
      <MapView
        reviews={reviews}
        draft={draft}
        searchMarker={mapMarker}
        userId={user?.id ?? null}
        formOpen={formOpen}
        focus={focus}
        onBoundsChange={loadReviews}
        onMapClick={onMapClick}
        onMapSelect={onMapSelect}
        onDraftMove={onDraftMove}
        onSelectPlace={selectPlace}
        onRatePlace={openForm}
      />

      {/* Account button floats over the map's top-right corner — the sidebar
          header stays app-level (wordmark + theme/auth), and the profile
          page (with its Log out button) is one tap away. */}
      {user && (
        <button
          type="button"
          className="account-btn"
          title={`Profile — logged in as ${user.display_name || user.username}`}
          onClick={onOpenProfile}
        >
          <span className="avatar" aria-hidden="true">
            {(user.display_name || user.username).charAt(0)}
          </span>
          <span className="account-label">
            {user.display_name || user.username}
          </span>
        </button>
      )}

      {/* Contribute / deploy pills float on the map's top-right, stacked
          under the account button: icon-only pills that reveal their label
          on hover/focus. Without a logged-in user there is no account
          button, so they start at the corner (-solo variants). */}
      <a
        className={user ? "map-pill forge-btn" : "map-pill forge-btn-solo"}
        href="https://forge.mielle.dev/MielleLabs/pheme"
        target="_blank"
        rel="noopener noreferrer"
        title="Contribute — source code on Forgejo"
        aria-label="Contribute — source code on Forgejo"
      >
        {/* Official Forgejo logo (Simple Icons path, brand color #FB923C). */}
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="#FB923C"
          aria-hidden="true"
        >
          <path d="M16.7773 0c1.6018 0 2.9004 1.2986 2.9004 2.9005s-1.2986 2.9004-2.9004 2.9004c-1.0854 0-2.0315-.596-2.5288-1.4787H12.91c-2.3322 0-4.2272 1.8718-4.2649 4.195l-.0007 2.1175a7.0759 7.0759 0 0 1 4.148-1.4205l.1176-.001 1.3385.0002c.4973-.8827 1.4434-1.4788 2.5288-1.4788 1.6018 0 2.9004 1.2986 2.9004 2.9005s-1.2986 2.9004-2.9004 2.9004c-1.0854 0-2.0315-.596-2.5288-1.4787H12.91c-2.3322 0-4.2272 1.8718-4.2649 4.195l-.0007 2.319c.8827.4973 1.4788 1.4434 1.4788 2.5287 0 1.602-1.2986 2.9005-2.9005 2.9005-1.6018 0-2.9004-1.2986-2.9004-2.9005 0-1.0853.596-2.0314 1.4788-2.5287l-.0002-9.9831c0-3.887 3.1195-7.0453 6.9915-7.108l.1176-.001h1.3385C14.7458.5962 15.692 0 16.7773 0ZM7.2227 19.9052c-.6596 0-1.1943.5347-1.1943 1.1943s.5347 1.1943 1.1943 1.1943 1.1944-.5347 1.1944-1.1943-.5348-1.1943-1.1944-1.1943Zm9.5546-10.4644c-.6596 0-1.1944.5347-1.1944 1.1943s.5348 1.1943 1.1944 1.1943c.6596 0 1.1943-.5347 1.1943-1.1943s-.5347-1.1943-1.1943-1.1943Zm0-7.7346c-.6596 0-1.1944.5347-1.1944 1.1943s.5348 1.1943 1.1944 1.1943c.6596 0 1.1943-.5347 1.1943-1.1943s-.5347-1.1943-1.1943-1.1943Z" />
        </svg>
        <span className="pill-label">Contribute</span>
      </a>
      <a
        className={user ? "map-pill deploy-btn" : "map-pill deploy-btn-solo"}
        href="https://pypi.org/project/pheme-reviews/"
        target="_blank"
        rel="noopener noreferrer"
        title="Deploy your own instance — pheme-reviews on PyPI"
        aria-label="Deploy your own instance — pheme-reviews on PyPI"
      >
        {/* Official PyPI logo (Simple Icons path, brand color #3775A9). */}
        <svg
          width="18"
          height="18"
          viewBox="0 0 24 24"
          fill="#3775A9"
          aria-hidden="true"
        >
          <path d="M23.922 13.58v3.912L20.55 18.72l-.078.055.052.037 3.45-1.256.026-.036v-3.997l-.053-.036-.025.092z M23.621 5.618l-3.04 1.107v3.912l3.339-1.215V5.509zM23.92 13.457V9.544l-3.336 1.215v3.913zM20.47 14.71V10.8L17.17 12v3.913zM17.034 19.996v-3.912l-3.313 1.206v3.912zM17.17 16.057v3.868l3.314-1.206V14.85l-3.314 1.206zm2.093 1.882c-.367.134-.663-.074-.663-.463s.296-.814.663-.947c.365-.133.662.075.662.464s-.297.814-.662.946z M13.225 9.315l.365-.132-3.285-1.197-3.323 1.21.102.037 3.184 1.16zM20.507 10.664V6.751L17.17 7.965v3.913zM17.058 11.918V8.005l-3.302 1.202v3.912zM13.643 9.246l-3.336 1.215v3.913l3.336-1.215zM6.907 13.165l3.322 1.209v-3.913L6.907 9.252z M10.34 7.873l3.281 1.193V5.198l-3.28-1.193zM20.507 2.715L17.19 3.922v3.913l3.317-1.207zM16.95 3.903L13.724 2.73l-3.269 1.19 3.225 1.174zM15.365 4.606l-1.624.592v3.868l3.317-1.207V3.991l-1.693.615zm-.391 2.778c-.367.134-.662-.074-.662-.464s.295-.813.662-.946c.366-.133.663.074.663.464s-.297.813-.663.946z M10.229 18.41v-3.914l-3.322-1.209V17.2zM13.678 17.182v-3.913l-3.371 1.227v3.913z M13.756 17.154l3.3-1.2V12.04l-3.3 1.2zM13.678 21.217l-3.371 1.227v-3.912h-.078v3.912l-3.322-1.209v-3.913l-.053-.058-.025-.06-3.336-1.21v-3.948l.034.013 3.287 1.196.015-.078-3.261-1.187 3.26-1.187v-.109L3.876 9.62l-.307-.112 3.26-1.188v.877l.079-.055V6.769l3.257 1.185.058-.061L7.084 6.75l-.102-.037 3.24-1.179v-.083L6.854 6.677v.018l-.025.018v1.523L3.44 9.47v.02l-.025.017v4.007l-3.39 1.233v.019L0 14.784v3.995l.025.037 3.4 1.237.008-.006.007.01 3.4 1.238.008-.006.006.01 3.4 1.237.014-.009.012.01 3.45-1.256.026-.037-.078-.027zM3.493 9.563l3.257 1.185-3.257 1.187V9.562zM3.4 19.96L.078 18.752v-3.913l2.361.86.96.349v3.913zm.015-3.99L.335 14.85l-.182-.066 3.262-1.187v2.374zm3.399 5.231l-3.321-1.209v-3.912l3.321 1.209v3.912zM23.791 5.434l-3.21-1.17v2.338zM20.387 2.643l-3.24-1.18-3.27 1.19 3.247 1.182z" />
        </svg>
        <span className="pill-label">Deploy</span>
      </a>

      <aside className="sidebar" data-sheet={shownSheet} style={sheetStyle}>
        <button
          type="button"
          className="sheet-handle"
          aria-label="Review list — drag or tap to resize"
          onPointerDown={onSheetPointerDown}
          onPointerMove={onSheetPointerMove}
          onPointerUp={onSheetPointerUp}
          onPointerCancel={onSheetPointerCancel}
          onClick={onSheetHandleClick}
        >
          <span className="sheet-handle-bar" />
        </button>
        {panelPlace ? (
          <PlacePanel
            place={panelPlace}
            reviews={reviewsAtPlace(
              reviews,
              panelPlace.lat,
              panelPlace.lng,
              panelPlace.name,
            )}
            candidates={poiCandidates}
            baseAddress={poiBaseAddress}
            onSelectCandidate={onSelectCandidate}
            onHoverCandidate={setHoveredCandidate}
            user={user}
            formOpen={formOpen}
            onRatePlace={openForm}
            onDeleteReview={handleDeleteReview}
            onSelectActor={openActorProfile}
            onClose={closePlacePanel}
          />
        ) : (
          <>
            <div className="sidebar-header">
              <h1 className="wordmark">
                <svg
                  className="wordmark-logo"
                  viewBox="0 0 24 24"
                  aria-hidden="true"
                >
                  <defs>
                    <linearGradient id="wordmark-g" x1="0" y1="0" x2="1" y2="1">
                      <stop offset="0" stopColor="#5b5bd6" />
                      <stop offset="1" stopColor="#a855f7" />
                    </linearGradient>
                  </defs>
                  <path
                    fill="url(#wordmark-g)"
                    d="M12 1.8a7.2 7.2 0 0 0-7.2 7.2c0 5.4 7.2 13.2 7.2 13.2s7.2-7.8 7.2-13.2A7.2 7.2 0 0 0 12 1.8z"
                  />
                  <path
                    fill="#fff"
                    d="M12 6.1l1.25 2.53 2.79.4-2.02 1.97.48 2.78L12 12.65l-2.5 1.31.48-2.78-2.02-1.97 2.79-.4z"
                  />
                </svg>
                Pheme
              </h1>
              <div className="header-actions">
                {userLoaded && !user && (
                  <>
                    {registrationMode !== "closed" && (
                      <a href="/register" className="btn btn-sm btn-secondary">
                        Register
                      </a>
                    )}
                    <a href="/login" className="btn btn-sm btn-primary">
                      Sign in
                    </a>
                  </>
                )}
                <ThemeToggle />
              </div>
            </div>

            <ScopeToggle scope={scope} onChange={setScope} loggedIn={!!user} />

            <SearchBox onSelect={onSearchPlaceSelected} onClear={closePlacePanel} />

            <ReviewFilter
              text={filterText}
              onTextChange={setFilterText}
              minRating={minRating}
              onMinRatingChange={setMinRating}
            />

            {listError && <div className="form-error list-error">{listError}</div>}

            <ReviewList
              reviews={reviews}
              onSelect={selectReview}
              onSelectActor={openActorProfile}
              user={user}
              onDeleteReview={handleDeleteReview}
              loading={loading}
              emptyMessage={
                appliedFilter.trim() || minRating != null
                  ? "No reviews match your filters in this area."
                  : scope === "following"
                    ? "No reviews from you or people you follow in this area."
                    : scope === "local"
                      ? "No local reviews in this area."
                      : undefined
              }
            />
          </>
        )}

        {/* The review form is the bottom part of the left panel, not a
            separate side panel. */}
        {formOpen && draft && (
          <ReviewForm
            initialReview={editingReview}
            onSubmit={submitReview}
            onDelete={deleteEditingReview}
            onClose={closeForm}
          />
        )}
      </aside>
    </div>
  );
}

/** Segmented scope control (All / Following / Local) with a sliding thumb. */
function ScopeToggle({
  scope,
  onChange,
  loggedIn,
}: {
  scope: ReviewScope;
  onChange: (scope: ReviewScope) => void;
  loggedIn: boolean;
}) {
  const options: { value: ReviewScope; label: string; title: string }[] = [
    { value: "all", label: "All", title: "All reviews in this area" },
    ...(loggedIn
      ? [
          {
            value: "following" as ReviewScope,
            label: "Following",
            title: "Only your reviews and reviews from people you follow",
          },
        ]
      : []),
    {
      value: "local",
      label: "Local",
      title: "Only reviews from users on this server",
    },
  ];
  const active = options.findIndex((o) => o.value === scope);
  return (
    <div
      className="scope-toggle"
      role="group"
      aria-label="Review scope"
      style={{ "--active": active, "--count": options.length } as CSSProperties}
    >
      <span className="scope-thumb" aria-hidden="true" />
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          className={scope === o.value ? "active" : ""}
          aria-pressed={scope === o.value}
          onClick={() => onChange(o.value)}
          title={o.title}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
