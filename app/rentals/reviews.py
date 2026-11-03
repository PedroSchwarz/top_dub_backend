"""Letting-agent ratings from Google Places (optional; needs GOOGLE_PLACES_API_KEY).

There are no public reviews of individual rental units in Ireland, so the
closest useful signal is how tenants rate the agent managing the property.
"""

from app import cache, http
from app.config import GEO_TTL, GOOGLE_PLACES_API_KEY

PLACES_URL = "https://places.googleapis.com/v1/places:searchText"


def enabled() -> bool:
    return bool(GOOGLE_PLACES_API_KEY)


async def agent_rating(agent: str) -> tuple[float, int] | None:
    """Return (rating, review_count) for a letting agent in Dublin, or None."""
    if not enabled() or not agent:
        return None
    key = f"places:{agent.lower()}"
    cached = cache.get(key)
    if cached is not None:
        return tuple(cached) if cached else None

    try:
        resp = await http.request(
            "POST",
            PLACES_URL,
            delay=0.1,
            json={"textQuery": f"{agent} Dublin Ireland", "maxResultCount": 1},
            headers={
                "X-Goog-Api-Key": GOOGLE_PLACES_API_KEY,
                "X-Goog-FieldMask": "places.displayName,places.rating,places.userRatingCount",
            },
        )
        resp.raise_for_status()
        places = resp.json().get("places") or []
    except Exception:
        return None
    hit = places[0] if places else {}
    result = (hit["rating"], hit.get("userRatingCount", 0)) if "rating" in hit else None
    cache.set(key, list(result) if result else [], GEO_TTL)
    return result
