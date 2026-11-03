from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.config import DEFAULT_TARGET
from app.places import wiki
from app.places.catalog import CATALOG
from app.places.models import Place, PlaceCategory, PlaceRegion, PlacesResponse
from app.rentals.geo import haversine_km

router = APIRouter(prefix="/places", tags=["places"])


def rank_places(
    catalog: list[tuple[str, PlaceCategory, PlaceRegion]],
    found: dict[str, dict],
    region: PlaceRegion,
    category: PlaceCategory | None,
) -> list[Place]:
    """Most-covered first. Popularity is relative to the best-known place in the whole catalogue,
    so a score means the same thing whichever filter is applied."""
    top = max((d.get("languages", 0) for d in found.values()), default=0) or 1
    places = []
    for title, cat, reg in catalog:
        d = found.get(title)
        if d is None:
            continue
        # "ireland" is the whole country, Dublin included.
        if (region == PlaceRegion.dublin and reg != PlaceRegion.dublin) or (category and cat != category):
            continue
        lat, lon = d.get("lat"), d.get("lon")
        places.append(
            Place(
                id=d.get("qid") or title,
                rank=0,
                name=title.split(",")[0].replace(" (Ireland)", ""),
                category=cat,
                region=reg,
                summary=d.get("summary"),
                image=d.get("image"),
                lat=lat,
                lon=lon,
                distance_km=round(haversine_km(DEFAULT_TARGET, (lat, lon)), 1) if lat is not None else None,
                languages=d.get("languages", 0),
                popularity=round(d.get("languages", 0) / top, 3),
                wikipedia_url=d["url"],
                maps_url=f"https://www.google.com/maps/search/?api=1&query={lat},{lon}" if lat is not None else None,
            )
        )
    places.sort(key=lambda p: (-p.languages, p.name))
    for i, p in enumerate(places, 1):
        p.rank = i
    return places


@router.get("")
async def top_places(
    region: Annotated[PlaceRegion, Query(description="dublin: County Dublin; ireland: the whole country")] = (
        PlaceRegion.dublin
    ),
    category: PlaceCategory | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> PlacesResponse:
    titles = [title for title, _, _ in CATALOG]
    try:
        found = await wiki.details(titles)
    except wiki.WikiError as e:
        raise HTTPException(502, str(e)) from e

    results = rank_places(CATALOG, found, region, category)[:limit]
    notes = [
        "Ranked by how many Wikipedia language editions cover each place, a proxy for international fame.",
        "Summaries and photos come from Wikipedia (CC BY-SA); open wikipedia_url for the full article.",
    ]
    missing = [t for t in titles if t not in found]
    if missing:
        notes.append(f"No Wikipedia article found for: {', '.join(missing)}")
    return PlacesResponse(region=region, category=category, total=len(results), notes=notes, results=results)
