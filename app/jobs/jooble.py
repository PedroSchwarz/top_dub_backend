"""Jooble aggregator API (optional; free key from https://jooble.org/api/about).

Jooble aggregates Irish boards (including some IrishJobs/Indeed postings), so it
fills the gap left by the sites that block scraping.
"""

from app import http
from app.config import JOOBLE_API_KEY, JOOBLE_API_URL
from app.jobs.models import Job, JobFilters, Workplace


class JoobleError(RuntimeError):
    pass


def enabled() -> bool:
    return bool(JOOBLE_API_KEY)


async def search(f: JobFilters, pages: int = 1) -> list[Job]:
    keywords = f.q + (" remote" if f.workplace == [Workplace.remote] else "")
    jobs: list[Job] = []
    for page in range(1, pages + 1):
        body = {"keywords": keywords, "location": f"{f.location}, Ireland", "page": str(page)}
        if f.radius_km:
            body["radius"] = str(f.radius_km)
        if f.salary_min:
            body["salary"] = str(f.salary_min)
        resp = await http.request("POST", JOOBLE_API_URL.rstrip("/") + "/" + JOOBLE_API_KEY, delay=0.5, json=body)
        if resp.status_code != 200:
            raise JoobleError(f"Jooble returned HTTP {resp.status_code}")
        items = resp.json().get("jobs") or []
        jobs.extend(
            Job(
                id=f"jooble:{x.get('id')}",
                source="jooble",
                title=x.get("title") or "",
                company=x.get("company") or None,
                location=x.get("location") or None,
                url=x.get("link") or "",
                posted_at=x.get("updated"),
                salary=x.get("salary") or None,
                snippet=x.get("snippet") or None,
                job_type=x.get("type") or None,
            )
            for x in items
        )
        if not items:
            break
    return jobs
