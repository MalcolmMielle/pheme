"""Tests for ActivityPub endpoints (WebFinger, Actor, Outbox, etc.)."""

import json
import unittest
from unittest.mock import AsyncMock, patch

from app.activitypub.actor import build_follow_activity
from app.activitypub.signing import generate_keypair, sign_request
from app.config import config
from app.db import (
    accept_follow,
    create_actor,
    follow_actor,
    get_actor_by_username,
    get_followers,
)
from app.reviews import reviews
from app.routes.activitypub.helpers import build_create_activity
from tests.base import AsyncTestCase, get_csrf_token


class TestWebFinger(AsyncTestCase):
    async def test_webfinger_valid(self):
        # Bootstrap an actor first
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.get(
            "/.well-known/webfinger",
            params={"resource": "acct:alice@testserver"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["subject"] == "acct:alice@testserver"
        assert data["links"][0]["href"] == "http://testserver/actor/alice"

    async def test_webfinger_unknown_user(self):
        resp = await self.client.get(
            "/.well-known/webfinger",
            params={"resource": "acct:nobody@testserver"},
        )
        assert resp.status_code == 404

    async def test_webfinger_rejects_non_acct(self):
        resp = await self.client.get(
            "/.well-known/webfinger",
            params={"resource": "https://example.com"},
        )
        assert resp.status_code == 400


class TestActor(AsyncTestCase):
    async def test_get_actor(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.get(
            "/actor/alice",
            headers={"Accept": "application/activity+json"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "application/activity+json"
        data = resp.json()
        assert data["type"] == "Person"
        assert data["preferredUsername"] == "alice"
        assert data["name"] == "Alice"
        assert "publicKey" in data
        assert data["publicKey"]["publicKeyPem"]

    async def test_get_actor_not_found(self):
        resp = await self.client.get("/actor/nobody")
        assert resp.status_code == 404


class TestOutbox(AsyncTestCase):
    async def test_outbox_empty(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.get("/actor/alice/outbox")
        assert resp.status_code == 200
        data = resp.json()
        assert data["type"] == "OrderedCollection"
        assert data["totalItems"] == 0
        assert data["orderedItems"] == []

    async def test_outbox_contains_reviews(self):
        # Register and log in
        csrf = await get_csrf_token(self.client, "/register")
        await self.client.post(
            "/register",
            data={
                "username": "alice",
                "display_name": "Alice",
                "password": "pw123456",
                "csrf_token": csrf,
            },
            follow_redirects=False,
        )
        # Already logged in after register, so login is a no-op but let's
        # verify the session is active by getting CSRF from the register page
        csrf = await get_csrf_token(self.client, "/register")
        await self.client.post(
            "/api/reviews",
            data={
                "content": "Great place",
                "rating": "5",
                "latitude": "37.7749",
                "longitude": "-122.4194",
                "place_name": "Test Place",
                "csrf_token": csrf,
            },
        )
        # Check outbox
        resp = await self.client.get("/actor/alice/outbox")
        assert resp.status_code == 200
        data = resp.json()
        assert data["totalItems"] == 1
        item = data["orderedItems"][0]
        assert item["type"] == "Create"
        assert item["object"]["type"] == "Note"
        assert item["object"]["content"] == "Great place"
        assert item["object"]["rating"] == 5
        assert item["object"]["latitude"] == 37.7749


class TestFollowersFollowing(AsyncTestCase):
    async def test_empty_followers(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.get("/actor/alice/followers")
        assert resp.status_code == 200
        data = resp.json()
        assert data["totalItems"] == 0

    async def test_empty_following(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.get("/actor/alice/following")
        assert resp.status_code == 200
        data = resp.json()
        assert data["totalItems"] == 0


class TestFetchGuard(unittest.IsolatedAsyncioTestCase):
    """SSRF guard — server-side fetches must refuse dangerous targets."""

    async def test_rejects_non_http_schemes(self):
        from app.activitypub.fetchguard import check_fetch_url

        assert await check_fetch_url("file:///etc/passwd") is not None
        assert await check_fetch_url("ftp://example.com/x") is not None

    async def test_rejects_metadata_and_unspecified_addresses(self):
        from app.activitypub.fetchguard import check_fetch_url

        assert (
            await check_fetch_url("http://169.254.169.254/latest/meta-data") is not None
        )
        assert await check_fetch_url("http://0.0.0.0/") is not None
        assert await check_fetch_url("http://[::]/") is not None
        assert await check_fetch_url("http://[fe80::1]/") is not None

    async def test_public_host_requires_https(self):
        from app.activitypub.fetchguard import check_fetch_url

        assert await check_fetch_url("http://8.8.8.8/x") is not None
        assert await check_fetch_url("https://8.8.8.8/x") is None

    async def test_loopback_and_private_allowed_over_http(self):
        # Local dev federation (e.g. a second instance on localhost:8001)
        # has no TLS certificate.
        from app.activitypub.fetchguard import check_fetch_url

        assert await check_fetch_url("http://127.0.0.1:8001/actor/bob") is None
        assert await check_fetch_url("http://[::1]:8001/actor/bob") is None
        assert await check_fetch_url("http://localhost:8001/actor/bob") is None
        assert await check_fetch_url("http://192.168.1.10:8001/inbox") is None


class TestInbox(AsyncTestCase):
    async def test_inbox_rejects_unsigned(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        resp = await self.client.post(
            "/actor/alice/inbox",
            content=json.dumps({"type": "Create", "actor": "https://remote/actor/bob"}),
            headers={"Content-Type": "application/activity+json"},
        )
        # Should be rejected (401) due to missing/invalid signature
        assert resp.status_code == 401

    async def test_shared_inbox_no_actors(self):
        resp = await self.client.post(
            "/inbox",
            content="{}",
            headers={"Content-Type": "application/activity+json"},
        )
        assert resp.status_code == 404

    async def test_follow_response_accept_has_context(self):
        """The Accept returned (and delivered) for an inbound Follow must
        carry a top-level @context — Pixelfed's validator rejects Accept
        activities without one, which left follows pending on their side."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        _, priv = await self._make_remote_bob()
        follow = {
            "@context": "https://www.w3.org/ns/activitystreams",
            "id": "https://remote.example/actor/bob/follow/1",
            "type": "Follow",
            "actor": "https://remote.example/actor/bob",
            "object": "http://testserver/actor/alice",
        }
        body = json.dumps(follow).encode()
        signed = sign_request(
            method="POST",
            url="http://testserver/actor/alice/inbox",
            body=body,
            key_id="https://remote.example/actor/bob#main-key",
            private_key_pem=priv,
        )
        resp = await self.client.post(
            "/actor/alice/inbox",
            content=body,
            headers={
                "Content-Type": "application/activity+json",
                "Host": "testserver",
                "Date": signed["Date"],
                "Digest": signed["Digest"],
                "Signature": signed["Signature"],
            },
        )
        assert resp.status_code == 200
        accept = resp.json()
        assert accept["type"] == "Accept"
        assert accept["@context"] == "https://www.w3.org/ns/activitystreams"
        assert accept["object"]["id"] == follow["id"]

    async def test_undo_follow_removes_follower(self):
        """A signed Undo{Follow} must drop the sender from the target's followers."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        alice = await get_actor_by_username("alice")
        assert alice is not None

        # Remote actor bob with a real keypair, so the inbox can verify him.
        priv, pub = generate_keypair()
        bob = await create_actor(
            username="bob",
            display_name="Bob",
            summary="",
            private_key_pem=priv,
            public_key_pem=pub,
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
        )
        assert bob is not None
        await follow_actor(bob["id"], alice["actor_uri"])
        await accept_follow(bob["id"], alice["actor_uri"])
        assert await get_followers(alice["id"]) == ["https://remote.example/actor/bob"]

        undo = {
            "id": "https://remote.example/actor/bob/undo/1",
            "type": "Undo",
            "actor": "https://remote.example/actor/bob",
            "object": {
                "id": "https://remote.example/actor/bob/follow/alice",
                "type": "Follow",
                "actor": "https://remote.example/actor/bob",
                "object": {"id": alice["actor_uri"], "type": "Person"},
            },
        }
        body = json.dumps(undo).encode()
        signed = sign_request(
            method="POST",
            url="http://testserver/actor/alice/inbox",
            body=body,
            key_id="https://remote.example/actor/bob#main-key",
            private_key_pem=priv,
        )
        resp = await self.client.post(
            "/actor/alice/inbox",
            content=body,
            headers={
                "Content-Type": "application/activity+json",
                "Host": "testserver",
                "Date": signed["Date"],
                "Digest": signed["Digest"],
                "Signature": signed["Signature"],
            },
        )
        assert resp.status_code == 200
        assert await get_followers(alice["id"]) == []

    async def _make_remote_bob(self):
        """A remote actor with a real keypair, so the inbox can verify him."""
        priv, pub = generate_keypair()
        bob = await create_actor(
            username="bob",
            display_name="Bob",
            summary="",
            private_key_pem=priv,
            public_key_pem=pub,
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
            is_local=False,
        )
        return bob, priv

    async def _post_signed(
        self,
        priv: str,
        activity: dict,
        key_id: str = "https://remote.example/actor/bob#main-key",
        sign_content_type: bool = True,
    ):
        """Bootstrap alice and POST a signed activity (default: remote bob's key).

        By default the signature also covers ``content-type``, like Pixelfed
        and other real servers sign; pass ``sign_content_type=False`` for the
        Mastodon-style 4-header signature."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        body = json.dumps(activity).encode()
        signed = sign_request(
            method="POST",
            url="http://testserver/actor/alice/inbox",
            body=body,
            key_id=key_id,
            private_key_pem=priv,
            content_type=("application/activity+json" if sign_content_type else None),
        )
        return await self.client.post(
            "/actor/alice/inbox",
            content=body,
            headers={
                "Content-Type": "application/activity+json",
                "Host": "testserver",
                "Date": signed["Date"],
                "Digest": signed["Digest"],
                "Signature": signed["Signature"],
            },
        )

    async def _post_signed_create(self, priv: str, note: dict):
        activity = {
            "id": "https://remote.example/actor/bob/create/1",
            "type": "Create",
            "actor": "https://remote.example/actor/bob",
            "object": note,
        }
        return await self._post_signed(priv, activity)

    async def test_create_stores_federated_review(self):

        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://remote.example/actor/bob/review/1",
            "type": "Note",
            "content": "Loved it",
            "rating": 5,
            "latitude": 37.7,
            "longitude": -122.4,
            "published": "2026-10-01T12:00:00Z",
        }
        resp = await self._post_signed_create(priv, note)
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"
        assert await reviews.exists(note["id"])
        # A note with an explicit rating is stored as rated, no attachments.
        review = await reviews.by_ap_id(note["id"])
        assert review is not None
        d = review.to_dict()
        assert d["has_rating"] is True
        assert d["attachments"] == []

    async def test_create_rejects_invalid_rating(self):
        """A federated rating outside 1-5 must be rejected with 400, not
        silently dropped by the DB CHECK while reporting "created"."""

        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://remote.example/actor/bob/review/bad",
            "type": "Note",
            "content": "x",
            "rating": 99,
            "latitude": 37.7,
            "longitude": -122.4,
        }
        resp = await self._post_signed_create(priv, note)
        assert resp.status_code == 400
        assert not await reviews.exists(note["id"])

    async def test_create_accepts_standard_location_place(self):
        """A Note with only the ActivityStreams-standard ``location`` Place
        (no top-level latitude/longitude) is still a review — coordinates and
        place name come from the Place."""
        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://remote.example/actor/bob/review/loc",
            "type": "Note",
            "content": "Nice view",
            "rating": 4,
            "location": {
                "type": "Place",
                "latitude": 40.7,
                "longitude": -74.0,
                "name": "NYC Cafe",
            },
            "published": "2026-10-01T12:00:00Z",
        }
        resp = await self._post_signed_create(priv, note)
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"
        review = await reviews.by_ap_id(note["id"])
        assert review is not None
        assert review["latitude"] == 40.7
        assert review["longitude"] == -74.0
        assert review["place_name"] == "NYC Cafe"

    async def test_create_accepts_pixelfed_string_coordinates(self):
        """Pixelfed serialises a located post's coordinates as *strings* inside
        the location Place ("latitude": "37.453830") — the Create must still be
        stored as a review at those coordinates, with the Place's name and the
        default rating (Pixelfed posts carry no rating)."""
        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://pixelfed.example/p/dansup/75783646421848064",
            "type": "Note",
            "summary": None,
            "content": "Menlo Park, aka Pixelfed Park",
            "location": {
                "type": "Place",
                "name": "Menlo Park",
                "longitude": "-122.182190",
                "latitude": "37.453830",
                "country": "USA",
            },
            "attachment": [
                {
                    "type": "Image",
                    "mediaType": "image/jpeg",
                    "url": "https://pixelfed.example/media/abc.jpg",
                    "name": "photo",
                }
            ],
        }
        resp = await self._post_signed_create(priv, note)
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"
        review = await reviews.by_ap_id(note["id"])
        assert review is not None
        assert review["latitude"] == 37.45383
        assert review["longitude"] == -122.18219
        assert review["place_name"] == "Menlo Park"
        # No rating in the source post: placeholder 3 stored, but flagged unrated.
        assert review["rating"] == 3
        assert review["has_rating"] == 0
        d = review.to_dict()
        assert d["has_rating"] is False
        assert d["attachments"] == [
            {
                "type": "Image",
                "mediaType": "image/jpeg",
                "url": "https://pixelfed.example/media/abc.jpg",
                "name": "photo",
            }
        ]

    async def test_create_keeps_note_coordinates_and_dedupes_raw_bucket(self):
        """A federated post is stored at its own coordinates — the named
        place's canonical point (e.g. a city centroid must not move to a
        nearby street address) — and the one-review-per-place check runs on
        that same raw bucket, not on a POI-snapped one."""
        from app.places.places import places as places_singleton

        _, priv = await self._make_remote_bob()
        poi = {"lat": 46.53008, "lon": 6.58006, "name": "1 Rue du Bugnon"}
        note = {
            "id": "https://pixelfed.example/p/alice/1",
            "type": "Note",
            "content": "Renens!",
            "location": {
                "type": "Place",
                "name": "Renens",
                "latitude": "46.53",
                "longitude": "6.58",
            },
        }
        with patch.object(
            places_singleton, "nearest_poi", new=AsyncMock(return_value=poi)
        ):
            resp = await self._post_signed_create(priv, note)
            assert resp.status_code == 200
            assert resp.json()["status"] == "created"
            review = await reviews.by_ap_id(note["id"])
            assert review is not None
            # Stored at the note's own coordinates, not the POI's.
            assert (review["latitude"], review["longitude"]) == (46.53, 6.58)
            assert review["place_name"] == "Renens"

            # A second post from the same actor at the same place (different
            # ap_id) is a duplicate — checked in the raw bucket.
            note2 = {**note, "id": "https://pixelfed.example/p/alice/2"}
            resp2 = await self._post_signed_create(priv, note2)
            assert resp2.json()["status"] == "duplicate"

    async def test_create_snaps_named_location_to_osm_point(self):
        """A federated post whose location name resolves (via Nominatim) to a
        nearby canonical OSM place is stored at the OSM point, not the
        sender's own gazetteer coordinates — so a Pixelfed "Renens" post lands
        on the same town the map search shows."""
        from app.places.places import places as places_singleton

        _, priv = await self._make_remote_bob()
        town = (46.5349093, 6.5928442)  # OSM town node for "Renens"
        note = {
            "id": "https://pixelfed.example/p/alice/9",
            "type": "Note",
            "content": "Renens!",
            "location": {
                "type": "Place",
                "name": "Renens",
                "latitude": "46.53989",
                "longitude": "6.5881",
            },
        }
        with patch.object(
            places_singleton, "resolve_named_location", new=AsyncMock(return_value=town)
        ):
            resp = await self._post_signed_create(priv, note)
        assert resp.json()["status"] == "created"
        review = await reviews.by_ap_id(note["id"])
        assert review is not None
        assert (review["latitude"], review["longitude"]) == town
        assert review["place_name"] == "Renens"

    async def test_create_same_bucket_different_place_name_not_duplicate(self):
        """Federated dedupe is bucket + name: same coordinates with a
        different location name are a different place (stored), while the
        same name in the same bucket is a duplicate."""
        _, priv = await self._make_remote_bob()

        def note(ap_id: str, place: str) -> dict:
            return {
                "id": ap_id,
                "type": "Note",
                "content": "post",
                "rating": 4,
                "location": {
                    "type": "Place",
                    "name": place,
                    "latitude": "46.53",
                    "longitude": "6.58",
                },
            }

        resp = await self._post_signed_create(
            priv, note("https://r.example/1", "Renens")
        )
        assert resp.json()["status"] == "created"
        # Same bucket, different place name → different place, stored.
        resp = await self._post_signed_create(
            priv, note("https://r.example/2", "Other Spot")
        )
        assert resp.json()["status"] == "created"
        # Same bucket, same name → duplicate.
        resp = await self._post_signed_create(
            priv, note("https://r.example/3", "Renens")
        )
        assert resp.json()["status"] == "duplicate"
        assert await reviews.exists("https://r.example/1")
        assert await reviews.exists("https://r.example/2")
        assert not await reviews.exists("https://r.example/3")

    async def test_create_rejects_note_without_location(self):
        """A Note with no coordinates at all (e.g. a plain Mastodon post) is
        not a review — rejected, never stored at (0, 0)."""
        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://remote.example/actor/bob/review/noloc",
            "type": "Note",
            "content": "just a toot",
            "rating": 3,
        }
        resp = await self._post_signed_create(priv, note)
        assert resp.status_code == 400
        assert resp.json()["reason"] == "no location"
        assert not await reviews.exists(note["id"])

    async def test_update_accepts_standard_location_place(self):
        """An Update whose Note only has the standard ``location`` Place moves
        the stored review to those coordinates."""
        _, priv = await self._make_remote_bob()
        ap_id = "https://remote.example/actor/bob/review/upd-loc"
        resp = await self._post_signed_create(priv, self._make_note(ap_id, "ok", 3))
        assert resp.status_code == 200
        update = {
            "id": "https://remote.example/actor/bob/update/loc",
            "type": "Update",
            "actor": "https://remote.example/actor/bob",
            "object": {
                "id": ap_id,
                "type": "Note",
                "content": "moved",
                "rating": 2,
                "location": {"type": "Place", "latitude": 51.5, "longitude": -0.12},
            },
        }
        resp = await self._post_signed(priv, update)
        assert resp.status_code == 200
        assert resp.json()["status"] == "updated"
        review = await reviews.by_ap_id(ap_id)
        assert review is not None
        assert review["latitude"] == 51.5
        assert review["longitude"] == -0.12

    async def _post_signed_as_public_host(
        self,
        priv: str,
        activity: dict,
        forwarded_host: str | None,
        sign_url: str = "https://public.example/actor/alice/inbox",
    ):
        """POST a signed activity to alice's inbox, signed with the host in
        ``sign_url`` but sent with Host ``127.0.0.1:8000`` — simulating a
        reverse proxy that rewrote the Host header. ``forwarded_host`` is
        sent as X-Forwarded-Host (None to omit it)."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        body = json.dumps(activity).encode()
        signed = sign_request(
            method="POST",
            url=sign_url,
            body=body,
            key_id="https://remote.example/actor/bob#main-key",
            private_key_pem=priv,
        )
        headers = {
            "Content-Type": "application/activity+json",
            "Host": "127.0.0.1:8000",
            "Date": signed["Date"],
            "Digest": signed["Digest"],
            "Signature": signed["Signature"],
        }
        if forwarded_host is not None:
            headers["X-Forwarded-Host"] = forwarded_host
        return await self.client.post(
            "/actor/alice/inbox", content=body, headers=headers
        )

    async def test_inbox_verifies_against_forwarded_host(self):
        """A signed request whose Host was rewritten by a proxy must verify
        against X-Forwarded-Host (the host the sender actually signed) when
        PROXY_HEADERS=true — otherwise every follow from behind a proxy 401s."""
        _, priv = await self._make_remote_bob()
        activity = {
            "id": "https://remote.example/actor/bob/follow/1",
            "type": "Follow",
            "actor": "https://remote.example/actor/bob",
            "object": "http://testserver/actor/alice",
        }
        config.proxy_headers = True
        try:
            resp = await self._post_signed_as_public_host(
                priv, activity, "public.example"
            )
        finally:
            config.proxy_headers = False
        assert resp.status_code == 200
        alice = await get_actor_by_username("alice")
        assert alice is not None
        assert await get_followers(alice["id"]) == ["https://remote.example/actor/bob"]

    async def test_inbox_rejects_rewritten_host_without_forwarded_host(self):
        """Same request but no X-Forwarded-Host: the signature covers a host
        we never saw, so verification must fail with 401."""
        _, priv = await self._make_remote_bob()
        activity = {
            "id": "https://remote.example/actor/bob/follow/1",
            "type": "Follow",
            "actor": "https://remote.example/actor/bob",
            "object": "http://testserver/actor/alice",
        }
        config.proxy_headers = True
        try:
            resp = await self._post_signed_as_public_host(priv, activity, None)
        finally:
            config.proxy_headers = False
        assert resp.status_code == 401

    async def test_inbox_verifies_four_header_signature(self):
        """A Mastodon-style signature that covers only (request-target) host
        date digest (no content-type) must still verify — the verifier builds
        the signing string from the signature's own headers list."""
        _, priv = await self._make_remote_bob()
        note = {
            "id": "https://remote.example/actor/bob/review/4hdr",
            "type": "Note",
            "content": "hi",
            "rating": 4,
            "latitude": 37.7,
            "longitude": -122.4,
        }
        activity = {
            "id": "https://remote.example/actor/bob/create/4hdr",
            "type": "Create",
            "actor": "https://remote.example/actor/bob",
            "object": note,
        }
        resp = await self._post_signed(priv, activity, sign_content_type=False)
        assert resp.status_code == 200
        assert resp.json()["status"] == "created"
        assert await reviews.exists(note["id"])

    def _make_note(self, ap_id: str, content: str, rating: int) -> dict:
        return {
            "id": ap_id,
            "type": "Note",
            "content": content,
            "rating": rating,
            "latitude": 37.7,
            "longitude": -122.4,
            "placeName": "Cafe",
            "placeAddress": "1 Main St",
            "published": "2026-10-01T12:00:00Z",
        }

    async def test_update_applies_author_edit(self):
        """A signed Update from the original author edits the stored review."""
        bob, priv = await self._make_remote_bob()
        ap_id = "https://remote.example/actor/bob/review/1"
        resp = await self._post_signed_create(
            priv, self._make_note(ap_id, "Loved it", 5)
        )
        assert resp.status_code == 200

        update = {
            "id": "https://remote.example/actor/bob/update/1",
            "type": "Update",
            "actor": "https://remote.example/actor/bob",
            "object": self._make_note(ap_id, "Actually it was fine", 3),
        }
        resp = await self._post_signed(priv, update)
        assert resp.status_code == 200
        assert resp.json()["status"] == "updated"

        # The stored review carries the edit — still a single row.

        assert await reviews.exists(ap_id)
        review = await reviews.by_id(await self._review_id_by_ap_id(ap_id))
        assert review is not None
        assert review["content"] == "Actually it was fine"
        assert review["rating"] == 3
        assert review["actor_id"] == bob["id"]

    async def _review_id_by_ap_id(self, ap_id: str) -> int:
        from app.db import get_db

        db = await get_db()
        row = await db.execute("SELECT id FROM reviews WHERE ap_id = ?", (ap_id,))
        result = await row.fetchone()
        assert result is not None
        return result["id"]

    async def test_update_rejected_for_non_author(self):
        """An Update signed by someone other than the author is refused."""
        bob, bob_priv = await self._make_remote_bob()
        ap_id = "https://remote.example/actor/bob/review/1"
        resp = await self._post_signed_create(
            bob_priv, self._make_note(ap_id, "Loved it", 5)
        )
        assert resp.status_code == 200

        # carol has her own keypair — she is not the author.
        carol_priv, carol_pub = generate_keypair()
        await create_actor(
            username="carol",
            display_name="Carol",
            summary="",
            private_key_pem=carol_priv,
            public_key_pem=carol_pub,
            actor_uri="https://remote2.example/actor/carol",
            inbox_uri="https://remote2.example/actor/carol/inbox",
            outbox_uri="https://remote2.example/actor/carol/outbox",
            followers_uri="https://remote2.example/actor/carol/followers",
            following_uri="https://remote2.example/actor/carol/following",
            is_local=False,
        )
        update = {
            "id": "https://remote2.example/actor/carol/update/1",
            "type": "Update",
            "actor": "https://remote2.example/actor/carol",
            "object": self._make_note(ap_id, "hijacked", 1),
        }
        resp = await self._post_signed(
            carol_priv,
            update,
            key_id="https://remote2.example/actor/carol#main-key",
        )
        assert resp.status_code == 403

        review = await reviews.by_id(await self._review_id_by_ap_id(ap_id))
        assert review is not None
        assert review["content"] == "Loved it"
        assert review["rating"] == 5

    async def test_update_unknown_review_not_found(self):
        _, priv = await self._make_remote_bob()
        update = {
            "id": "https://remote.example/actor/bob/update/9",
            "type": "Update",
            "actor": "https://remote.example/actor/bob",
            "object": self._make_note(
                "https://remote.example/actor/bob/review/9", "x", 3
            ),
        }
        resp = await self._post_signed(priv, update)
        assert resp.status_code == 200
        assert resp.json()["status"] == "not_found"

    async def test_create_second_review_at_same_place_is_duplicate(self):
        """One review per actor per place also holds for federated Creates:
        a second Create from the same sender at the same place (different
        ap_id) is ignored, while a different actor at the same place is fine."""
        from app.db import get_db

        _, priv = await self._make_remote_bob()
        note1 = self._make_note("https://remote.example/actor/bob/review/1", "First", 5)
        resp = await self._post_signed_create(priv, note1)
        assert resp.json()["status"] == "created"

        # Same sender, same coordinates, new ap_id → duplicate, not stored.
        note2 = self._make_note(
            "https://remote.example/actor/bob/review/2", "Second", 1
        )
        resp = await self._post_signed_create(priv, note2)
        assert resp.status_code == 200
        assert resp.json()["status"] == "duplicate"
        assert not await reviews.exists(note2["id"])

        # A different remote actor at the same place is not a duplicate.
        carol_priv, carol_pub = generate_keypair()
        await create_actor(
            username="carol",
            display_name="Carol",
            summary="",
            private_key_pem=carol_priv,
            public_key_pem=carol_pub,
            actor_uri="https://remote2.example/actor/carol",
            inbox_uri="https://remote2.example/actor/carol/inbox",
            outbox_uri="https://remote2.example/actor/carol/outbox",
            followers_uri="https://remote2.example/actor/carol/followers",
            following_uri="https://remote2.example/actor/carol/following",
            is_local=False,
        )
        note3 = self._make_note(
            "https://remote2.example/actor/carol/review/1", "Carol", 4
        )
        activity = {
            "id": "https://remote2.example/actor/carol/create/1",
            "type": "Create",
            "actor": "https://remote2.example/actor/carol",
            "object": note3,
        }
        resp = await self._post_signed(
            carol_priv, activity, key_id="https://remote2.example/actor/carol#main-key"
        )
        assert resp.json()["status"] == "created"

        # Still exactly two reviews, both at the same coordinates.
        db = await get_db()
        row = await db.execute("SELECT COUNT(*) AS n FROM reviews")
        result = await row.fetchone()
        assert result is not None
        assert result["n"] == 2


class TestReviewNoteShape(AsyncTestCase):
    async def test_create_activity_note_carries_standard_location(self):
        """Outgoing Create Notes carry the ActivityStreams-standard
        ``location`` Place next to the top-level fields, so generic fediverse
        software (e.g. a Mastodon follower's server) can read the coordinates
        off the post."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        alice = await get_actor_by_username("alice")
        assert alice is not None
        review = await reviews.create(
            actor_id=alice["id"],
            ap_id="http://testserver/review/1",
            content="Great",
            rating=5,
            latitude=47.0,
            longitude=8.0,
            place_name="Cafe",
        )
        note = build_create_activity(alice, review)["object"]
        assert note["latitude"] == 47.0
        assert note["longitude"] == 8.0
        assert note["rating"] == 5
        assert note["placeName"] == "Cafe"
        assert note["location"] == {
            "type": "Place",
            "latitude": 47.0,
            "longitude": 8.0,
            "name": "Cafe",
        }

    async def test_outbound_activities_carry_context(self):
        """Every outbound activity (Create dict, Follow/Accept models) must
        serialise with a top-level @context — Pixelfed's inbox validator
        requires it and silently drops activities without one."""
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        alice = await get_actor_by_username("alice")
        assert alice is not None
        review = await reviews.create(
            actor_id=alice["id"],
            ap_id="http://testserver/review/ctx",
            content="Great",
            rating=5,
            latitude=47.0,
            longitude=8.0,
        )
        assert build_create_activity(alice, review)["@context"] == (
            "https://www.w3.org/ns/activitystreams"
        )
        follow = build_follow_activity(alice["actor_uri"], "https://remote.example/bob")
        assert follow.model_dump(exclude_none=True, by_alias=True)["@context"] == (
            "https://www.w3.org/ns/activitystreams"
        )

    async def test_follow_activity_shape_matches_fediverse(self):
        """Outbound Follow: the object is the plain target URI string (the
        shape Mastodon/Pixelfed emit and expect — a dict object can be dropped
        by strict inbox validators) and the id is unique per activity, since
        remotes dedupe activities by id — a deterministic id would make a
        re-follow (follow-back after an unfollow) silently ignored."""
        f1 = build_follow_activity(
            "https://a.example/actor/alice", "https://b.example/bob"
        )
        f2 = build_follow_activity(
            "https://a.example/actor/alice", "https://b.example/bob"
        )
        d1 = f1.model_dump(exclude_none=True, by_alias=True)
        d2 = f2.model_dump(exclude_none=True, by_alias=True)
        assert d1["type"] == "Follow"
        assert d1["actor"] == "https://a.example/actor/alice"
        assert d1["object"] == "https://b.example/bob"
        assert d1["to"] == ["https://b.example/bob"]
        assert d1["@context"] == "https://www.w3.org/ns/activitystreams"
        assert d1["id"] != d2["id"]
