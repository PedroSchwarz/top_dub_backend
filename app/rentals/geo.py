"""Geocoding (Nominatim) and transit-stop density (Overpass), both free OSM services.

Both have strict fair-use policies, so every result is cached for a month and
listings are geocoded at locality level (a few dozen lookups, not hundreds).
"""

import math

from app import cache, http
from app.config import BOT_UA, GEO_TTL

NOMINATIM = "https://nominatim.openstreetmap.org/search"
# Tried in order; the public instances are often overloaded, so mirrors act as a fallback.
OVERPASS_MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


async def geocode(query: str) -> tuple[float, float] | None:
    key = f"geo:{query.lower()}"
    cached = cache.get(key)
    if cached is not None:
        return tuple(cached) if cached else None

    resp = await http.request(
        "GET",
        NOMINATIM,
        params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "ie"},
        headers={"User-Agent": BOT_UA},
    )
    resp.raise_for_status()
    hits = resp.json()
    point = (float(hits[0]["lat"]), float(hits[0]["lon"])) if hits else None
    cache.set(key, list(point) if point else [], GEO_TTL)
    return point


# Greater Dublin bounding box (south, west, north, east).
DUBLIN_BBOX = "53.20,-6.55,53.65,-5.95"


async def _dublin_stops() -> list[list[float]] | None:
    """All Luas/DART/rail stops and bus stops in Dublin as [lat, lon, is_rail], fetched once a month."""
    cached = cache.get("transit:dublin")
    if cached is not None:
        return cached

    query = f"""
    [out:json][timeout:90];
    (
      node({DUBLIN_BBOX})[railway~"^(station|halt|tram_stop)$"];
      node({DUBLIN_BBOX})[highway=bus_stop];
    );
    out qt;
    """
    for url in OVERPASS_MIRRORS:
        try:
            resp = await http.request("POST", url, data={"data": query}, headers={"User-Agent": BOT_UA}, timeout=90)
            resp.raise_for_status()
            elements = resp.json()["elements"]
        except Exception:
            continue
        stops = [[e["lat"], e["lon"], 1 if "railway" in e.get("tags", {}) else 0] for e in elements if "lat" in e]
        cache.set("transit:dublin", stops, GEO_TTL)
        return stops
    return None


async def transit_stops_near(point: tuple[float, float], radius_m: int = 1000) -> int | None:
    """Weighted count of stops within `radius_m`: rail/tram stops count 5x a bus stop,
    since Luas and DART are the backbone of Dublin commuting."""
    stops = await _dublin_stops()
    if stops is None:
        return None
    radius_km = radius_m / 1000
    return sum(5 if rail else 1 for lat, lon, rail in stops if haversine_km(point, (lat, lon)) <= radius_km)
