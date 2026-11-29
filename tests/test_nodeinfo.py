"""Tests for the NodeInfo endpoints (/.well-known/nodeinfo, /nodeinfo/2.1)."""

from app.activitypub.signing import generate_keypair
from app.config import config
from app.db import create_actor, get_actor_by_username, set_actor_suspended
from app.reviews import reviews
from tests.base import AsyncTestCase


class TestNodeInfoDiscovery(AsyncTestCase):
    async def test_well_known_points_to_2_1(self):
        resp = await self.client.get("/.well-known/nodeinfo")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["links"]) == 1
        link = data["links"][0]
        assert link["rel"] == "http://nodeinfo.diaspora.software/ns/schema/2.1"
        assert link["href"] == "http://testserver/nodeinfo/2.1"


class TestNodeInfoDocument(AsyncTestCase):
    async def _bootstrap_alice(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "alice", "display_name": "Alice", "password": "pw123456"},
        )
        actor = await get_actor_by_username("alice")
        assert actor is not None
        return actor

    async def _add_review(self, actor_id: int, ap_id: str) -> None:
        await reviews.create(
            actor_id=actor_id,
            ap_id=ap_id,
            content="Great place",
            rating=5,
            latitude=47.0,
            longitude=8.0,
        )

    async def test_document_shape_on_empty_server(self):
        resp = await self.client.get("/nodeinfo/2.1")
        assert resp.status_code == 200
        data = resp.json()
        assert data["version"] == "2.1"
        assert data["software"]["name"] == "pheme"
        assert data["software"]["version"]  # non-empty
        assert data["software"]["repository"].startswith("https://")
        assert data["software"]["homepage"].startswith("https://")
        assert data["protocols"] == ["activitypub"]
        assert data["services"] == {"inbound": [], "outbound": []}
        # The test config sets registration_mode = "open"
        assert data["openRegistrations"] is True
        assert data["usage"]["users"] == {
            "total": 0,
            "activeMonth": 0,
            "activeHalfyear": 0,
        }
        assert data["usage"]["localPosts"] == 0
        assert data["usage"]["localComments"] == 0
        assert data["metadata"]["nodeName"] == "testserver"

    async def test_usage_counts_after_bootstrap_and_review(self):
        alice = await self._bootstrap_alice()
        await self._add_review(alice["id"], "http://testserver/review/1")
        resp = await self.client.get("/nodeinfo/2.1")
        usage = resp.json()["usage"]
        assert usage["users"]["total"] == 1
        assert usage["users"]["activeMonth"] == 1
        assert usage["users"]["activeHalfyear"] == 1
        assert usage["localPosts"] == 1

    async def test_suspended_user_not_counted_in_total(self):
        alice = await self._bootstrap_alice()
        await self._add_review(alice["id"], "http://testserver/review/1")
        await set_actor_suspended(alice["id"], True)
        resp = await self.client.get("/nodeinfo/2.1")
        usage = resp.json()["usage"]
        assert usage["users"]["total"] == 0
        assert usage["users"]["activeMonth"] == 0
        # The review itself still exists and counts as a local post
        assert usage["localPosts"] == 1

    async def test_remote_reviews_are_not_local_posts(self):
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
        await self._add_review(bob["id"], "https://remote.example/review/1")
        resp = await self.client.get("/nodeinfo/2.1")
        usage = resp.json()["usage"]
        assert usage["users"]["total"] == 0
        assert usage["localPosts"] == 0

    async def test_open_registrations_reflects_registration_mode(self):
        config.registration_mode = "closed"
        try:
            resp = await self.client.get("/nodeinfo/2.1")
            assert resp.json()["openRegistrations"] is False
        finally:
            config.registration_mode = "open"

    async def test_nodeinfo_not_shadowed_by_spa_catchall(self):
        # /nodeinfo/2.1 must return JSON, not the SPA shell or a 404
        resp = await self.client.get("/nodeinfo/2.1")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/json")
        assert resp.json()["version"] == "2.1"
