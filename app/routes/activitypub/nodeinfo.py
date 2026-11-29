"""NodeInfo 2.1 endpoints — instance metadata for fediverse crawlers.

``GET /.well-known/nodeinfo`` is the discovery document: it links to the
schema version this server speaks. ``GET /nodeinfo/2.1`` is the document
itself. Fediverse directories (fediverse.observer, FediDB, "pick an
instance" pages) poll these to list this server next to Mastodon, Pixelfed
and friends — without them the instance is invisible to those lists.
"""

import importlib.metadata
import tomllib
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.config import config
from app.db import count_local_users
from app.reviews import reviews

router = APIRouter()

NODEINFO_REL = "http://nodeinfo.diaspora.software/ns/schema/2.1"
REPOSITORY = "https://forge.mielle.dev/MielleLabs/pheme"
HOMEPAGE = "https://pheme.miellelabs.ch"
DESCRIPTION = (
    "Pheme — a federated review website using ActivityPub — "
    "like Google Maps, but decentralized"
)


def _software_version() -> str:
    """Pheme's version: the installed package metadata, falling back to the
    repo's pyproject.toml in a source checkout that isn't installed."""
    try:
        return importlib.metadata.version("pheme-reviews")
    except importlib.metadata.PackageNotFoundError:
        pass
    pyproject = Path(__file__).resolve().parents[3] / "pyproject.toml"
    try:
        with pyproject.open("rb") as fh:
            return str(tomllib.load(fh)["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "unknown"


@router.get("/.well-known/nodeinfo")
async def nodeinfo_discovery() -> JSONResponse:
    """NodeInfo discovery document — points crawlers at our 2.1 document."""
    return JSONResponse(
        {
            "links": [
                {
                    "rel": NODEINFO_REL,
                    "href": f"{config.base_url}/nodeinfo/2.1",
                }
            ]
        }
    )


@router.get("/nodeinfo/2.1")
async def nodeinfo_21() -> JSONResponse:
    """NodeInfo 2.1 document — software, protocols, services, registration
    policy and usage stats.

    ``localPosts`` counts reviews by local actors; ``activeMonth`` /
    ``activeHalfyear`` count local actors with a review inside the window
    (the closest proxy for "active users" — we don't track logins).
    """
    return JSONResponse(
        {
            "version": "2.1",
            "software": {
                "name": "pheme",
                "version": _software_version(),
                "repository": REPOSITORY,
                "homepage": HOMEPAGE,
            },
            "protocols": ["activitypub"],
            "services": {"inbound": [], "outbound": []},
            "openRegistrations": config.registration_mode == "open",
            "usage": {
                "users": {
                    "total": await count_local_users(),
                    "activeMonth": await reviews.count_active_local_actors(30),
                    "activeHalfyear": await reviews.count_active_local_actors(180),
                },
                "localPosts": await reviews.count_local(),
                "localComments": 0,
            },
            "metadata": {
                "nodeName": config.domain,
                "nodeDescription": DESCRIPTION,
            },
        }
    )
