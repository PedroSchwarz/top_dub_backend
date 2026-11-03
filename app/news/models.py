from enum import StrEnum

from pydantic import BaseModel


class NewsScope(StrEnum):
    ireland = "ireland"
    dublin = "dublin"


class Article(BaseModel):
    id: str
    source: str
    title: str
    url: str
    summary: str | None = None
    # ISO 8601 in UTC, e.g. "2026-11-03T17:24:49+00:00".
    published_at: str | None = None
    image: str | None = None
    category: str | None = None
    # True when the headline, summary or section mentions Dublin or one of its areas.
    dublin: bool = False


class NewsResponse(BaseModel):
    scope: NewsScope
    total: int
    # Per-feed status, e.g. {"rte": "ok (30)", "irishexaminer": "error: HTTP 503"}.
    sources: dict[str, str]
    results: list[Article]
