# POI types: one list for display and reviews

The **POI type catalog** (`app/places/poi_types.py`) is the single source of
truth for which place types exist on this server. By construction, a type in
the catalog is **both drawn on the map and reviewable** (selectable when you
click) — the two sets can no longer drift apart; this replaces the old
hand-maintained allow/exclude list.

- **Display**: the React SPA fetches the catalog (`GET /api/poi-types`) and
  filters the map's `poi` layers at runtime to the types the user has
  enabled (see [Runtime display filtering](#runtime-display-filtering)).
- **Reviewable**: the backend's candidate filter (`Places.DEFAULT_REVIEWABLE_
  TAGS`) is *derived* from the catalog's OSM specs — same list, no second
  place to edit.
- **User subsets**: each user picks which catalog types they want to see
  (the "POI types" button on the map). Logged-in users: saved to their
  account, following them across devices. Anonymous: localStorage.

Non-catalog POIs are neither drawn nor reviewable. Roads, localities and
peaks/passes are not POI types — they stay reviewable via `NON_POI_SPECS`
in the catalog module and are never display-filtered (they are base-map
features, not toggles).

## Catalog entries

```python
poi_type("clothing", "Clothes & bags", "Shops", [tile_match("clothing_store")],
         ["shop=clothes", "shop=bag"]),
```

`poi_type(...)` builds one catalog entry and `tile_match(tile_class,
subclass?)` builds one match alternative — both are small helpers defined
at the top of the module, with docstrings.

| Field | Meaning |
| ----- | ------- |
| `id` | Stable identifier — stored in the user's account subset and used by the SPA. |
| `label` / `group` | The picker UI (grouped checkbox list). |
| `match` | How the type appears in the vector tiles: `{"class": c}` or `{"class": c, "subclass": s}`; an entry may list several alternatives. |
| `specs` | OSM tag specs (`key` or `key=value`) for the backend reviewable filter. |

### The tile schema gotcha: `class` vs `subclass`

The Tuiles en Liberté tiles (OpenMapTiles-style `poi` source-layer) use
`class` sometimes as a **broad group** with the specific OSM value in
`subclass`, sometimes 1:1:

| Tile `class` / `subclass` | OSM tag |
| ------------------------- | ------- |
| `restaurant` / `restaurant` | `amenity=restaurant` (1:1) |
| `clothing_store` / `clothes` | `shop=clothes` |
| `shop` / `jewelry` | `shop=jewelry` |
| `lodging` / `hotel` | `tourism=hotel` |
| `bus` / `bus_stop` | `highway=bus_stop` |
| `library` / `books` | `shop=books` (bookshops group under `library`!) |
| `fuel` / `charging_station` | `amenity=charging_station` |

So display matches must use the **(class, subclass) pair**, not the class
alone. Verify real pairs with the diagnostic script (reads public tiles):

```bash
node react-app/scripts/poi-classes.mjs   # lists class/subclass pairs for Paris + Lyon
```

## Runtime display filtering

No style files are regenerated when the catalog or a user's subset changes —
the filter is composed into the style **before** MapLibre loads it:

1. `react-app/src/poiTypes.ts` fetches the catalog and holds the user's
   enabled id set (account or localStorage).
2. `react-app/src/poiStyle.ts` fetches the style JSON (cached per URL),
   deep-clones it, and for **every layer whose `source-layer` is `poi`**
   replaces its filter with
   `["all", <original layer filter>, <enabled-types condition>]` — the
   style's own constraints (rank, zoom, geometry) keep applying. The
   enabled-types condition is built from the catalog `match` pairs
   (`react-app/src/poiFilter.ts`, which also normalizes the legacy filter
   syntax of the remote styles: `["==", "$type", "Point"]`,
   `["in", "class", "bus", ...]`).
3. `react-app/src/components/MapView.tsx` passes the resulting style object
   to the map. Subset changes rebuild it (debounced 300 ms; MapLibre
   preserves the camera and tiles come from cache).

Note: filters are deliberately **not** applied with `map.setFilter()` at
runtime — mutating symbol layers of an already-loaded style corrupts symbol
placement on overzoomed vector tiles (the tiles' maxzoom is 14, so any
deeper zoom is overzoomed): icons render giant, faded and misplaced.

The picker UI is `react-app/src/components/PoiTypePicker.tsx` (button left of
the basemap style picker; stacked below it on mobile).

## User subset storage

| State | Storage | API |
| ----- | ------- | --- |
| Logged in | `actors.poi_types` column (JSON array of ids, `NULL` = all visible) | `PUT /api/me/poi-types` `{ "types": [...] }` or `{ "types": null }` to reset; read back in `GET /api/me` as `poi_types` |
| Anonymous | `localStorage["pheme-poi-types"]` | — |

Unknown ids are rejected with 400; duplicates are deduped; "everything
enabled" is stored as `NULL`/removed (the default). Saves are debounced
(400 ms) so toggling several boxes doesn't spam the API.

## Backend filter derivation

`Places.DEFAULT_REVIEWABLE_TAGS` = every catalog entry's `specs` +
`NON_POI_SPECS` (`highway`, `place`, `natural=peak`, `natural=saddle`).
There is no override — the catalog is the only filter, so the displayed
and reviewable sets cannot drift apart.

## Deliberately excluded types

Not in the catalog → hidden and not reviewable:

- **Utilities that would mask a nearby commerce on click**: toilets,
  benches, waste baskets, recycling, vending machines.
- **Barriers and minor features**: bollards, gates, lifts, cycle barriers,
  subway/station entrances.
- **Rare/odd classes**: most sport pitches beyond `leisure=pitch`, yoga,
  chess, boxing, etc.
- **Broad categories the old default allowed wholesale** (`craft`,
  `man_made`, most of `emergency`/`healthcare`): add a granular entry
  instead of restoring the broad key.

Notable inclusions that the old exclusions list blocked:
`drinking_water`, `charging_station`, `fuel`, `atm`, `post_box`,
`parcel_locker` — displayed *and* reviewable now, per the alignment goal.

## Adding a type

1. Find its tile `(class, subclass)` pair with `poi-classes.mjs` (or decode
   a tile over a known instance).
2. Add a `poi_type(...)` entry to `POI_TYPES` in `app/places/poi_types.py` with
   the match pair(s) and the OSM `specs`.
3. Restart the backend. The SPA picks the new type up on next load — no
   frontend deploy, no style regeneration. Add a test in
   `tests/test_poi_types.py`.

Caveat: a type only *appears* on styles whose `poi` layers can draw its
class. All current styles draw every class via rank-based layers, except
**Basic** (rank-1 only — minimalist by design).

## API summary

| Endpoint | Auth | Purpose |
| -------- | ---- | ------- |
| `GET /api/poi-types` | public | The catalog (`{types: [{id, label, group, match, specs}]}`). |
| `PUT /api/me/poi-types` | session | Save the visible subset (`{types: [ids] \| null}`). |
| `GET /api/me` | session | Includes `poi_types` (the saved subset or `null`). |

The catalog endpoint is public so the Sailfish client (and any federated
client) can adopt the same list later; the display toggles themselves are
currently webapp-only. Note the backend filter change affects *all*
clients' click candidates, Sailfish included.

## Tests & verification

- `tests/test_poi_types.py` — catalog integrity, derived-filter behavior,
  and the subset API (run with the rest of the suite).
- Filter logic was validated offline against all 8 styles (spec-valid
  composed filters) and 13,868 real tile features from central Paris
  (enabled types pass, excluded types fail, original rank filters still
  apply).

## Possible follow-up

Clicks currently respect the *catalog*, not the user's personal subset: a
type the user hid is still selectable if clicked blindly. Threading the
user's subset into the reverse-geocode/review requests (e.g. a `types`
query param) would make hidden types unclickable too — true what-you-see-
is-what-you-click.
