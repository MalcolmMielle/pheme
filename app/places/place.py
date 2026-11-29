"""Place — one place on the map: a coordinate bucket plus its normalized
name (the place identity) and its reviews from the DB.

Self-contained: takes the bucket precision (``decimals``) directly in the
constructor — the ``Places`` manager just passes its configured value when
building places via ``await places.at(lat, lng)``, so this module never
imports the manager (no circular import possible).
"""

import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.db.connection import get_db
from app.places.errors import AlreadyReviewed
from app.reviews import Review, reviews


def normalize_place_name(name: str) -> str:
    """Normalize a place name for identity comparisons: collapse whitespace,
    strip, lowercase (matches SQLite's LOWER(TRIM(…)) in same_place_sql)."""
    return " ".join(name.split()).lower()


class Place:
    """One place on the map — a coordinate bucket plus its reviews from the
    DB. Owns the place identity (``key``, ``place_key``, ``same_place_sql``,
    ``__eq__``) and the place's info (reviews, name, address, average
    rating), and offers ``reviews_at`` / ``add_review`` / ``update_review`` /
    ``review_by`` on it.

    Identity is location *and* name: the bucketed coordinates plus the
    normalized ``name`` (when given) — two different venues in the same
    ~11 m bucket are different places, and a city-level federated post is
    not merged with a street-address review at the same point."""

    MAX_DECIMALS = 8

    def __init__(
        self,
        decimals: int,
        lat: float,
        lng: float,
        name: str = "",
        reviews: list[Review] | None = None,
    ) -> None:
        if not 1 <= decimals <= self.MAX_DECIMALS:
            raise ValueError(
                f"decimals must be between 1 and {self.MAX_DECIMALS} (got {decimals!r})"
            )
        self.decimals = decimals
        self.lat = lat
        self.lng = lng
        self.name_given = name
        self.reviews = reviews if reviews is not None else []
        self.key = self.place_key()

    def __eq__(self, other: object) -> bool:
        """Two Place objects are equal when they fall in the same place
        bucket (same key) — their raw coordinates may differ within the
        bucket. Comparing against a non-Place is NotImplemented (→ False)."""
        if not isinstance(other, Place):
            return NotImplemented
        return self.key == other.key

    def __hash__(self) -> int:
        """Places are value objects keyed by their bucket."""
        return hash(self.key)

    # ── place identity ──────────────────────────────────────────────────

    def _bucket(self, value: float) -> float:
        """Round to ``decimals`` places, half away from zero (like SQLite)."""
        quantum = Decimal(1).scaleb(-self.decimals)
        return float(Decimal(repr(value)).quantize(quantum, rounding=ROUND_HALF_UP))

    def place_key(self) -> str:
        """Key for this place, e.g. "37.7749,-122.4194:indian zayeka" — the
        bucketed coordinates, plus the normalized name when the place has
        one. Same format as the map UI's placeKey, so keys can be compared
        across the API boundary if ever needed."""
        d = self.decimals
        key = f"{self._bucket(self.lat):.{d}f},{self._bucket(self.lng):.{d}f}"
        norm = normalize_place_name(self.name_given)
        return f"{key}:{norm}" if norm else key

    def same_place_sql(
        self, lat_col: str, lng_col: str, name_col: str = "r.place_name"
    ) -> str:
        """SQL WHERE fragment matching rows of this place, against bound
        parameters (latitude, longitude) — plus the normalized name when the
        place has one — in that order::

            WHERE {place.same_place_sql("r.latitude", "r.longitude", "r.place_name")}
            -- params: (latitude, longitude) or (latitude, longitude, name)
        """
        d = self.decimals
        clause = (
            f"ROUND({lat_col}, {d}) = ROUND(?, {d}) "
            f"AND ROUND({lng_col}, {d}) = ROUND(?, {d})"
        )
        norm = normalize_place_name(self.name_given)
        if norm:
            clause += f" AND LOWER(TRIM({name_col})) = ?"
        return clause

    # ── DB access ───────────────────────────────────────────────────────

    async def reviews_at(self) -> list[Review]:
        """All reviews at this place (the bucket containing this object's
        coordinates — and, when the place has a name, only reviews with that
        same normalized name), with actor info, newest first."""
        db = await get_db()
        params: list[Any] = [self.lat, self.lng]
        norm = normalize_place_name(self.name_given)
        if norm:
            params.append(norm)
        rows = await db.execute(
            f"""SELECT r.*, a.username, a.display_name, a.actor_uri
               FROM reviews r JOIN actors a ON r.actor_id = a.id
               WHERE {self.same_place_sql("r.latitude", "r.longitude", "r.place_name")}
               ORDER BY r.created_at DESC""",
            params,
        )
        return [Review(dict(r)) for r in await rows.fetchall()]

    @property
    def name(self) -> str:
        """Most common non-empty place name among the reviews (mirrors the
        map UI's grouping in react-app/src/places.ts)."""
        counts: dict[str, int] = {}
        for r in self.reviews:
            name = (r["place_name"] or "").strip()
            if name:
                counts[name] = counts.get(name, 0) + 1
        return max(counts, key=lambda name: counts[name]) if counts else ""

    @property
    def address(self) -> str:
        """First non-empty place address among the reviews."""
        return next(
            (r["place_address"] for r in self.reviews if r["place_address"]), ""
        )

    @property
    def avg_rating(self) -> float | None:
        """Average rating of the *rated* reviews at this place, or None when
        there are none (federated posts without a rating are excluded)."""
        rated = [r["rating"] for r in self.reviews if r.get("has_rating", 1)]
        if not rated:
            return None
        return sum(rated) / len(rated)

    def review_by(self, actor_id: int) -> Review | None:
        """The actor's own review at this place, or None."""
        return next((r for r in self.reviews if r["actor_id"] == actor_id), None)

    async def add_review(
        self,
        actor: dict[str, Any],
        *,
        content: str,
        rating: int,
        place_name: str = "",
        place_address: str = "",
    ) -> Review:
        """Add the actor's review at this place. Enforces one review per
        actor per place — raises AlreadyReviewed when they already have one.
        The new review is appended to this object's ``reviews``."""
        existing = self.review_by(actor["id"])
        if existing is not None:
            raise AlreadyReviewed(existing)
        ap_id = f"{actor['actor_uri']}/review/{uuid.uuid4()}"
        review = await reviews.create(
            actor_id=actor["id"],
            ap_id=ap_id,
            content=content,
            rating=rating,
            latitude=self.lat,
            longitude=self.lng,
            place_name=place_name,
            place_address=place_address,
        )
        self.reviews.append(review)
        return review

    async def update_review(
        self,
        review_id: int,
        *,
        content: str,
        rating: int,
        place_name: str = "",
        place_address: str = "",
    ) -> Review | None:
        """Update a review of this place (kept at the place's coordinates).
        Returns the updated review, or None when the ID doesn't exist. The
        object's ``reviews`` list is kept in sync."""
        review = await reviews.by_id(review_id)
        if review is None:
            return None
        await review.save(
            content=content,
            rating=rating,
            latitude=self.lat,
            longitude=self.lng,
            place_name=place_name,
            place_address=place_address,
        )
        for i, r in enumerate(self.reviews):
            if r["id"] == review_id:
                self.reviews[i] = review
                break
        return review
