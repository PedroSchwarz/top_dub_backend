import asyncio
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.config import DEFAULT_TARGET
from app.rentals import geo, myhome, reviews, scoring
from app.rentals.models import Listing, RankedListing, RentalSearchResponse, ScoreBreakdown

router = APIRouter(prefix="/rentals", tags=["rentals"])


_DISTRICT_RE = re.compile(r"\bDublin\s*(\d{1,2}w?)\b", re.I)


def _area(listing: Listing) -> str | None:
    """The place name to geocode. Agent-made labels like 'North City Centre' geocode
    badly, so fall back to the postal district ('Dublin 1') for those."""
    loc = listing.locality
    district = _DISTRICT_RE.search(listing.address)
    if district and (not loc or "centre" in loc.lower() or "center" in loc.lower()):
        return f"Dublin {district.group(1).upper()}"
    return loc


def _split(csv: str | None) -> list[str]:
    return [s.strip().lower() for s in (csv or "").split(",") if s.strip()]


async def _resolve_target(target: str | None, lat: float | None, lon: float | None) -> tuple[float, float]:
    if lat is not None and lon is not None:
        return lat, lon
    if target:
        point = await geo.geocode(f"{target}, Dublin, Ireland") or await geo.geocode(target)
        if point is None:
            raise HTTPException(400, f"Could not geocode target '{target}'")
        return point
    return DEFAULT_TARGET


@router.get("/search")
async def search_rentals(
    min_price: Annotated[int | None, Query(description="Min monthly rent (EUR)")] = None,
    max_price: Annotated[int | None, Query(description="Max monthly rent (EUR)")] = None,
    min_beds: int | None = None,
    max_beds: int | None = None,
    property_type: Annotated[str | None, Query(description="e.g. 'apartment' or 'house'")] = None,
    must_have: Annotated[str | None, Query(description=f"Comma list of perks: {', '.join(scoring.PERKS)}")] = None,
    target: Annotated[str | None, Query(description="Where you commute to, e.g. 'Barrow Street'")] = None,
    target_lat: float | None = None,
    target_lon: float | None = None,
    w_value: Annotated[float, Query(ge=0)] = 0.35,
    w_location: Annotated[float, Query(ge=0)] = 0.35,
    w_reviews: Annotated[float, Query(ge=0)] = 0.1,
    w_perks: Annotated[float, Query(ge=0)] = 0.2,
    pages: Annotated[int, Query(ge=1, le=10, description="Search pages to scrape (20 listings each)")] = 2,
    details: Annotated[bool, Query(description="Fetch each listing page for description/perks (slower)")] = True,
    transit: Annotated[bool, Query(description="Score nearby Luas/DART/bus stops via OpenStreetMap")] = True,
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
) -> RentalSearchResponse:
    notes: list[str] = []
    try:
        listings = await myhome.search(pages, min_price, max_price, min_beds, max_beds, details)
    except myhome.ScrapeError as e:
        raise HTTPException(502, str(e)) from e
    total = len(listings)

    if property_type:
        listings = [x for x in listings if property_type.lower() in (x.property_type or "").lower()]

    perks_by_id = {x.id: scoring.find_perks(x) for x in listings}
    required = _split(must_have)
    unknown = [p for p in required if p not in scoring.PERKS]
    if unknown:
        raise HTTPException(400, f"Unknown perks {unknown}; choose from {list(scoring.PERKS)}")
    if required:
        if not details:
            notes.append("must_have filtering is unreliable with details=false (no descriptions)")
        listings = [x for x in listings if all(p in perks_by_id[x.id] for p in required)]

    target_point = await _resolve_target(target, target_lat, target_lon)

    areas = {x.id: _area(x) for x in listings}
    localities = sorted({a for a in areas.values() if a})
    points: dict[str, tuple[float, float] | None] = {}
    for loc in localities:  # sequential on purpose: Nominatim allows 1 req/s
        points[loc] = await geo.geocode(f"{loc}, County Dublin, Ireland")

    stops: dict[str, int | None] = {}
    if transit:
        for loc, point in points.items():
            stops[loc] = await geo.transit_stops_near(point) if point else None

    agents = sorted({x.agent for x in listings if x.agent and not x.is_private_landlord})
    ratings = dict(zip(agents, await asyncio.gather(*(reviews.agent_rating(a) for a in agents)), strict=False))
    if not reviews.enabled():
        notes.append("Set GOOGLE_PLACES_API_KEY to score letting-agent reviews; reviews weight ignored")
    notes.append("Location is scored at locality level (MyHome doesn't expose exact coordinates)")

    medians = scoring.median_prices(listings)
    weights = {"value": w_value, "location": w_location, "reviews": w_reviews, "perks": w_perks}

    ranked: list[RankedListing] = []
    for x in listings:
        area = areas[x.id] or ""
        point = points.get(area)
        if point:
            x = x.model_copy(update={"lat": point[0], "lon": point[1]})
        distance = round(geo.haversine_km(point, target_point), 2) if point else None
        rating = ratings.get(x.agent or "")
        median = medians.get(x.beds)
        breakdown = ScoreBreakdown(
            value=scoring.value_score(x.price_monthly, median),
            location=scoring.location_score(distance, stops.get(area)),
            reviews=scoring.reviews_score(*rating) if rating else None,
            perks=scoring.perks_score(perks_by_id[x.id], x.ber) if details else None,
        )
        ranked.append(
            RankedListing(
                rank=0,
                score=round(scoring.combine(breakdown.model_dump(), weights), 4),
                breakdown=ScoreBreakdown(**{k: round(v, 3) if v is not None else None for k, v in breakdown}),
                perks_found=perks_by_id[x.id],
                distance_km=distance,
                transit_stops_nearby=stops.get(area),
                agent_rating=rating[0] if rating else None,
                agent_rating_count=rating[1] if rating else None,
                area_median_price=median,
                listing=x,
            )
        )

    ranked.sort(key=lambda r: r.score, reverse=True)
    for i, r in enumerate(ranked, 1):
        r.rank = i

    return RentalSearchResponse(
        total_scraped=total,
        returned=min(limit, len(ranked)),
        weights=weights,
        notes=notes,
        results=ranked[:limit],
    )
