"""MyHome.ie scraper.

MyHome renders pages with Angular SSR and embeds the full API response in a
`<script id="ng-state">` JSON blob, so we parse that instead of the HTML.
"""

import asyncio
import json
import re
from typing import Any
from urllib.parse import urlencode

from app import cache, http
from app.config import SEARCH_TTL
from app.rentals.models import Listing

BASE = "https://www.myhome.ie"
_STATE_RE = re.compile(r'<script id="ng-state" type="application/json">(.*?)</script>', re.S)
_PRICE_RE = re.compile(r"€\s*([\d,]+(?:\.\d+)?)\s*/\s*(month|week)", re.I)


class ScrapeError(RuntimeError):
    pass


def parse_state(html: str) -> dict[str, Any]:
    m = _STATE_RE.search(html)
    if not m:
        raise ScrapeError("MyHome page has no ng-state blob (layout changed or request blocked)")
    return json.loads(m.group(1))


def _resolver(state: dict[str, Any], prefix: str) -> dict[str, Any]:
    for key, value in state.items():
        if key.startswith(prefix):
            return value
    raise ScrapeError(f"MyHome state has no {prefix} entry")


def parse_price(text: str | None) -> float | None:
    if not text:
        return None
    m = _PRICE_RE.search(text)
    if not m:
        return None
    amount = float(m.group(1).replace(",", ""))
    return round(amount * 52 / 12, 2) if m.group(2).lower() == "week" else amount


def guess_locality(address: str) -> str | None:
    """'The Maples, Stillorgan, Dublin' -> 'Stillorgan'; '12 Main St, Dublin 8' -> 'Dublin 8'."""
    parts = [p.strip() for p in address.split(",") if p.strip()]
    if not parts:
        return None
    if re.fullmatch(r"(?i)dublin\s*\d+w?", parts[-1]) or len(parts) == 1:
        return parts[-1]
    return parts[-2]


def photo_urls(*sources: Any) -> list[str]:
    """Merge photo lists (plain URLs or {"Url": ...} dicts), keeping order and dropping duplicates."""
    urls: list[str] = []
    for source in sources:
        for x in source or []:
            url = x.get("Url") if isinstance(x, dict) else x
            if isinstance(url, str) and url.startswith("http") and url not in urls:
                urls.append(url)
    return urls


def listing_from_search(item: dict[str, Any]) -> Listing:
    address = item.get("DisplayAddress") or item.get("Address") or ""
    return Listing(
        id=f"myhome:{item['PropertyId']}",
        source="myhome",
        url=BASE + (item.get("SeoUrl") or item.get("BrochureUrl") or ""),
        address=address,
        locality=guess_locality(address),
        property_type=item.get("PropertyType"),
        price_monthly=parse_price(item.get("PriceAsString")),
        beds=item.get("NumberOfBeds"),
        baths=item.get("NumberOfBathrooms"),
        ber=item.get("BerRating") or None,
        agent=item.get("GroupName") or None,
        is_private_landlord=bool(item.get("IsPrivateLandlord")),
        photo=item.get("MainPhotoWeb") or item.get("MainPhoto"),
        photos=photo_urls([item.get("MainPhoto")], item.get("Photos")),
        listed_at=item.get("ActivatedOn") or item.get("CreatedOnDate"),
    )


def parse_search(html: str) -> dict[str, Any]:
    result = _resolver(parse_state(html), "SEARCH_RESOLVER:")
    return {
        "total": result.get("ResultCount", 0),
        "page_size": result.get("PageSize", 20),
        "listings": [listing_from_search(x) for x in result.get("SearchResults") or [] if x.get("PropertyId")],
    }


def enrich_from_brochure(listing: Listing, html: str) -> Listing:
    brochure = _resolver(parse_state(html), "BROCHURE_RESOLVER:").get("Brochure") or {}
    prop = brochure.get("Property") or {}
    price = prop.get("Price") or {}
    description = "\n\n".join(
        c.get("Content") or "" for c in prop.get("BrochureContent") or [] if c.get("ContentType") == "Description"
    )
    return listing.model_copy(
        update={
            "description": description.strip(),
            "features": brochure.get("Features") or [],
            "locality": prop.get("LocalityName") or listing.locality,
            "eircode": prop.get("Eircode") or None,
            "price_monthly": price.get("MinMonthlyRentalPrice") or listing.price_monthly,
            "deposit": price.get("Deposit"),
            "available_from": (price.get("AvailableOn") or "")[:10] or None,
            "property_type": prop.get("PropertyType") or listing.property_type,
            "photos": photo_urls(listing.photos, prop.get("Photos"), prop.get("Images")),
        }
    )


async def _get_html(url: str) -> str:
    cached = cache.get(f"html:{url}")
    if cached is not None:
        return cached
    resp = await http.request("GET", url)
    if resp.status_code != 200:
        raise ScrapeError(f"MyHome returned HTTP {resp.status_code} for {url}")
    cache.set(f"html:{url}", resp.text, SEARCH_TTL)
    return resp.text


def search_url(
    page: int,
    min_price: int | None = None,
    max_price: int | None = None,
    min_beds: int | None = None,
    max_beds: int | None = None,
) -> str:
    params = {
        "minprice": min_price,
        "maxprice": max_price,
        "minbeds": min_beds,
        "maxbeds": max_beds,
        "page": page if page > 1 else None,
    }
    query = urlencode({k: v for k, v in params.items() if v is not None})
    return f"{BASE}/rentals/dublin/property-to-rent" + (f"?{query}" if query else "")


async def search(
    pages: int = 2,
    min_price: int | None = None,
    max_price: int | None = None,
    min_beds: int | None = None,
    max_beds: int | None = None,
    details: bool = True,
) -> list[Listing]:
    listings: list[Listing] = []
    for page in range(1, pages + 1):
        parsed = parse_search(await _get_html(search_url(page, min_price, max_price, min_beds, max_beds)))
        listings.extend(parsed["listings"])
        if page * parsed["page_size"] >= parsed["total"]:
            break

    if details:

        async def enrich(listing: Listing) -> Listing:
            try:
                return enrich_from_brochure(listing, await _get_html(listing.url))
            except ScrapeError:
                return listing

        listings = list(await asyncio.gather(*(enrich(x) for x in listings)))
    return listings
