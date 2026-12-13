"""Tests for the JSON API endpoints."""

import unittest
from unittest.mock import AsyncMock, patch

from app.db import (
    accept_follow,
    create_actor,
    follow_actor,
    get_actor_by_username,
)
from app.reviews import reviews
from app.routes.api import _resolve_actor_uri, _webfinger_schemes
from tests.base import AsyncTestCase, get_csrf_token

JSON_HEADERS = {"Accept": "application/json"}


class TestBootstrap(AsyncTestCase):
    async def test_bootstrap_creates_actor(self):
        # /api/bootstrap is exempt from CSRF (curl setup endpoint)
        resp = await self.client.post(
            "/api/bootstrap",
            data={"username": "admin", "display_name": "Admin", "password": "secret"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "created"
        assert data["actor"]["preferredUsername"] == "admin"

    async def test_bootstrap_returns_existing(self):
        await self.client.post(
            "/api/bootstrap",
            data={"username": "admin", "display_name": "Admin", "password": "secret"},
        )
        resp = await self.client.post(
            "/api/bootstrap",
            data={"username": "admin", "display_name": "Admin", "password": "secret"},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "exists"


class TestReviewsAPI(AsyncTestCase):
    async def test_get_reviews_empty(self):
        resp = await self.client.get("/api/reviews")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_unknown_api_path_returns_404_json_not_spa(self):
        """The SPA catch-all must not swallow unknown /api routes."""
        resp = await self.client.get("/api/does-not-exist")
        assert resp.status_code == 404
        assert resp.headers["content-type"].startswith("application/json")
        assert resp.json()["detail"] == "Not found"

    async def test_create_review_requires_auth(self):
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Test",
                "rating": "5",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        # Should redirect to login (303) — auth check happens after CSRF
        assert resp.status_code in (303, 401, 403)

    async def test_create_review_rejects_bad_csrf_header(self):
        await self.register_user()  # logs in via /register
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "No CSRF",
                "rating": "5",
                "latitude": "37.0",
                "longitude": "-122.0",
            },
            headers={"X-CSRFToken": "bogus"},
        )
        assert resp.status_code == 403

    async def test_create_and_list_review(self):
        await self.register_user()  # logs in via /register
        csrf = await get_csrf_token(self.client, "/register")

        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Great coffee!",
                "rating": "5",
                "latitude": "37.7749",
                "longitude": "-122.4194",
                "place_name": "Coffee Shop",
                "place_address": "123 Main St",
                "csrf_token": csrf,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["review"]["content"] == "Great coffee!"
        assert data["review"]["rating"] == 5

        # List reviews
        resp = await self.client.get("/api/reviews")
        assert resp.status_code == 200
        reviews = resp.json()
        assert len(reviews) == 1
        assert reviews[0]["content"] == "Great coffee!"

    async def test_create_review_validates_payload(self):
        """JSON and form bodies alike go through CreateReviewPayload."""
        await self.register_user()  # logs in via /register

        # JSON body (the SPA's format), rating out of range
        resp = await self.client.post(
            "/api/reviews",
            json={"content": "x", "rating": 9, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code == 422

        # JSON body, missing longitude
        resp = await self.client.post(
            "/api/reviews",
            json={"content": "x", "rating": 3, "latitude": 1.0},
        )
        assert resp.status_code == 422

        # Form body, empty content
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "",
                "rating": "3",
                "latitude": "1",
                "longitude": "2",
                "csrf_token": csrf,
            },
        )
        assert resp.status_code == 422

        # Valid JSON body still works (rating coerced, as the SPA sends it)
        resp = await self.client.post(
            "/api/reviews",
            json={"content": "Nice", "rating": 4, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code == 200
        assert resp.json()["review"]["rating"] == 4

    async def test_create_review_with_bounds_filter(self):
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")

        # Create a review in SF
        await self.client.post(
            "/api/reviews",
            data={
                "content": "SF Review",
                "rating": "4",
                "latitude": "37.7749",
                "longitude": "-122.4194",
                "csrf_token": csrf,
            },
        )
        # Create a review in NYC
        await self.client.post(
            "/api/reviews",
            data={
                "content": "NYC Review",
                "rating": "3",
                "latitude": "40.7128",
                "longitude": "-74.0060",
                "csrf_token": csrf,
            },
        )

        # Filter by SF bounds
        resp = await self.client.get(
            "/api/reviews",
            params={
                "min_lat": "37.70",
                "max_lat": "37.85",
                "min_lng": "-122.50",
                "max_lng": "-122.35",
            },
        )
        assert resp.status_code == 200
        reviews = resp.json()
        assert len(reviews) == 1
        assert reviews[0]["content"] == "SF Review"

    async def test_review_ap_id_is_unique(self):
        """Two reviews at different places should get different ap_ids."""
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")

        for lat in ("37.0", "40.0"):
            resp = await self.client.post(
                "/api/reviews",
                data={
                    "content": "Same content",
                    "rating": "5",
                    "latitude": lat,
                    "longitude": "-122.0",
                    "csrf_token": csrf,
                },
            )
            assert resp.status_code == 200

        resp = await self.client.get("/api/reviews")
        reviews = resp.json()
        ap_ids = [r["ap_id"] for r in reviews]
        assert len(ap_ids) == len(set(ap_ids))  # all unique

    async def test_get_single_review(self):
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Single review test",
                "rating": "4",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        review_id = resp.json()["review"]["id"]

        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.status_code == 200
        assert resp.json()["content"] == "Single review test"

    async def test_get_single_review_not_found(self):
        resp = await self.client.get("/api/reviews/9999")
        assert resp.status_code == 404

    async def test_delete_review(self):
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "To be deleted",
                "rating": "3",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        review_id = resp.json()["review"]["id"]

        resp = await self.client.delete(f"/api/reviews/{review_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

        # Verify it's gone
        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.status_code == 404

    async def test_delete_review_not_found(self):
        resp = await self.client.delete("/api/reviews/9999")
        assert resp.status_code in (303, 401, 403)  # auth required first

    async def test_delete_review_requires_auth(self):
        resp = await self.client.delete("/api/reviews/1")
        assert resp.status_code in (303, 401, 403)

    async def test_delete_forbidden_for_other_user(self):
        """Only the author may delete: a second account gets 403."""
        await self.register_user()  # testuser
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Mine, not yours",
                "rating": "4",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        review_id = resp.json()["review"]["id"]
        # Registering a second user switches the session to that user.
        await self.register_user(username="otheruser", display_name="Other")
        resp = await self.client.delete(f"/api/reviews/{review_id}")
        assert resp.status_code == 403
        # The review is still there.
        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.status_code == 200
        assert resp.json()["content"] == "Mine, not yours"

    async def test_delete_as_admin_allowed(self):
        """An admin can delete any review, not just their own (moderation)."""
        # The first registered account automatically becomes the admin.
        await self.register_user(username="admin", password="adminpass123")
        # Registering a second user switches the session to that user.
        await self.register_user(username="bob", password="bobpass123")
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Bob's review",
                "rating": "4",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        review_id = resp.json()["review"]["id"]

        # Log back in as the admin and delete bob's review.
        csrf = await get_csrf_token(self.client, "/login")
        resp = await self.client.post(
            "/login",
            data={"username": "admin", "password": "adminpass123", "csrf_token": csrf},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        resp = await self.client.delete(f"/api/reviews/{review_id}")
        assert resp.status_code == 200
        assert resp.json()["status"] == "deleted"

        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.status_code == 404

    async def test_pagination(self):
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        # Create 5 reviews — each at a different place (one review per
        # actor per place is enforced, so vary the latitude).
        for i in range(5):
            await self.client.post(
                "/api/reviews",
                data={
                    "content": f"Review {i}",
                    "rating": "3",
                    "latitude": str(37.0 + i * 0.01),
                    "longitude": "-122.0",
                    "csrf_token": csrf,
                },
            )

        # Get first page (limit=2)
        resp = await self.client.get("/api/reviews", params={"limit": 2, "offset": 0})
        assert resp.status_code == 200
        assert len(resp.json()) == 2
        assert resp.headers["X-Total-Count"] == "5"

        # Get second page
        resp = await self.client.get("/api/reviews", params={"limit": 2, "offset": 2})
        assert resp.status_code == 200
        assert len(resp.json()) == 2

        # Get last page (partial)
        resp = await self.client.get("/api/reviews", params={"limit": 2, "offset": 4})
        assert resp.status_code == 200
        assert len(resp.json()) == 1

    async def test_pagination_rejects_invalid_limit_and_offset(self):
        """limit/offset are validated: SQLite treats a negative LIMIT as
        "unlimited", so ?limit=-1 must not be accepted."""
        await self.register_user()
        for params in ({"limit": -1}, {"limit": 0}, {"limit": 1001}, {"offset": -1}):
            resp = await self.client.get("/api/reviews", params=params)
            assert resp.status_code == 422, params
        resp = await self.client.get("/api/reviews", params={"limit": 2, "offset": 0})
        assert resp.status_code == 200

    async def test_geocode_rejects_invalid_limit(self):
        resp = await self.client.get("/api/geocode", params={"q": "x", "limit": 0})
        assert resp.status_code == 422
        resp = await self.client.get("/api/geocode", params={"q": "x", "limit": 51})
        assert resp.status_code == 422

    async def test_geocode_bounds_become_nominatim_viewbox(self):
        """Bounds on /api/geocode map to Nominatim viewbox (left,top,right,bottom)
        + bounded=1; without bounds no viewbox is sent."""
        captured = {}

        async def fake_nominatim_get(path, params):
            captured.update(params)
            return []

        with patch("app.routes.api.places") as mock_places:
            mock_places.nominatim_get = fake_nominatim_get
            resp = await self.client.get(
                "/api/geocode",
                params={
                    "q": "cafe",
                    "min_lat": 46.0,
                    "max_lat": 47.0,
                    "min_lng": 6.0,
                    "max_lng": 7.0,
                },
            )
            assert resp.status_code == 200
            assert captured["viewbox"] == "6.0,47.0,7.0,46.0"
            assert captured["bounded"] == 1

            captured.clear()
            resp = await self.client.get("/api/geocode", params={"q": "cafe"})
            assert resp.status_code == 200
            assert "viewbox" not in captured
            assert "bounded" not in captured

    async def test_follow_invalid_target(self):
        """Following an unresolvable target should return 400."""
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/follow",
            data={"target": "nonexistent@nonexistent.invalid", "csrf_token": csrf},
        )
        assert resp.status_code == 400

    async def test_follow_requires_auth(self):
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/follow",
            data={"target": "https://example.com/actor/bob", "csrf_token": csrf},
        )
        assert resp.status_code in (303, 401, 403)

    async def test_follow_rejects_ssrf_targets(self):
        """Follow targets must not make the server fetch internal/metadata
        endpoints — the fetch guard refuses them with a 400 (and no outbound
        request is made)."""
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        for target in (
            "http://169.254.169.254/latest/meta-data",
            "http://0.0.0.0/",
            "http://8.8.8.8/actor/bob",  # public host over plain http
            "metadata@169.254.169.254",  # via WebFinger resolution
        ):
            resp = await self.client.post(
                "/api/follow",
                data={"target": target, "csrf_token": csrf},
            )
            assert resp.status_code == 400, target


class TestUpdateReview(AsyncTestCase):
    """PUT /api/reviews/{id} — edit an existing review (author only)."""

    async def _create_review(self, content: str = "Original", rating: int = 3) -> int:
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": content,
                "rating": rating,
                "latitude": 37.0,
                "longitude": -122.0,
                "place_name": "Cafe",
                "place_address": "1 Main St",
            },
        )
        assert resp.status_code == 200
        return resp.json()["review"]["id"]

    async def test_update_requires_auth(self):
        resp = await self.client.put(
            "/api/reviews/1",
            json={"content": "x", "rating": 5, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code in (303, 401, 403)

    async def test_update_not_found(self):
        await self.register_user()
        resp = await self.client.put(
            "/api/reviews/9999",
            json={"content": "x", "rating": 5, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code == 404

    async def test_update_forbidden_for_other_user(self):
        """Only the author may edit: a second account gets 403."""
        await self.register_user()  # testuser
        review_id = await self._create_review()
        # Registering a second user switches the session to that user.
        await self.register_user(username="otheruser", display_name="Other")
        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            json={
                "content": "hijacked",
                "rating": 1,
                "latitude": 1.0,
                "longitude": 2.0,
            },
        )
        assert resp.status_code == 403
        # The review is unchanged.
        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.json()["content"] == "Original"

    async def test_update_review_success(self):
        await self.register_user()
        review_id = await self._create_review()

        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            json={
                "content": "Edited — even better",
                "rating": 5,
                "latitude": 37.0,
                "longitude": -122.0,
                "place_name": "Cafe",
                "place_address": "1 Main St",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["review"]["id"] == review_id
        assert data["review"]["content"] == "Edited — even better"
        assert data["review"]["rating"] == 5

        # The change is persisted and visible via GET.
        resp = await self.client.get(f"/api/reviews/{review_id}")
        assert resp.json()["content"] == "Edited — even better"
        assert resp.json()["rating"] == 5

        # Still exactly one review — the edit must not create a duplicate.
        resp = await self.client.get("/api/reviews")
        assert len(resp.json()) == 1

    async def test_update_accepts_form_body(self):
        """Like POST, the PUT accepts form-encoded bodies (curl/browser)."""
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        review_id = await self._create_review()
        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            data={
                "content": "Form edit",
                "rating": "2",
                "latitude": "37.0",
                "longitude": "-122.0",
                "csrf_token": csrf,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["review"]["content"] == "Form edit"
        assert resp.json()["review"]["rating"] == 2

    async def test_update_validates_payload(self):
        await self.register_user()
        review_id = await self._create_review()
        # Rating out of range
        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            json={"content": "x", "rating": 9, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code == 422
        # Missing longitude
        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            json={"content": "x", "rating": 3, "latitude": 1.0},
        )
        assert resp.status_code == 422
        # Empty content
        resp = await self.client.put(
            f"/api/reviews/{review_id}",
            json={"content": "", "rating": 3, "latitude": 1.0, "longitude": 2.0},
        )
        assert resp.status_code == 422


class TestOneReviewPerPlace(AsyncTestCase):
    """One review per actor per place — enforced server-side on POST (and
    on PUT, so an edit can't be moved onto another own review's place).
    "Same place" = coordinates bucketed to 4 decimal places, like the map UI."""

    async def _post_review(
        self, lat: float, lng: float = -122.0, content: str = "Nice"
    ):
        return await self.client.post(
            "/api/reviews",
            json={"content": content, "rating": 4, "latitude": lat, "longitude": lng},
        )

    async def test_second_review_at_same_place_is_409(self):
        await self.register_user()
        resp = await self._post_review(37.0)
        assert resp.status_code == 200
        first_id = resp.json()["review"]["id"]

        resp = await self._post_review(37.0, content="Again!")
        assert resp.status_code == 409
        data = resp.json()
        assert data["review_id"] == first_id
        assert "already reviewed" in data["detail"]

        # Nothing was created — still exactly one review.
        resp = await self.client.get("/api/reviews")
        assert len(resp.json()) == 1

    async def test_same_place_bucket_counts_as_same_place(self):
        """Coordinates within the same 4-decimal bucket (~11 m) are the same
        place, matching the map UI's place grouping."""
        await self.register_user()
        assert (await self._post_review(37.0)).status_code == 200
        # 37.00001 rounds to the same 4-decimal bucket as 37.0
        resp = await self._post_review(37.00001)
        assert resp.status_code == 409

    async def test_different_place_is_allowed(self):
        await self.register_user()
        assert (await self._post_review(37.0)).status_code == 200
        assert (await self._post_review(37.01)).status_code == 200
        resp = await self.client.get("/api/reviews")
        assert len(resp.json()) == 2

    async def test_same_bucket_different_name_is_a_different_place(self):
        """Place identity is bucket + name: the same coordinates with a
        different place_name are a different place (allowed), while the same
        bucket with the same name is the same place (409)."""
        await self.register_user()
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": "coffee",
                "rating": 4,
                "latitude": 37.0,
                "longitude": -122.0,
                "place_name": "Cafe",
            },
        )
        assert resp.status_code == 200
        # Same bucket, different name → different place, allowed.
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": "beer",
                "rating": 3,
                "latitude": 37.0,
                "longitude": -122.0,
                "place_name": "Bar",
            },
        )
        assert resp.status_code == 200
        # Same bucket, same name (case-insensitive) → same place → 409.
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": "again",
                "rating": 5,
                "latitude": 37.00001,
                "longitude": -122.0,
                "place_name": "cafe",
            },
        )
        assert resp.status_code == 409
        resp = await self.client.get("/api/reviews")
        assert len(resp.json()) == 2

    async def test_different_actor_same_place_is_allowed(self):
        """Federated/other actors can legitimately share coordinates — that
        is not a duplicate; only the same actor twice at one place is."""
        await self.register_user()  # testuser
        assert (await self._post_review(37.0)).status_code == 200
        await self.register_user(username="otheruser", display_name="Other")
        resp = await self._post_review(37.0)
        assert resp.status_code == 200
        resp = await self.client.get("/api/reviews")
        assert len(resp.json()) == 2

    async def test_update_cannot_move_onto_own_other_review(self):
        """PUT with coordinates of the author's other review → 409."""
        await self.register_user()
        resp = await self._post_review(37.0, content="Place A")
        id_a = resp.json()["review"]["id"]
        resp = await self._post_review(40.0, content="Place B")
        id_b = resp.json()["review"]["id"]

        # Moving review B onto place A is refused.
        resp = await self.client.put(
            f"/api/reviews/{id_b}",
            json={
                "content": "moved",
                "rating": 2,
                "latitude": 37.0,
                "longitude": -122.0,
            },
        )
        assert resp.status_code == 409
        assert resp.json()["review_id"] == id_a

        # Editing at its own place still works.
        resp = await self.client.put(
            f"/api/reviews/{id_b}",
            json={
                "content": "edited",
                "rating": 2,
                "latitude": 40.0,
                "longitude": -122.0,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["review"]["content"] == "edited"


class TestReviewsSearchAPI(AsyncTestCase):
    """GET /api/reviews?q=… — full-text search over review content, place
    name and address; combines with bounds and scope."""

    async def _post(
        self, content: str, lat: float = 37.0, place_name: str = ""
    ) -> None:
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": content,
                "rating": 4,
                "latitude": lat,
                "longitude": -122.0,
                "place_name": place_name,
            },
        )
        assert resp.status_code == 200

    async def test_q_filters_by_content_and_reports_total(self):
        await self.register_user()
        await self._post("Great coffee in SF", place_name="Cafe A")
        await self._post("Terrible service", lat=40.7, place_name="Bistro B")
        resp = await self.client.get(
            "/api/reviews", params={"q": "coffee"}, headers=JSON_HEADERS
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["content"] == "Great coffee in SF"
        assert resp.headers["X-Total-Count"] == "1"

    async def test_q_matches_place_name_case_insensitive(self):
        await self.register_user()
        await self._post("Nice", place_name="Blue Bottle Coffee")
        await self._post("Meh", lat=38.0)
        resp = await self.client.get(
            "/api/reviews", params={"q": "blue bottle"}, headers=JSON_HEADERS
        )
        assert [r["place_name"] for r in resp.json()] == ["Blue Bottle Coffee"]

    async def test_q_combined_with_bounds(self):
        await self.register_user()
        await self._post("coffee in SF", lat=37.0)
        await self._post("coffee in NYC", lat=40.7)
        resp = await self.client.get(
            "/api/reviews",
            params={
                "q": "coffee",
                "min_lat": "36",
                "max_lat": "38",
                "min_lng": "-123",
                "max_lng": "-121",
            },
            headers=JSON_HEADERS,
        )
        assert [r["content"] for r in resp.json()] == ["coffee in SF"]

    async def test_q_combined_with_scope_local(self):
        """q and scope compose — here, only the local actor's review matches."""
        await self.register_user()
        await self._post("local coffee review", place_name="Local Cafe")
        me = await get_actor_by_username("testuser")
        assert me is not None
        remote = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
            is_local=False,
        )
        assert remote is not None
        await reviews.create(
            actor_id=remote["id"],
            ap_id="https://remote.example/actor/bob/review/1",
            content="remote coffee review",
            rating=3,
            latitude=37.0,
            longitude=-122.0,
        )
        resp = await self.client.get(
            "/api/reviews",
            params={"q": "coffee", "scope": "local"},
            headers=JSON_HEADERS,
        )
        assert [r["content"] for r in resp.json()] == ["local coffee review"]

    async def test_q_scope_following_still_requires_auth(self):
        resp = await self.client.get(
            "/api/reviews",
            params={"q": "x", "scope": "following"},
            headers=JSON_HEADERS,
        )
        assert resp.status_code == 401

    async def test_q_blank_is_ignored(self):
        await self.register_user()
        await self._post("one")
        await self._post("two", lat=38.0)
        for q in ("", "   "):
            resp = await self.client.get(
                "/api/reviews", params={"q": q}, headers=JSON_HEADERS
            )
            assert resp.status_code == 200
            assert len(resp.json()) == 2

    async def test_q_too_long_rejected(self):
        resp = await self.client.get(
            "/api/reviews", params={"q": "x" * 201}, headers=JSON_HEADERS
        )
        assert resp.status_code == 422
        resp = await self.client.get(
            "/api/reviews", params={"q": "x" * 200}, headers=JSON_HEADERS
        )
        assert resp.status_code == 200

    async def test_q_escapes_like_wildcards(self):
        """q=% must not dump the whole table."""
        await self.register_user()
        await self._post("plain")
        resp = await self.client.get(
            "/api/reviews", params={"q": "%"}, headers=JSON_HEADERS
        )
        assert resp.json() == []


class TestReviewsMinRatingAPI(AsyncTestCase):
    """GET /api/reviews?min_rating=… — keep only reviews with at least N stars."""

    async def _post(self, content: str, rating: int, lat: float = 37.0) -> None:
        resp = await self.client.post(
            "/api/reviews",
            json={
                "content": content,
                "rating": rating,
                "latitude": lat,
                "longitude": -122.0,
            },
        )
        assert resp.status_code == 200

    async def test_min_rating_filters_and_reports_total(self):
        await self.register_user()
        await self._post("great", 5)
        await self._post("ok", 3, lat=38.0)
        await self._post("bad", 1, lat=39.0)
        resp = await self.client.get(
            "/api/reviews", params={"min_rating": "4"}, headers=JSON_HEADERS
        )
        assert resp.status_code == 200
        assert [r["content"] for r in resp.json()] == ["great"]
        assert resp.headers["X-Total-Count"] == "1"

    async def test_min_rating_combined_with_q(self):
        await self.register_user()
        await self._post("coffee great", 5)
        await self._post("coffee meh", 2, lat=37.5)
        await self._post("tea great", 5, lat=37.2)
        resp = await self.client.get(
            "/api/reviews",
            params={"q": "coffee", "min_rating": "4"},
            headers=JSON_HEADERS,
        )
        assert [r["content"] for r in resp.json()] == ["coffee great"]

    async def test_min_rating_combined_with_bounds(self):
        await self.register_user()
        await self._post("in SF high", 5, lat=37.0)
        await self._post("in NYC high", 5, lat=40.7)
        await self._post("in SF low", 2, lat=37.2)
        resp = await self.client.get(
            "/api/reviews",
            params={
                "min_rating": "4",
                "min_lat": "36",
                "max_lat": "38",
                "min_lng": "-123",
                "max_lng": "-121",
            },
            headers=JSON_HEADERS,
        )
        assert [r["content"] for r in resp.json()] == ["in SF high"]

    async def test_min_rating_validation(self):
        for bad in ("0", "6", "-1"):
            resp = await self.client.get(
                "/api/reviews", params={"min_rating": bad}, headers=JSON_HEADERS
            )
            assert resp.status_code == 422, bad
        resp = await self.client.get(
            "/api/reviews", params={"min_rating": "5"}, headers=JSON_HEADERS
        )
        assert resp.status_code == 200


class TestWebFingerSchemes(unittest.TestCase):
    """Scheme selection for WebFinger: HTTPS for public hosts, HTTP first
    for local/private hosts (dev servers without TLS)."""

    def test_public_domain_https_only(self):
        assert _webfinger_schemes("example.com") == ["https"]
        assert _webfinger_schemes("example.com:8443") == ["https"]

    def test_public_ip_https_only(self):
        assert _webfinger_schemes("8.8.8.8") == ["https"]

    def test_localhost_http_first(self):
        assert _webfinger_schemes("localhost") == ["http", "https"]
        assert _webfinger_schemes("localhost:8000") == ["http", "https"]
        assert _webfinger_schemes("foo.localhost:8001") == ["http", "https"]

    def test_loopback_and_private_ips_http_first(self):
        assert _webfinger_schemes("127.0.0.1:8000") == ["http", "https"]
        assert _webfinger_schemes("192.168.1.10:8000") == ["http", "https"]


class _FakeResp:
    def __init__(self, status_code: int, data: dict | None = None):
        self.status_code = status_code
        self._data = data or {}

    def json(self):
        return self._data


def _fake_client_class(get_impl):
    """Build a fake httpx.AsyncClient whose get() delegates to get_impl."""

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, params=None):
            return await get_impl(url, params)

    return FakeClient


class TestResolveActorUri(AsyncTestCase):
    async def test_direct_uri_passes_through(self):
        uri = await _resolve_actor_uri("http://localhost:8000/actor/bob")
        assert uri == "http://localhost:8000/actor/bob"

    async def test_acct_resolves_via_http_webfinger_on_localhost(self):
        """bob@localhost:8000 must resolve over plain http (dev server)."""
        requested: list[str] = []

        async def fake_get(url, params=None):
            requested.append(url)
            return _FakeResp(
                200,
                {"links": [{"rel": "self", "href": "http://localhost:8000/actor/bob"}]},
            )

        with patch("app.routes.api.httpx.AsyncClient", _fake_client_class(fake_get)):
            uri = await _resolve_actor_uri("bob@localhost:8000")

        assert uri == "http://localhost:8000/actor/bob"
        assert requested == ["http://localhost:8000/.well-known/webfinger"]

    async def test_acct_falls_back_to_https_on_localhost(self):
        """If http fails on a local host, https is still tried."""
        requested: list[str] = []

        async def fake_get(url, params=None):
            requested.append(url)
            if url.startswith("http://"):
                raise OSError("connection refused")
            return _FakeResp(
                200, {"links": [{"rel": "self", "href": "https://localhost/actor/bob"}]}
            )

        with patch("app.routes.api.httpx.AsyncClient", _fake_client_class(fake_get)):
            uri = await _resolve_actor_uri("acct:bob@localhost")

        assert uri == "https://localhost/actor/bob"
        assert requested == [
            "http://localhost/.well-known/webfinger",
            "https://localhost/.well-known/webfinger",
        ]

    async def test_acct_public_domain_uses_https_only(self):
        """Public hosts must never be downgraded to plain http."""
        requested: list[str] = []

        async def fake_get(url, params=None):
            requested.append(url)
            return _FakeResp(404)

        with patch("app.routes.api.httpx.AsyncClient", _fake_client_class(fake_get)):
            uri = await _resolve_actor_uri("alice@example.com")

        assert uri is None
        assert requested == ["https://example.com/.well-known/webfinger"]


class TestMeFollowing(AsyncTestCase):
    """GET /api/me/following — the profile page's following list."""

    async def test_requires_auth(self):
        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.status_code == 401

    async def test_empty_when_nothing_followed(self):
        await self.register_user()
        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {"following": []}

    async def test_lists_accepted_follows_with_actor_details(self):
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        remote = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
        )
        assert remote is not None
        await follow_actor(actor["id"], remote["actor_uri"])
        await accept_follow(actor["id"], remote["actor_uri"])

        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {
            "following": [
                {
                    "actor_uri": "https://remote.example/actor/bob",
                    "username": "remotebob",
                    "display_name": "Remote Bob",
                }
            ]
        }

    async def test_pending_follow_not_listed(self):
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        await follow_actor(actor["id"], "https://remote.example/actor/bob")

        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {"following": []}

    async def test_falls_back_to_uri_segment_when_actor_not_cached(self):
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        await follow_actor(actor["id"], "https://uncached.example/users/carol")
        await accept_follow(actor["id"], "https://uncached.example/users/carol")

        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {
            "following": [
                {
                    "actor_uri": "https://uncached.example/users/carol",
                    "username": "carol",
                    "display_name": "",
                }
            ]
        }


class TestMeFollowers(AsyncTestCase):
    """GET /api/me/followers — the profile page's followers list."""

    async def _add_remote_follower(
        self, target_actor_uri: str, username: str = "remotebob"
    ) -> dict:
        """Create a cached remote actor that follows *target_actor_uri*."""
        remote = await create_actor(
            username=username,
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri=f"https://remote.example/actor/{username}",
            inbox_uri=f"https://remote.example/actor/{username}/inbox",
            outbox_uri=f"https://remote.example/actor/{username}/outbox",
            followers_uri=f"https://remote.example/actor/{username}/followers",
            following_uri=f"https://remote.example/actor/{username}/following",
        )
        assert remote is not None
        await follow_actor(remote["id"], target_actor_uri)
        await accept_follow(remote["id"], target_actor_uri)
        return remote

    async def test_requires_auth(self):
        resp = await self.client.get("/api/me/followers", headers=JSON_HEADERS)
        assert resp.status_code == 401

    async def test_empty_when_nobody_follows(self):
        await self.register_user()
        resp = await self.client.get("/api/me/followers", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {"followers": []}

    async def test_lists_accepted_followers_with_actor_details(self):
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        remote = await self._add_remote_follower(actor["actor_uri"])

        resp = await self.client.get("/api/me/followers", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {
            "followers": [
                {
                    "actor_uri": remote["actor_uri"],
                    "username": "remotebob",
                    "display_name": "Remote Bob",
                }
            ]
        }

    async def test_pending_follower_not_listed(self):
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        remote = await create_actor(
            username="pendingpete",
            display_name="Pending Pete",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/pendingpete",
            inbox_uri="https://remote.example/actor/pendingpete/inbox",
            outbox_uri="https://remote.example/actor/pendingpete/outbox",
            followers_uri="https://remote.example/actor/pendingpete/followers",
            following_uri="https://remote.example/actor/pendingpete/following",
        )
        assert remote is not None
        # Follow stored but not accepted yet (remote Accept not received).
        await follow_actor(remote["id"], actor["actor_uri"])

        resp = await self.client.get("/api/me/followers", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {"followers": []}

    async def test_does_not_list_own_follows(self):
        """Actors the user follows are not followers — direction matters."""
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        remote = await create_actor(
            username="remotecarol",
            display_name="Remote Carol",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/carol",
            inbox_uri="https://remote.example/actor/carol/inbox",
            outbox_uri="https://remote.example/actor/carol/outbox",
            followers_uri="https://remote.example/actor/carol/followers",
            following_uri="https://remote.example/actor/carol/following",
        )
        assert remote is not None
        # The user follows carol — that must not make carol a follower.
        await follow_actor(actor["id"], remote["actor_uri"])
        await accept_follow(actor["id"], remote["actor_uri"])

        resp = await self.client.get("/api/me/followers", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == {"followers": []}


class TestUnfollow(AsyncTestCase):
    """POST /api/unfollow — remove a follow locally (Undo goes to the remote)."""

    async def _setup_follow(self):
        """Register a user and set up an accepted follow of a remote actor."""
        await self.register_user()
        actor = await get_actor_by_username("testuser")
        assert actor is not None
        remote = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
        )
        assert remote is not None
        await follow_actor(actor["id"], remote["actor_uri"])
        await accept_follow(actor["id"], remote["actor_uri"])
        return remote

    async def test_requires_auth(self):
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/unfollow",
            data={"target": "https://remote.example/actor/bob", "csrf_token": csrf},
            headers=JSON_HEADERS,
        )
        assert resp.status_code == 401

    async def test_invalid_target(self):
        """An unresolvable target should return 400."""
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/unfollow",
            data={"target": "nobody@nonexistent.invalid", "csrf_token": csrf},
        )
        assert resp.status_code == 400

    async def test_unfollow_removes_from_following(self):
        remote = await self._setup_follow()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/unfollow",
            data={"target": remote["actor_uri"], "csrf_token": csrf},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "unfollowed"
        assert data["was_following"] is True

        me_following = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert me_following.json() == {"following": []}

    async def test_unfollow_not_followed_is_idempotent(self):
        await self.register_user()
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/unfollow",
            data={"target": "http://localhost:9999/actor/nobody", "csrf_token": csrf},
        )
        assert resp.status_code == 200
        assert resp.json()["was_following"] is False


class TestReviewsScope(AsyncTestCase):
    """GET /api/reviews?scope=following — only own + followed actors' reviews."""

    async def _make_review(
        self, actor_id: int, ap_id: str, content: str, lat: float = 37.0
    ):
        await reviews.create(
            actor_id=actor_id,
            ap_id=ap_id,
            content=content,
            rating=4,
            latitude=lat,
            longitude=-122.0,
        )

    async def _setup(self):
        """testuser (logged in) follows remote bob; carol is not followed.

        Reviews: mine@37.0, bob's@40.0, carol's@37.0.
        """
        await self.register_user()
        me = await get_actor_by_username("testuser")
        assert me is not None
        bob = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
            is_local=False,
        )
        carol = await create_actor(
            username="remotecarol",
            display_name="Remote Carol",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote2.example/actor/carol",
            inbox_uri="https://remote2.example/actor/carol/inbox",
            outbox_uri="https://remote2.example/actor/carol/outbox",
            followers_uri="https://remote2.example/actor/carol/followers",
            following_uri="https://remote2.example/actor/carol/following",
            is_local=False,
        )
        assert bob is not None and carol is not None
        await follow_actor(me["id"], bob["actor_uri"])
        await accept_follow(me["id"], bob["actor_uri"])
        await self._make_review(
            me["id"], "http://testserver/actor/testuser/review/1", "mine"
        )
        await self._make_review(
            bob["id"], "https://remote.example/actor/bob/review/1", "bobs", lat=40.0
        )
        await self._make_review(
            carol["id"], "https://remote2.example/actor/carol/review/1", "carols"
        )

    async def test_scope_following_requires_auth(self):
        resp = await self.client.get(
            "/api/reviews?scope=following", headers=JSON_HEADERS
        )
        assert resp.status_code == 401

    async def test_scope_following_filters_to_own_and_followed(self):
        await self._setup()
        resp = await self.client.get(
            "/api/reviews?scope=following", headers=JSON_HEADERS
        )
        assert resp.status_code == 200
        contents = {r["content"] for r in resp.json()}
        assert contents == {"mine", "bobs"}
        assert resp.headers["X-Total-Count"] == "2"

    async def test_scope_all_returns_everything(self):
        await self._setup()
        resp = await self.client.get("/api/reviews", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert len(resp.json()) == 3
        assert resp.headers["X-Total-Count"] == "3"

    async def test_scope_following_combined_with_bounds(self):
        await self._setup()
        # Bounds around lat 37 exclude bob's review (lat 40) and include
        # carol's — but carol is not followed, so only "mine" remains.
        resp = await self.client.get(
            "/api/reviews?scope=following&min_lat=36&max_lat=38&min_lng=-123&max_lng=-121",
            headers=JSON_HEADERS,
        )
        assert resp.status_code == 200
        assert {r["content"] for r in resp.json()} == {"mine"}

    async def test_invalid_scope(self):
        await self.register_user()
        resp = await self.client.get("/api/reviews?scope=bogus", headers=JSON_HEADERS)
        assert resp.status_code == 400

    async def test_scope_local_returns_only_local_actors(self):
        """scope=local needs no login and excludes remote (federated) actors."""
        await self._setup()
        # Fresh client state: drop the session by using a new client.
        from httpx import ASGITransport, AsyncClient

        from app.main import app

        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as anon:
            resp = await anon.get("/api/reviews?scope=local", headers=JSON_HEADERS)
        assert resp.status_code == 200
        # Only testuser is local in this setup (bob/carol are is_local=0).
        assert [r["content"] for r in resp.json()] == ["mine"]

    async def test_scope_local_with_no_local_actors(self):
        """An empty local actor set must match nothing, not everything."""
        resp = await self.client.get("/api/reviews?scope=local", headers=JSON_HEADERS)
        assert resp.status_code == 200
        assert resp.json() == []


class TestUserProfileAPI(AsyncTestCase):
    """GET /api/users/{actor_id} — public profile pages (/u/<id> in the SPA)."""

    async def test_profile_returns_identity_and_reviews(self):
        await self.register_user(username="alice", display_name="Alice")
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/reviews",
            data={
                "content": "Great coffee!",
                "rating": "5",
                "latitude": "37.7749",
                "longitude": "-122.4194",
                "place_name": "Coffee Shop",
                "place_address": "123 Main St",
                "csrf_token": csrf,
            },
        )
        assert resp.status_code == 200
        actor = await get_actor_by_username("alice")
        assert actor is not None
        resp = await self.client.get(f"/api/users/{actor['id']}", headers=JSON_HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == actor["id"]
        assert data["username"] == "alice"
        assert data["display_name"] == "Alice"
        assert data["actor_uri"] == actor["actor_uri"]
        assert data["is_local"] is True
        assert data["review_count"] == 1
        assert len(data["reviews"]) == 1
        assert data["reviews"][0]["content"] == "Great coffee!"
        assert data["reviews"][0]["username"] == "alice"

    async def test_profile_of_remote_actor(self):
        """Federated actors have profile pages too (their reviews federated in)."""
        bob = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
            is_local=False,
        )
        await reviews.create(
            actor_id=bob["id"],
            ap_id="https://remote.example/actor/bob/review/1",
            content="bobs",
            rating=4,
            latitude=40.0,
            longitude=-122.0,
        )
        # No login needed — the profile is public.
        resp = await self.client.get(f"/api/users/{bob['id']}", headers=JSON_HEADERS)
        assert resp.status_code == 200
        data = resp.json()
        assert data["username"] == "remotebob"
        assert data["is_local"] is False
        assert data["review_count"] == 1
        assert data["reviews"][0]["content"] == "bobs"

    async def test_profile_not_found(self):
        resp = await self.client.get("/api/users/9999", headers=JSON_HEADERS)
        assert resp.status_code == 404
        assert resp.json()["detail"] == "User not found"


class TestFollowLocalActor(AsyncTestCase):
    """POST /api/follow with a same-server actor URI — accepted immediately,
    no remote delivery (the profile page's Follow button uses this path)."""

    async def test_follow_and_unfollow_local_actor(self):
        await self.register_user(username="alice")  # session = alice
        bob = await create_actor(
            username="bob",
            display_name="Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="http://testserver/actor/bob",
            inbox_uri="http://testserver/actor/bob/inbox",
            outbox_uri="http://testserver/actor/bob/outbox",
            followers_uri="http://testserver/actor/bob/followers",
            following_uri="http://testserver/actor/bob/following",
            is_local=True,
        )
        await reviews.create(
            actor_id=bob["id"],
            ap_id="http://testserver/actor/bob/review/1",
            content="bobs",
            rating=5,
            latitude=37.0,
            longitude=-122.0,
        )
        csrf = await get_csrf_token(self.client, "/register")

        resp = await self.client.post(
            "/api/follow",
            data={"target": bob["actor_uri"], "csrf_token": csrf},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "follow_sent"
        assert data["target"] == bob["actor_uri"]
        assert data["delivered"] is True

        # The follow is accepted: it shows in /api/me/following and bob's
        # review appears in scope=following.
        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert [f["actor_uri"] for f in resp.json()["following"]] == [bob["actor_uri"]]
        resp = await self.client.get(
            "/api/reviews?scope=following", headers=JSON_HEADERS
        )
        assert [r["content"] for r in resp.json()] == ["bobs"]

        resp = await self.client.post(
            "/api/unfollow",
            data={"target": bob["actor_uri"], "csrf_token": csrf},
        )
        assert resp.status_code == 200
        assert resp.json()["was_following"] is True
        resp = await self.client.get("/api/me/following", headers=JSON_HEADERS)
        assert resp.json()["following"] == []

    async def test_follow_yourself_rejected(self):
        await self.register_user(username="alice")
        me = await get_actor_by_username("alice")
        assert me is not None
        csrf = await get_csrf_token(self.client, "/register")
        resp = await self.client.post(
            "/api/follow",
            data={"target": me["actor_uri"], "csrf_token": csrf},
        )
        assert resp.status_code == 400
        assert resp.json()["detail"] == "Cannot follow yourself"


class TestFollowCachedRemoteActor(AsyncTestCase):
    """POST /api/follow with a cached remote actor URI (the follow-back path
    for a known follower) — the cached row is reused, the remote actor
    document is not re-fetched."""

    async def test_uses_cached_actor_without_refetch(self):
        await self.register_user(username="alice")  # session = alice
        me = await get_actor_by_username("alice")
        assert me is not None
        # A remote follower of alice — its actor row is cached locally.
        remote = await create_actor(
            username="remotebob",
            display_name="Remote Bob",
            summary="",
            private_key_pem="",
            public_key_pem="",
            actor_uri="https://remote.example/actor/bob",
            inbox_uri="https://remote.example/actor/bob/inbox",
            outbox_uri="https://remote.example/actor/bob/outbox",
            followers_uri="https://remote.example/actor/bob/followers",
            following_uri="https://remote.example/actor/bob/following",
        )
        assert remote is not None
        await follow_actor(remote["id"], me["actor_uri"])
        await accept_follow(remote["id"], me["actor_uri"])

        csrf = await get_csrf_token(self.client, "/register")

        async def fail_fetch(uri: str):
            raise AssertionError(f"fetch_remote_actor must not be called for {uri}")

        with (
            patch("app.routes.follow.fetch_remote_actor", fail_fetch),
            patch(
                "app.routes.follow.deliver_to_inbox",
                new=AsyncMock(return_value=True),
            ),
        ):
            resp = await self.client.post(
                "/api/follow",
                data={"target": remote["actor_uri"], "csrf_token": csrf},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "follow_sent"
        assert data["target"] == remote["actor_uri"]
        assert data["delivered"] is True
