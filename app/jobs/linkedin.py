"""LinkedIn public (logged-out) job search.

Uses the guest endpoint that powers infinite scroll on linkedin.com/jobs, which
returns HTML job cards, 10 per request. Keep page counts low: LinkedIn rate-limits
aggressively and answers with HTTP 429 when you overdo it.
"""

from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup

from app import cache, http
from app.config import SEARCH_TTL
from app.jobs.links import linkedin_params
from app.jobs.models import Job, JobFilters

GUEST_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
PAGE_SIZE = 10


class LinkedInError(RuntimeError):
    pass


def _text(card, selector: str):
    el = card.select_one(selector)
    return " ".join(el.get_text().split()) if el else None


def parse_cards(html: str) -> list[Job]:
    jobs = []
    for card in BeautifulSoup(html, "html.parser").select("div.base-search-card"):
        urn = card.get("data-entity-urn", "")
        link = card.select_one("a.base-card__full-link")
        title = _text(card, ".base-search-card__title")
        if not (urn and link and title):
            continue
        # Drop tracking query params so the URL is stable.
        url = urlunsplit(urlsplit(link["href"])._replace(query=""))
        time_el = card.select_one("time")
        jobs.append(
            Job(
                id=f"linkedin:{urn.rsplit(':', 1)[-1]}",
                source="linkedin",
                title=title,
                company=_text(card, ".base-search-card__subtitle"),
                location=_text(card, ".job-search-card__location"),
                url=url,
                posted_at=time_el.get("datetime") if time_el else None,
                salary=_text(card, ".job-search-card__salary-info"),
            )
        )
    return jobs


async def search(f: JobFilters, pages: int = 1) -> list[Job]:
    params = linkedin_params(f)
    jobs: list[Job] = []
    for page in range(pages):
        page_params = {**params, "start": str(page * PAGE_SIZE)}
        key = "linkedin:" + "&".join(f"{k}={v}" for k, v in sorted(page_params.items()))
        html = cache.get(key)
        if html is None:
            resp = await http.request("GET", GUEST_URL, delay=2.0, params=page_params)
            if resp.status_code == 429:
                raise LinkedInError("LinkedIn rate-limited the request (HTTP 429); try again later")
            if resp.status_code != 200:
                raise LinkedInError(f"LinkedIn returned HTTP {resp.status_code}")
            html = resp.text
            cache.set(key, html, SEARCH_TTL)
        batch = parse_cards(html)
        jobs.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
    return jobs
