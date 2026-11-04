"""LinkedIn public (logged-out) job search.

Uses the guest endpoint that powers infinite scroll on linkedin.com/jobs, which
returns HTML job cards, 10 per request. Keep page counts low: LinkedIn rate-limits
aggressively and answers with HTTP 429 when you overdo it.
"""

import re
from urllib.parse import urlsplit, urlunsplit

from bs4 import BeautifulSoup, NavigableString, Tag

from app import cache, http
from app.config import SEARCH_TTL
from app.jobs.links import linkedin_params
from app.jobs.models import Job, JobDetail, JobFilters

GUEST_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
POSTING_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"
PAGE_SIZE = 10


class LinkedInError(RuntimeError):
    pass


class JobNotFound(LinkedInError):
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


_BLOCK_TAGS = {"p", "div", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "section"}
_BULLET_RE = re.compile(r"^\s*[-•·*▪●◦–]\s+")
_REQUIREMENTS_RE = re.compile(
    r"(?i)requirement|qualification|skills|experience|about you|who you are|must have|nice to have|"
    r"what (you|we)\W*(ll|will|re|are)?\W*(need|bring|have|looking for)|you (have|bring|need)"
)
_RESPONSIBILITIES_RE = re.compile(
    r"(?i)responsibilit|duties|day[- ]to[- ]day|what you\W*(ll|will)? do|(the|your) role|key tasks"
)
_CRITERIA = {
    "seniority level": "seniority",
    "employment type": "employment_type",
    "job function": "job_function",
    "industries": "industries",
}


def html_to_lines(root: Tag) -> list[str]:
    """Flatten description markup into one paragraph or "• item" per line."""
    lines: list[str] = []
    current: list[str] = []

    def flush() -> None:
        text = " ".join("".join(current).split())
        current.clear()
        if text and text != "•":
            lines.append(_BULLET_RE.sub("• ", text))

    def walk(node: Tag) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                current.append(str(child))
            elif child.name == "br":
                flush()
            elif child.name == "li":
                flush()
                current.append("• ")
                walk(child)
                flush()
            elif child.name in _BLOCK_TAGS:
                flush()
                walk(child)
                flush()
            elif isinstance(child, Tag):
                walk(child)

    walk(root)
    flush()
    return lines


def sections(lines: list[str]) -> list[tuple[str, list[str]]]:
    """Pair each heading-like line with the bullet lines right after it."""
    found: list[tuple[str, list[str]]] = []
    heading: str | None = None
    for line in lines:
        if not line.startswith("• "):
            heading = line if len(line) <= 80 else None
        elif heading is not None:
            found.append((heading, []))
            heading = None
            found[-1][1].append(line[2:])
        elif found:
            found[-1][1].append(line[2:])
    return found


def parse_detail(posting_id: str, html: str) -> JobDetail:
    soup = BeautifulSoup(html, "html.parser")
    markup = soup.select_one(".show-more-less-html__markup")
    lines = html_to_lines(markup) if markup else []

    requirements: list[str] = []
    responsibilities: list[str] = []
    for heading, items in sections(lines):
        if _REQUIREMENTS_RE.search(heading):
            requirements.extend(items)
        elif _RESPONSIBILITIES_RE.search(heading):
            responsibilities.extend(items)

    criteria: dict[str, str] = {}
    for item in soup.select(".description__job-criteria-item"):
        label = _text(item, ".description__job-criteria-subheader")
        value = _text(item, ".description__job-criteria-text")
        if label and value and label.lower() in _CRITERIA:
            criteria[_CRITERIA[label.lower()]] = value

    flavors = [" ".join(x.get_text().split()) for x in soup.select(".topcard__flavor--bullet")]
    return JobDetail(
        id=f"linkedin:{posting_id}",
        url=f"https://www.linkedin.com/jobs/view/{posting_id}",
        title=_text(soup, ".top-card-layout__title"),
        company=_text(soup, ".topcard__org-name-link"),
        location=flavors[0] if flavors else None,
        description="\n".join(lines),
        requirements=requirements,
        responsibilities=responsibilities,
        applicants=_text(soup, ".num-applicants__caption"),
        posted_ago=_text(soup, ".posted-time-ago__text"),
        salary=_text(soup, ".compensation__salary"),
        **criteria,
    )


async def detail(posting_id: str) -> JobDetail:
    key = f"linkedin:job:{posting_id}"
    html = cache.get(key)
    if html is None:
        resp = await http.request("GET", POSTING_URL.format(id=posting_id), delay=2.0)
        if resp.status_code == 404:
            raise JobNotFound(f"LinkedIn has no job {posting_id} (it may have been taken down)")
        if resp.status_code == 429:
            raise LinkedInError("LinkedIn rate-limited the request (HTTP 429); try again later")
        if resp.status_code != 200:
            raise LinkedInError(f"LinkedIn returned HTTP {resp.status_code}")
        html = resp.text
        cache.set(key, html, SEARCH_TTL)
    return parse_detail(posting_id, html)
