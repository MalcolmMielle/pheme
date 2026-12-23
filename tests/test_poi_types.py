"""Tests for the POI type catalog (app.places.poi_types) and the user's
visible-subset API (GET /api/poi-types, PUT /api/me/poi-types)."""

import unittest

from app.places.places import Places
from app.places.poi_types import (
    DEFAULT_REVIEWABLE_TAGS,
    NON_POI_SPECS,
    POI_TYPE_IDS,
    POI_TYPES,
    reviewable_specs,
)
from tests.base import AsyncTestCase, get_csrf_token


class TestCatalogIntegrity(unittest.TestCase):
    """The catalog is the single source of truth — its shape must stay
    valid for both the backend filter and the SPA's display filters."""

    def test_ids_unique_and_nonempty(self):
        ids = [t["id"] for t in POI_TYPES]
        assert len(ids) == len(set(ids)), "duplicate catalog ids"
        assert all(ids), "empty id"
        assert POI_TYPE_IDS == frozenset(ids)

    def test_entry_shape(self):
        for t in POI_TYPES:
            assert t["label"] and t["group"], t["id"]
            assert t["specs"], f"{t['id']}: no OSM specs"
            assert t["match"], f"{t['id']}: no tile match"
            for m in t["match"]:
                assert set(m) <= {"class", "subclass"}, f"{t['id']}: bad match {m}"
                assert m["class"], f"{t['id']}: match without class"
            for s in t["specs"]:
                # Spec syntax: key or key=value.
                key, _, value = s.partition("=")
                assert key and "!" not in s, f"{t['id']}: bad spec {s!r}"

    def test_default_filter_derived_from_catalog(self):
        specs = reviewable_specs()
        for t in POI_TYPES:
            for s in t["specs"]:
                assert s in specs
        for s in NON_POI_SPECS:
            assert s in specs
        assert DEFAULT_REVIEWABLE_TAGS == ",".join(specs)


class TestCatalogDefaultFilter(unittest.TestCase):
    """The default reviewable filter is exactly the catalog + non-POI
    specs — displayed and reviewable sets match."""

    def setUp(self):
        self.p = Places(decimals=4)

    def test_catalog_types_are_reviewable(self):
        cases = [
            ({"amenity": "restaurant"}, "amenity"),
            ({"amenity": "cafe"}, "amenity"),
            ({"shop": "clothes"}, "shop"),
            ({"shop": "supermarket"}, "shop"),
            ({"shop": "books"}, "shop"),
            ({"office": "company"}, "office"),
            ({"tourism": "hotel"}, "tourism"),
            ({"leisure": "park"}, "leisure"),
            ({"historic": "monument"}, "historic"),
            ({"amenity": "drinking_water"}, "amenity"),
            ({"amenity": "charging_station"}, "amenity"),
            ({"amenity": "bicycle_parking"}, "amenity"),
            ({"railway": "station"}, "railway"),
            ({"aeroway": "aerodrome"}, "aeroway"),
            ({"amenity": "townhall"}, "amenity"),
            ({"healthcare": "centre"}, "healthcare"),
        ]
        for tags, expected_key in cases:
            assert self.p._reviewable_match(tags) == expected_key, tags

    def test_non_pool_types_are_reviewable(self):
        # Roads, localities, peaks/passes stay reviewable (NON_POI_SPECS).
        assert self.p._reviewable_match({"highway": "residential"}) == "highway"
        assert self.p._reviewable_match({"highway": "bus_stop"}) == "highway"
        assert self.p._reviewable_match({"place": "town"}) == "place"
        assert self.p._reviewable_match({"natural": "peak"}) == "natural"
        assert self.p._reviewable_match({"natural": "saddle"}) == "natural"

    def test_uncatalogued_types_are_not_reviewable(self):
        # Utilities (masking), barriers, and broad categories the catalog
        # deliberately does not carry over.
        for tags in (
            {"amenity": "toilets"},
            {"amenity": "bench"},
            {"amenity": "waste_basket"},
            {"amenity": "recycling"},
            {"amenity": "vending_machine"},
            {"barrier": "bollard"},
            {"railway": "subway_entrance"},
            {"shop": "erotic"},
            {"craft": "brewery"},
            {"man_made": "tower"},
            {"natural": "tree"},
        ):
            assert self.p._reviewable_match(tags) is None, tags


class TestPoiTypesApi(AsyncTestCase):
    """GET /api/poi-types (public) and PUT /api/me/poi-types (account)."""

    async def test_catalog_is_public(self):
        resp = await self.client.get("/api/poi-types")
        assert resp.status_code == 200
        types = resp.json()["types"]
        assert len(types) == len(POI_TYPES)
        first = types[0]
        assert {"id", "label", "group", "match", "specs"} <= set(first)

    async def test_update_requires_login(self):
        # CSRF first: the middleware rejects unsafe requests without a
        # token before the auth check runs — with a token but no session,
        # the endpoint itself answers 401.
        await get_csrf_token(self.client, "/login")
        resp = await self.client.put(
            "/api/me/poi-types",
            json={"types": ["restaurant"]},
            # The SPA sends Accept: application/json — without it the
            # login-required handler answers a 303 redirect instead of 401.
            headers={"Accept": "application/json"},
        )
        assert resp.status_code == 401

    async def test_save_and_read_back_subset(self):
        await self.register_user()
        resp = await self.client.put(
            "/api/me/poi-types", json={"types": ["restaurant", "cafe"]}
        )
        assert resp.status_code == 200
        assert resp.json()["poi_types"] == ["restaurant", "cafe"]
        me = await self.client.get("/api/me")
        assert me.status_code == 200
        assert me.json()["poi_types"] == ["restaurant", "cafe"]

    async def test_unknown_ids_rejected(self):
        await self.register_user()
        resp = await self.client.put(
            "/api/me/poi-types", json={"types": ["restaurant", "bogus"]}
        )
        assert resp.status_code == 400
        # The failed update must not have clobbered the stored preference.
        me = await self.client.get("/api/me")
        assert me.json()["poi_types"] is None

    async def test_duplicates_deduped(self):
        await self.register_user()
        resp = await self.client.put(
            "/api/me/poi-types", json={"types": ["cafe", "cafe", "park"]}
        )
        assert resp.status_code == 200
        assert resp.json()["poi_types"] == ["cafe", "park"]

    async def test_null_resets_to_all_visible(self):
        await self.register_user()
        await self.client.put("/api/me/poi-types", json={"types": ["cafe"]})
        resp = await self.client.put("/api/me/poi-types", json={"types": None})
        assert resp.status_code == 200
        assert resp.json()["poi_types"] is None
        me = await self.client.get("/api/me")
        assert me.json()["poi_types"] is None

    async def test_default_me_has_no_subset(self):
        await self.register_user()
        me = await self.client.get("/api/me")
        assert me.status_code == 200
        assert me.json()["poi_types"] is None
