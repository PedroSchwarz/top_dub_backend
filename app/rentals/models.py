from pydantic import BaseModel


class Listing(BaseModel):
    id: str
    source: str
    url: str
    address: str
    locality: str | None = None
    eircode: str | None = None
    property_type: str | None = None
    price_monthly: float | None = None
    beds: int | None = None
    baths: int | None = None
    ber: str | None = None
    agent: str | None = None
    is_private_landlord: bool = False
    description: str = ""
    features: list[str] = []
    deposit: float | None = None
    available_from: str | None = None
    photo: str | None = None
    # Every photo of the property, full size, cover photo first.
    photos: list[str] = []
    listed_at: str | None = None
    lat: float | None = None
    lon: float | None = None


class ScoreBreakdown(BaseModel):
    value: float | None = None
    location: float | None = None
    reviews: float | None = None
    perks: float | None = None


class RankedListing(BaseModel):
    rank: int
    score: float
    breakdown: ScoreBreakdown
    perks_found: list[str]
    distance_km: float | None = None
    transit_stops_nearby: int | None = None
    agent_rating: float | None = None
    agent_rating_count: int | None = None
    area_median_price: float | None = None
    listing: Listing


class RentalSearchResponse(BaseModel):
    total_scraped: int
    returned: int
    weights: dict[str, float]
    notes: list[str]
    results: list[RankedListing]
