"""
ActivityPub data models.

These Pydantic models represent the core ActivityStreams 2.0 objects used
for federation.  Every object has an `id` (its canonical URI), a `type`
(one of the ActivityStreams types), and optional standard properties.

Key ActivityPub concepts used here:

  Actor
    A user or server on the network.  Every actor has:
      - inbox   — where other servers POST activities *to* this actor
      - outbox  — where this actor's activities are published
      - followers / following — collections of actor URIs

  Review (extends Note)
    A piece of content with location metadata.  We use a Note with extra
    fields (latitude, longitude, rating, placeName) so it stays
    compatible with existing ActivityPub implementations.

  Create (Activity)
    Wraps a new Review.  When Alice creates a review, her server sends
    a `Create` activity whose `object` is the Review, to every follower's
    inbox.

  Follow / Accept
    Standard ActivityPub follow flow: server A sends Follow, server B
    replies with Accept (or Reject).

Federation flow in one picture:

  Alice@A creates review ─► stored in A's DB
       │
       ▼
  A looks up Alice's followers → [Bob@B, Carol@C]
       │
       ▼
  A signs a Create+Review with Alice's private key
       │
       ▼
  A POSTs to B's /actor/Bob/inbox   ─► B verifies signature, stores review
  A POSTs to C's /actor/Carol/inbox ─► C verifies signature, stores review
"""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

# JSON-LD context every ActivityPub payload must carry: some servers
# (Pixelfed) reject activities whose top level has no @context.
AP_CONTEXT = "https://www.w3.org/ns/activitystreams"


# ── helpers ────────────────────────────────────────────────────────────


def _now() -> str:
    """ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


# ── base ActivityStreams object ─────────────────────────────────────────


class ASObject(BaseModel):
    """Minimal ActivityStreams 2.0 object."""

    model_config = ConfigDict(populate_by_name=True)

    # Serialised as "@context" (dump with by_alias=True).
    context: str = Field(default=AP_CONTEXT, alias="@context")
    id: str
    type: str
    published: str = Field(default_factory=_now)


# ── Actor ───────────────────────────────────────────────────────────────


class Actor(ASObject):
    """An ActivityPub Actor (Person or Service)."""

    type: str = "Person"
    preferredUsername: str
    name: str = ""
    summary: str = ""
    inbox: str
    outbox: str
    followers: str
    following: str
    # Pheme auto-accepts every Follow in the inbox — advertise that
    # explicitly: some servers (Pixelfed) treat a *missing*
    # manuallyApprovesFollowers as locked/private.
    manuallyApprovesFollowers: bool = False
    publicKey: dict[str, str] = Field(default_factory=dict)

    # Used internally — not serialised to JSON-ld.
    model_config = ConfigDict(populate_by_name=True, extra="allow")


# ── Activities ──────────────────────────────────────────────────────────


class Activity(ASObject):
    """Base Activity — relates an actor, an object, and (optionally) a target."""

    actor: str  # URI of the actor performing the activity
    # The inner object: a dict (Review, wrapped activity) or a plain URI
    # string — a Follow's object is the target actor URI, the shape
    # Mastodon/Pixelfed emit and expect.
    object: dict[str, Any] | str
    to: list[str] = Field(default_factory=list)  # audience
    cc: list[str] = Field(default_factory=list)


class Follow(Activity):
    type: str = "Follow"


class Accept(Activity):
    type: str = "Accept"
