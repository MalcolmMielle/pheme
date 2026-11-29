"""
Actor helpers — build ActivityPub JSON representations and handle
follow / accept flows.
"""

import uuid
from typing import Any

from app.models import Accept, Actor, Follow


def actor_to_ap(actor_row: dict[str, Any]) -> Actor:
    """Convert a database actor row to an ActivityPub Actor object."""
    return Actor(
        id=actor_row["actor_uri"],
        preferredUsername=actor_row["username"],
        name=actor_row["display_name"],
        summary=actor_row["summary"],
        inbox=actor_row["inbox_uri"],
        outbox=actor_row["outbox_uri"],
        followers=actor_row["followers_uri"],
        following=actor_row["following_uri"],
        publicKey={
            "id": f"{actor_row['actor_uri']}#main-key",
            "owner": actor_row["actor_uri"],
            "publicKeyPem": actor_row["public_key_pem"],
        },
    )


def build_follow_activity(
    follower_uri: str,
    target_actor_uri: str,
) -> Follow:
    """Build a Follow activity sent from follower to target.

    The object is the plain target URI string — the shape Mastodon and
    Pixelfed emit and expect (a dict object can be dropped by strict inbox
    validators). The id is unique per send: remote servers dedupe activities
    by id, so a deterministic id would make a re-follow (e.g. a follow-back
    after an unfollow) silently ignored on the remote side.
    """
    return Follow(
        id=f"{follower_uri}/follow/{uuid.uuid4()}",
        actor=follower_uri,
        object=target_actor_uri,
        to=[target_actor_uri],
    )


def build_accept_activity(
    target_actor_uri: str,
    follow_activity: dict[str, Any],
) -> Accept:
    """Build an Accept activity in response to a Follow."""
    follow_id = follow_activity.get("id", "")
    return Accept(
        id=f"{target_actor_uri}/accept/{follow_id.split('/')[-1]}",
        actor=target_actor_uri,
        object=follow_activity,
        to=[follow_activity.get("actor", "")],
    )
