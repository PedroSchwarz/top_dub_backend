from enum import StrEnum

from pydantic import BaseModel


class Workplace(StrEnum):
    onsite = "onsite"
    remote = "remote"
    hybrid = "hybrid"


class PostedWithin(StrEnum):
    day = "day"
    week = "week"
    month = "month"


class Experience(StrEnum):
    internship = "internship"
    entry = "entry"
    associate = "associate"
    mid_senior = "mid_senior"
    director = "director"
    executive = "executive"


class JobType(StrEnum):
    full_time = "full_time"
    part_time = "part_time"
    contract = "contract"
    temporary = "temporary"
    internship = "internship"


class JobFilters(BaseModel):
    q: str
    location: str = "Dublin"
    workplace: list[Workplace] = []
    posted_within: PostedWithin | None = None
    experience: list[Experience] = []
    job_type: list[JobType] = []
    salary_min: int | None = None
    radius_km: int | None = None


class Job(BaseModel):
    id: str
    source: str
    title: str
    company: str | None = None
    location: str | None = None
    url: str
    posted_at: str | None = None
    salary: str | None = None
    snippet: str | None = None
    job_type: str | None = None


class JobSearchResponse(BaseModel):
    filters: JobFilters
    total: int
    sources: dict[str, str]
    search_links: dict[str, str]
    results: list[Job]
