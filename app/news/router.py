import asyncio
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.news import feeds
from app.news.models import Article, NewsResponse, NewsScope

router = APIRouter(prefix="/news", tags=["news"])


def _title_key(a: Article) -> str:
    return re.sub(r"[^a-z0-9]", "", a.title.lower())


@router.get("")
async def latest_news(
    scope: Annotated[
        NewsScope, Query(description="ireland: everything; dublin: only Dublin stories")
    ] = NewsScope.ireland,
    q: Annotated[str | None, Query(description="Only stories whose title or summary contains this text")] = None,
    sources: Annotated[str, Query(description=f"Comma list of: {', '.join(feeds.FEEDS)}")] = ",".join(feeds.FEEDS),
    limit: Annotated[int, Query(ge=1, le=200)] = 60,
) -> NewsResponse:
    wanted = [s.strip() for s in sources.split(",") if s.strip()]
    unknown = [s for s in wanted if s not in feeds.FEEDS]
    if unknown:
        raise HTTPException(400, f"Unknown sources {unknown}; choose from {list(feeds.FEEDS)}")

    # Different hosts, so the per-host rate limiter lets these run in parallel.
    outcomes = await asyncio.gather(*(feeds.fetch(s) for s in wanted), return_exceptions=True)

    status: dict[str, str] = {}
    articles: list[Article] = []
    for source, outcome in zip(wanted, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            status[source] = f"error: {outcome}"
        else:
            status[source] = f"ok ({len(outcome)})"
            articles.extend(outcome)

    if wanted and not articles and all(v.startswith("error") for v in status.values()):
        raise HTTPException(502, "No news feed could be read: " + "; ".join(f"{k} {v}" for k, v in status.items()))

    needle = (q or "").strip().lower()
    seen: set[str] = set()
    results = []
    # Newest first; undated stories go last.
    for a in sorted(articles, key=lambda a: a.published_at or "", reverse=True):
        key = _title_key(a)
        if key in seen:
            continue
        if scope == NewsScope.dublin and not a.dublin:
            continue
        if needle and needle not in f"{a.title} {a.summary or ''}".lower():
            continue
        seen.add(key)
        results.append(a)

    return NewsResponse(scope=scope, total=len(results[:limit]), sources=status, results=results[:limit])
