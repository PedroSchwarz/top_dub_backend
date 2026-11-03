import re
from typing import Annotated

from fastapi import APIRouter, Query

from app.jobs import jooble, linkedin
from app.jobs.links import search_links
from app.jobs.models import Experience, Job, JobFilters, JobSearchResponse, JobType, PostedWithin, Workplace

router = APIRouter(prefix="/jobs", tags=["jobs"])

ALL_SOURCES = ["linkedin", "jooble"]


def _dedupe_key(job: Job) -> str:
    def norm(s):
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    return norm(job.title) + "|" + norm(job.company)


@router.get("/search")
async def search_jobs(
    q: Annotated[str, Query(description="Keywords, e.g. 'python backend'")],
    location: str = "Dublin",
    workplace: Annotated[list[Workplace] | None, Query(description="Repeatable: onsite, remote, hybrid")] = None,
    posted_within: PostedWithin | None = None,
    experience: Annotated[list[Experience] | None, Query()] = None,
    job_type: Annotated[list[JobType] | None, Query()] = None,
    salary_min: Annotated[int | None, Query(description="Annual EUR; used by Jooble, added to Indeed link")] = None,
    radius_km: int | None = None,
    exclude: Annotated[str | None, Query(description="Comma list of words to drop from titles, e.g. 'lead'")] = None,
    sources: Annotated[str, Query(description="Comma list of: linkedin, jooble")] = ",".join(ALL_SOURCES),
    pages: Annotated[int, Query(ge=1, le=5)] = 1,
) -> JobSearchResponse:
    f = JobFilters(
        q=q,
        location=location,
        workplace=workplace or [],
        posted_within=posted_within,
        experience=experience or [],
        job_type=job_type or [],
        salary_min=salary_min,
        radius_km=radius_km,
    )
    wanted = [s.strip() for s in sources.split(",") if s.strip()]
    status: dict[str, str] = {}
    jobs: list[Job] = []

    if "linkedin" in wanted:
        try:
            found = await linkedin.search(f, pages)
            jobs.extend(found)
            status["linkedin"] = f"ok ({len(found)})"
        except linkedin.LinkedInError as e:
            status["linkedin"] = f"error: {e}"

    if "jooble" in wanted:
        if not jooble.enabled():
            status["jooble"] = "skipped: set JOOBLE_API_KEY"
        else:
            try:
                found = await jooble.search(f, pages)
                jobs.extend(found)
                status["jooble"] = f"ok ({len(found)})"
            except jooble.JoobleError as e:
                status["jooble"] = f"error: {e}"

    banned = [w.strip().lower() for w in (exclude or "").split(",") if w.strip()]
    seen = set()
    results = []
    for job in jobs:
        key = _dedupe_key(job)
        if key in seen or any(w in job.title.lower() for w in banned):
            continue
        seen.add(key)
        results.append(job)
    results.sort(key=lambda j: j.posted_at or "", reverse=True)

    return JobSearchResponse(
        filters=f, total=len(results), sources=status, search_links=search_links(f), results=results
    )
