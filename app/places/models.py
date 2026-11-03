from enum import StrEnum

from pydantic import BaseModel


class PlaceRegion(StrEnum):
    dublin = "dublin"
    ireland = "ireland"


class PlaceCategory(StrEnum):
    history = "history"
    museum = "museum"
    nature = "nature"
    landmark = "landmark"
    experience = "experience"


class Place(BaseModel):
    id: str
    rank: int
    name: str
    category: PlaceCategory
    # dublin: in County Dublin; ireland: elsewhere in the Republic.
    region: PlaceRegion
    summary: str | None = None
    image: str | None = None
    lat: float | None = None
    lon: float | None = None
    # Straight-line distance from O'Connell Bridge.
    distance_km: float | None = None
    # Number of Wikipedia language editions with an article: the popularity signal.
    languages: int = 0
    # languages relative to the most-covered place in the catalogue (0–1).
    popularity: float = 0
    wikipedia_url: str
    maps_url: str | None = None


class PlacesResponse(BaseModel):
    region: PlaceRegion
    category: PlaceCategory | None
    total: int
    notes: list[str]
    results: list[Place]
