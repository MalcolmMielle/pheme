"""POI type catalog — the single source of truth for place types.

Every type listed here is, by construction, both **displayed** on the map
and **reviewable** (selectable when clicking): the React SPA draws only
these types (runtime MapLibre filters built from each entry's ``match``)
and the backend's reviewable-places filter is derived from these entries'
``specs`` (``Places.DEFAULT_REVIEWABLE_TAGS``). The two can no longer
drift apart — this replaces the old hand-maintained allow/exclude list.

Each entry:

- ``id`` — stable identifier, stored in the user's account as their
  visible-subset preference (``actors.poi_types``) and used by the SPA.
- ``label`` / ``group`` — the picker UI (grouped checkbox list).
- ``match`` — how the type appears in the Tuiles en Liberté vector tiles
  (OpenMapTiles-style ``poi`` source-layer). The tile ``class`` is
  sometimes a broad group ("shop", "lodging", "bus") with the specific
  OSM value in ``subclass`` ("clothes", "hotel", "bus_stop"), sometimes
  1:1 ("restaurant"). A match is ``{"class": c}`` or
  ``{"class": c, "subclass": s}``; an entry may list several
  alternatives. Verify against real tiles with
  ``react-app/scripts/poi-classes.mjs`` when adding entries.
- ``specs`` — OSM tag specs (``key`` or ``key=value``) for the backend
  reviewable filter.

Types NOT listed here are neither drawn nor reviewable. Deliberately
excluded: utilities that would mask a nearby commerce on click (toilets,
benches, waste baskets, recycling), barriers (bollards, gates), subway
entrances, and rare sport/oddity classes. Broad categories the old
default allowed wholesale (craft, man_made, most of emergency/healthcare)
are intentionally not carried over — add a granular entry instead.

Non-POI reviewable places (roads, localities, peaks/passes) are base-map
features, not POI toggles: they stay reviewable via ``NON_POI_SPECS``
and are never display-filtered.
"""

from typing import Any

#: Reviewable specs for non-POI places — roads (``highway``, which also
#: covers bus stops), localities (``place``) and peaks/passes. Kept exactly
#: as the old default had them; not part of the POI catalog.
NON_POI_SPECS: tuple[str, ...] = (
    "highway",
    "place",
    "natural=peak",
    "natural=saddle",
)


def poi_type(
    id: str,
    label: str,
    group: str,
    match: list[dict[str, str]],
    specs: list[str],
) -> dict[str, Any]:
    """Build one POI type catalog entry — shorthand so the entries in
    ``POI_TYPES`` below stay compact one-liners. See the module docstring
    for what each field means; build ``match`` alternatives with
    ``tile_match``.

    Example::

        poi_type(
            "clothing",
            "Clothes & bags",
            "Shops",
            [tile_match("clothing_store")],
            ["shop=clothes", "shop=bag"],
        )
    """
    return {"id": id, "label": label, "group": group, "match": match, "specs": specs}


def tile_match(tile_class: str, subclass: str | None = None) -> dict[str, str]:
    """Build one tile ``match`` alternative for a catalog entry — how the
    type appears in the vector tiles' ``poi`` source-layer.

    ``{"class": tile_class}`` matches every feature of that tile class;
    pass ``subclass`` when the class is a broad group and the specific OSM
    value lives in the tile's ``subclass`` attribute — e.g.
    ``tile_match("shop", "jewelry")`` for ``shop=jewelry`` or
    ``tile_match("bus", "bus_stop")`` for bus stops. Omit it for 1:1
    classes, e.g. ``tile_match("restaurant")``. Verify real pairs with
    ``react-app/scripts/poi-classes.mjs``.
    """
    m = {"class": tile_class}
    if subclass is not None:
        m["subclass"] = subclass
    return m


POI_TYPES: list[dict[str, Any]] = [
    # ── Food & drink ────────────────────────────────────────────────────
    poi_type(
        "restaurant",
        "Restaurant",
        "Food & drink",
        [tile_match("restaurant")],
        ["amenity=restaurant"],
    ),
    poi_type(
        "cafe",
        "Café",
        "Food & drink",
        [tile_match("cafe"), tile_match("shop", "coffee")],
        ["amenity=cafe", "shop=coffee"],
    ),
    poi_type(
        "bar",
        "Bar & nightclub",
        "Food & drink",
        [tile_match("bar")],
        ["amenity=bar", "amenity=nightclub"],
    ),
    poi_type(
        "pub",
        "Pub & biergarten",
        "Food & drink",
        [tile_match("beer")],
        ["amenity=pub", "amenity=biergarten"],
    ),
    poi_type(
        "fast_food",
        "Fast food",
        "Food & drink",
        [tile_match("fast_food")],
        ["amenity=fast_food", "amenity=food_court"],
    ),
    poi_type(
        "ice_cream",
        "Ice cream",
        "Food & drink",
        [tile_match("ice_cream")],
        ["amenity=ice_cream"],
    ),
    poi_type(
        "bakery", "Bakery", "Food & drink", [tile_match("bakery")], ["shop=bakery"]
    ),
    poi_type(
        "confectionery",
        "Confectionery",
        "Food & drink",
        [tile_match("shop", "confectionery"), tile_match("shop", "chocolate")],
        ["shop=confectionery", "shop=chocolate", "shop=pastry"],
    ),
    poi_type(
        "butcher", "Butcher", "Food & drink", [tile_match("butcher")], ["shop=butcher"]
    ),
    poi_type(
        "groceries",
        "Supermarket & groceries",
        "Food & drink",
        [tile_match("grocery"), tile_match("shop", "mall")],
        [
            "shop=supermarket",
            "shop=greengrocer",
            "shop=deli",
            "shop=department_store",
            "shop=mall",
            "amenity=marketplace",
        ],
    ),
    # ── Shops ───────────────────────────────────────────────────────────
    poi_type(
        "clothing",
        "Clothes & bags",
        "Shops",
        [tile_match("clothing_store")],
        ["shop=clothes", "shop=bag"],
    ),
    poi_type(
        "shoes", "Shoe shop", "Shops", [tile_match("shop", "shoes")], ["shop=shoes"]
    ),
    poi_type(
        "jewelry", "Jewelry", "Shops", [tile_match("shop", "jewelry")], ["shop=jewelry"]
    ),
    poi_type(
        "beauty",
        "Beauty & cosmetics",
        "Shops",
        [
            tile_match("shop", "beauty"),
            tile_match("shop", "cosmetics"),
            tile_match("shop", "perfumery"),
        ],
        ["shop=beauty", "shop=cosmetics", "shop=perfumery"],
    ),
    poi_type(
        "hairdresser",
        "Hairdresser",
        "Shops",
        [tile_match("hairdresser")],
        ["shop=hairdresser"],
    ),
    poi_type(
        "optician",
        "Optician",
        "Shops",
        [tile_match("shop", "optician"), tile_match("shop", "hearing_aids")],
        ["shop=optician", "shop=hearing_aids"],
    ),
    poi_type(
        "books", "Book shop", "Shops", [tile_match("library", "books")], ["shop=books"]
    ),
    poi_type(
        "furniture",
        "Furniture & home",
        "Shops",
        [
            tile_match("shop", "furniture"),
            tile_match("shop", "interior_decoration"),
            tile_match("shop", "bed"),
            tile_match("shop", "carpet"),
            tile_match("shop", "fabric"),
        ],
        [
            "shop=furniture",
            "shop=interior_decoration",
            "shop=bed",
            "shop=carpet",
            "shop=fabric",
        ],
    ),
    poi_type(
        "gifts",
        "Gifts & second-hand",
        "Shops",
        [
            tile_match("shop", "gift"),
            tile_match("shop", "antiques"),
            tile_match("shop", "second_hand"),
            tile_match("shop", "charity"),
        ],
        ["shop=gift", "shop=antiques", "shop=second_hand", "shop=charity"],
    ),
    poi_type(
        "electronics",
        "Electronics & media",
        "Shops",
        [
            tile_match("shop", "electronics"),
            tile_match("shop", "computer"),
            tile_match("shop", "mobile_phone"),
            tile_match("shop", "hifi"),
            tile_match("shop", "photo"),
            tile_match("shop", "camera"),
            tile_match("shop", "video"),
            tile_match("shop", "video_games"),
        ],
        [
            "shop=electronics",
            "shop=computer",
            "shop=mobile_phone",
            "shop=hifi",
            "shop=photo",
            "shop=camera",
            "shop=video",
            "shop=video_games",
        ],
    ),
    poi_type(
        "sports_shop",
        "Sports & outdoor shop",
        "Shops",
        [tile_match("shop", "sports"), tile_match("shop", "outdoor")],
        ["shop=sports", "shop=outdoor"],
    ),
    poi_type(
        "bicycle_shop",
        "Bicycle shop",
        "Shops",
        [tile_match("bicycle")],
        ["shop=bicycle"],
    ),
    poi_type(
        "cars",
        "Cars & motorcycles",
        "Shops",
        [tile_match("car"), tile_match("shop", "motorcycle")],
        ["shop=car", "shop=car_repair", "shop=car_parts", "shop=motorcycle"],
    ),
    poi_type(
        "hardware",
        "Hardware & garden centre",
        "Shops",
        [
            tile_match("shop", "hardware"),
            tile_match("shop", "doityourself"),
            tile_match("shop", "paint"),
            tile_match("shop", "locksmith"),
            tile_match("shop", "garden_centre"),
        ],
        [
            "shop=hardware",
            "shop=doityourself",
            "shop=paint",
            "shop=locksmith",
            "shop=garden_centre",
        ],
    ),
    poi_type(
        "convenience",
        "Convenience, kiosk & tobacco",
        "Shops",
        [
            tile_match("shop", "convenience"),
            tile_match("shop", "general"),
            tile_match("shop", "kiosk"),
            tile_match("shop", "newsagent"),
            tile_match("shop", "tobacco"),
        ],
        [
            "shop=convenience",
            "shop=general",
            "shop=kiosk",
            "shop=newsagent",
            "shop=tobacco",
        ],
    ),
    poi_type(
        "music_shop",
        "Music & instruments",
        "Shops",
        [tile_match("music")],
        ["shop=music", "shop=musical_instrument"],
    ),
    poi_type(
        "laundry",
        "Laundry & dry cleaning",
        "Shops",
        [tile_match("laundry")],
        ["shop=laundry", "shop=dry_cleaning"],
    ),
    poi_type(
        "wine_spirits",
        "Wine & spirits",
        "Shops",
        [tile_match("alcohol_shop")],
        ["shop=alcohol", "shop=wine", "shop=beverages"],
    ),
    # ── Health ──────────────────────────────────────────────────────────
    poi_type(
        "pharmacy",
        "Pharmacy",
        "Health",
        [tile_match("pharmacy"), tile_match("shop", "chemist")],
        ["amenity=pharmacy", "shop=chemist"],
    ),
    poi_type(
        "hospital",
        "Hospital & clinic",
        "Health",
        [tile_match("hospital")],
        [
            "amenity=hospital",
            "amenity=clinic",
            "healthcare=hospital",
            "healthcare=centre",
        ],
    ),
    poi_type(
        "doctors", "Doctors", "Health", [tile_match("doctors")], ["amenity=doctors"]
    ),
    poi_type(
        "dentist", "Dentist", "Health", [tile_match("dentist")], ["amenity=dentist"]
    ),
    poi_type(
        "veterinary",
        "Veterinary",
        "Health",
        [tile_match("veterinary")],
        ["amenity=veterinary"],
    ),
    # ── Education ───────────────────────────────────────────────────────
    poi_type(
        "school",
        "School & kindergarten",
        "Education",
        [tile_match("school")],
        ["amenity=school", "amenity=kindergarten"],
    ),
    poi_type(
        "college",
        "College & university",
        "Education",
        [tile_match("college")],
        ["amenity=college", "amenity=university"],
    ),
    poi_type(
        "library",
        "Libraries",
        "Education",
        [tile_match("library", "library"), tile_match("library", "toy_library")],
        ["amenity=library", "amenity=toy_library"],
    ),
    # ── Tourism & sights ────────────────────────────────────────────────
    poi_type(
        "lodging",
        "Hotels & lodging",
        "Tourism & sights",
        [tile_match("lodging")],
        [
            "tourism=hotel",
            "tourism=hostel",
            "tourism=guest_house",
            "tourism=motel",
            "tourism=apartment",
            "tourism=chalet",
        ],
    ),
    poi_type(
        "museum",
        "Museum",
        "Tourism & sights",
        [tile_match("museum")],
        ["tourism=museum"],
    ),
    poi_type(
        "art",
        "Art & galleries",
        "Tourism & sights",
        [tile_match("art_gallery")],
        ["tourism=artwork", "tourism=gallery", "amenity=arts_centre"],
    ),
    poi_type(
        "attraction",
        "Attractions & viewpoints",
        "Tourism & sights",
        [tile_match("attraction")],
        ["tourism=attraction", "tourism=viewpoint"],
    ),
    poi_type(
        "monument",
        "Monuments & memorials",
        "Tourism & sights",
        [tile_match("monument")],
        [
            "historic=monument",
            "historic=memorial",
            "historic=wayside_cross",
            "historic=archaeological_site",
        ],
    ),
    poi_type(
        "castle",
        "Castles & ruins",
        "Tourism & sights",
        [tile_match("castle")],
        ["historic=castle", "historic=ruins"],
    ),
    poi_type(
        "worship",
        "Places of worship",
        "Tourism & sights",
        [tile_match("place_of_worship")],
        ["amenity=place_of_worship"],
    ),
    poi_type(
        "information",
        "Tourist information",
        "Tourism & sights",
        [tile_match("information")],
        ["tourism=information"],
    ),
    poi_type(
        "picnic",
        "Picnic site",
        "Tourism & sights",
        [tile_match("picnic_site")],
        ["tourism=picnic_site"],
    ),
    poi_type(
        "theatre",
        "Theatre",
        "Tourism & sights",
        [tile_match("theatre")],
        ["amenity=theatre"],
    ),
    poi_type(
        "cinema",
        "Cinema",
        "Tourism & sights",
        [tile_match("cinema")],
        ["amenity=cinema"],
    ),
    # ── Leisure & sport ─────────────────────────────────────────────────
    poi_type("park", "Park", "Leisure & sport", [tile_match("park")], ["leisure=park"]),
    poi_type(
        "garden",
        "Garden",
        "Leisure & sport",
        [tile_match("garden")],
        ["leisure=garden"],
    ),
    poi_type(
        "playground",
        "Playground",
        "Leisure & sport",
        [tile_match("playground")],
        ["leisure=playground"],
    ),
    poi_type(
        "pitch",
        "Sports pitch",
        "Leisure & sport",
        [tile_match("pitch")],
        ["leisure=pitch"],
    ),
    poi_type(
        "sports_centre",
        "Sports centre",
        "Leisure & sport",
        [tile_match("sports_centre")],
        ["leisure=sports_centre"],
    ),
    poi_type(
        "swimming_pool",
        "Swimming pool",
        "Leisure & sport",
        [tile_match("swimming_pool")],
        ["leisure=swimming_pool"],
    ),
    poi_type(
        "golf",
        "Golf course",
        "Leisure & sport",
        [tile_match("golf")],
        ["leisure=golf_course"],
    ),
    poi_type(
        "dog_park",
        "Dog park",
        "Leisure & sport",
        [tile_match("dog_park")],
        ["leisure=dog_park"],
    ),
    poi_type(
        "marina",
        "Marina & harbor",
        "Leisure & sport",
        [tile_match("harbor")],
        ["leisure=marina"],
    ),
    poi_type(
        "escape_game",
        "Escape game",
        "Leisure & sport",
        [tile_match("escape_game")],
        ["amenity=escape_game"],
    ),
    # ── Services ────────────────────────────────────────────────────────
    poi_type(
        "office",
        "Offices & travel agencies",
        "Services",
        [tile_match("office"), tile_match("shop", "travel_agency")],
        ["office", "shop=travel_agency"],
    ),
    poi_type("bank", "Bank", "Services", [tile_match("bank")], ["amenity=bank"]),
    poi_type("atm", "ATM", "Services", [tile_match("atm")], ["amenity=atm"]),
    poi_type(
        "post",
        "Post & parcel lockers",
        "Services",
        [tile_match("post")],
        ["amenity=post_office", "amenity=post_box", "amenity=parcel_locker"],
    ),
    poi_type(
        "town_hall",
        "Town hall & civic buildings",
        "Services",
        [tile_match("town_hall")],
        [
            "amenity=townhall",
            "amenity=courthouse",
            "amenity=community_centre",
            "amenity=public_building",
        ],
    ),
    poi_type(
        "police", "Police", "Services", [tile_match("police")], ["amenity=police"]
    ),
    poi_type(
        "fire_station",
        "Fire station",
        "Services",
        [tile_match("fire_station")],
        ["amenity=fire_station"],
    ),
    poi_type(
        "shelter", "Shelter", "Services", [tile_match("shelter")], ["amenity=shelter"]
    ),
    poi_type(
        "drinking_water",
        "Drinking water",
        "Services",
        [tile_match("drinking_water")],
        ["amenity=drinking_water"],
    ),
    # ── Transport & parking ─────────────────────────────────────────────
    poi_type(
        "bus",
        "Bus stop",
        "Transport & parking",
        [tile_match("bus")],
        ["highway=bus_stop"],
    ),
    poi_type(
        "rail",
        "Train, tram & subway",
        "Transport & parking",
        [tile_match("railway")],
        ["railway=station", "railway=halt", "railway=tram_stop"],
    ),
    poi_type(
        "airport",
        "Airport",
        "Transport & parking",
        [tile_match("airport")],
        ["aeroway=aerodrome"],
    ),
    poi_type(
        "ferry",
        "Ferry terminal",
        "Transport & parking",
        [tile_match("ferry_terminal")],
        ["amenity=ferry_terminal"],
    ),
    poi_type(
        "parking",
        "Parking",
        "Transport & parking",
        [tile_match("parking")],
        ["amenity=parking"],
    ),
    poi_type(
        "motorcycle_parking",
        "Motorcycle parking",
        "Transport & parking",
        [tile_match("motorcycle_parking")],
        ["amenity=motorcycle_parking"],
    ),
    poi_type(
        "bicycle_parking",
        "Bike parking",
        "Transport & parking",
        [tile_match("bicycle_parking")],
        ["amenity=bicycle_parking"],
    ),
    poi_type(
        "bicycle_rental",
        "Bike rental",
        "Transport & parking",
        [tile_match("bicycle_rental")],
        ["amenity=bicycle_rental"],
    ),
    poi_type(
        "fuel",
        "Fuel",
        "Transport & parking",
        [tile_match("fuel", "fuel")],
        ["amenity=fuel"],
    ),
    poi_type(
        "charging",
        "Charging station",
        "Transport & parking",
        [tile_match("fuel", "charging_station")],
        ["amenity=charging_station"],
    ),
]

#: All catalog ids — validation for the user-subset API.
POI_TYPE_IDS: frozenset[str] = frozenset(t["id"] for t in POI_TYPES)


def reviewable_specs() -> list[str]:
    """The backend reviewable filter derived from the catalog: every
    entry's OSM specs plus the non-POI specs (roads, localities, peaks)."""
    return [s for t in POI_TYPES for s in t["specs"]] + list(NON_POI_SPECS)


#: The reviewable filter — derived from the catalog so the reviewable set
#: and the displayed set are the same by construction. No override: the
#: catalog is the only filter. Exposed as Places.DEFAULT_REVIEWABLE_TAGS.
DEFAULT_REVIEWABLE_TAGS: str = ",".join(reviewable_specs())
