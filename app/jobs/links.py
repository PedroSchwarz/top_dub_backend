"""Pre-filled search URLs for sites that block scraping, so you can click straight through."""

import re
from urllib.parse import quote, urlencode

from app.jobs.models import JobFilters, JobType, PostedWithin, Workplace

DAYS = {PostedWithin.day: 1, PostedWithin.week: 7, PostedWithin.month: 30}

LINKEDIN_TPR = {PostedWithin.day: "r86400", PostedWithin.week: "r604800", PostedWithin.month: "r2592000"}
LINKEDIN_WT = {Workplace.onsite: "1", Workplace.remote: "2", Workplace.hybrid: "3"}
LINKEDIN_E = {"internship": "1", "entry": "2", "associate": "3", "mid_senior": "4", "director": "5", "executive": "6"}
LINKEDIN_JT = {"full_time": "F", "part_time": "P", "contract": "C", "temporary": "T", "internship": "I"}
INDEED_JT = {
    JobType.full_time: "fulltime",
    JobType.part_time: "parttime",
    JobType.contract: "contract",
    JobType.temporary: "temporary",
    JobType.internship: "internship",
}


def linkedin_params(f: JobFilters) -> dict[str, str]:
    params = {"keywords": f.q, "location": f"{f.location}, Ireland"}
    if f.posted_within:
        params["f_TPR"] = LINKEDIN_TPR[f.posted_within]
    if f.workplace:
        params["f_WT"] = ",".join(LINKEDIN_WT[w] for w in f.workplace)
    if f.experience:
        params["f_E"] = ",".join(LINKEDIN_E[e.value] for e in f.experience)
    if f.job_type:
        params["f_JT"] = ",".join(LINKEDIN_JT[j.value] for j in f.job_type)
    if f.radius_km:
        params["distance"] = str(round(f.radius_km / 1.609))  # LinkedIn uses miles
    return params


def _slug(text: str) -> str:
    return quote(re.sub(r"\s+", "-", text.strip().lower()))


def search_links(f: JobFilters) -> dict[str, str]:
    indeed = {"q": f.q, "l": f.location}
    if f.posted_within:
        indeed["fromage"] = str(DAYS[f.posted_within])
    if len(f.job_type) == 1:
        indeed["jt"] = INDEED_JT[f.job_type[0]]
    if f.radius_km:
        indeed["radius"] = str(f.radius_km)
    if f.salary_min:
        indeed["q"] = f"{f.q} €{f.salary_min:,}"
    if Workplace.remote in f.workplace and len(f.workplace) == 1:
        indeed["q"] += " remote"

    stepstone_path = f"/jobs/{_slug(f.q)}/in-{_slug(f.location)}"
    return {
        "linkedin": "https://www.linkedin.com/jobs/search/?" + urlencode(linkedin_params(f)),
        "indeed": "https://ie.indeed.com/jobs?" + urlencode(indeed),
        "irishjobs": "https://www.irishjobs.ie" + stepstone_path,
        "jobs_ie": "https://www.jobs.ie" + stepstone_path,
        "glassdoor": "https://www.glassdoor.ie/Job/jobs.htm?"
        + urlencode({"sc.keyword": f.q, "locKeyword": f.location}),
    }
