from urllib.parse import parse_qs, urlsplit

from app.jobs import linkedin
from app.jobs.links import search_links
from app.jobs.models import Experience, JobFilters, JobType, PostedWithin, Workplace

CARD_HTML = """
<li><div class="base-card base-search-card job-search-card" data-entity-urn="urn:li:jobPosting:123">
  <a class="base-card__full-link" href="https://ie.linkedin.com/jobs/view/python-dev-123?position=1&amp;refId=x"></a>
  <div class="base-search-card__info">
    <h3 class="base-search-card__title">  Python Developer </h3>
    <h4 class="base-search-card__subtitle"><a>Acme</a></h4>
    <span class="job-search-card__location">Dublin, County Dublin, Ireland</span>
    <span class="job-search-card__salary-info">€60,000 - €70,000</span>
    <time class="job-search-card__listdate" datetime="2026-11-01">2 days ago</time>
  </div>
</div></li>
<li><div class="base-search-card"></div></li>
"""


def test_parse_linkedin_cards():
    [job] = linkedin.parse_cards(CARD_HTML)
    assert job.id == "linkedin:123"
    assert job.title == "Python Developer"
    assert job.company == "Acme"
    assert job.url == "https://ie.linkedin.com/jobs/view/python-dev-123"
    assert job.posted_at == "2026-11-01"
    assert job.salary == "€60,000 - €70,000"


POSTING_HTML = """
<section class="top-card-layout">
  <h2 class="top-card-layout__title">Python Developer</h2>
  <a class="topcard__org-name-link">  Acme </a>
  <span class="topcard__flavor topcard__flavor--bullet"> Dublin, County Dublin, Ireland </span>
  <span class="posted-time-ago__text">1 day ago</span>
  <figcaption class="num-applicants__caption">66 applicants</figcaption>
</section>
<div class="show-more-less-html__markup">
  <p>Senior <strong>Python</strong> Developer</p><p><br/></p>
  <p><strong>Key Responsibilities</strong></p><ul><li>Build APIs.</li><li>Review <em>code</em>.</li></ul>
  <p><strong>What you'll bring:</strong></p><ul><li>5+ years of Python.</li></ul>
  <p>- FastAPI or Django</p>
  <p><strong>Benefits</strong></p><ul><li>Pension</li></ul>
</div>
<ul class="description__job-criteria-list">
  <li class="description__job-criteria-item">
    <h3 class="description__job-criteria-subheader"> Seniority level </h3>
    <span class="description__job-criteria-text"> Mid-Senior level </span>
  </li>
  <li class="description__job-criteria-item">
    <h3 class="description__job-criteria-subheader">Employment type</h3>
    <span class="description__job-criteria-text">Full-time</span>
  </li>
</ul>
"""


def test_parse_linkedin_posting():
    d = linkedin.parse_detail("123", POSTING_HTML)
    assert d.id == "linkedin:123"
    assert d.url == "https://www.linkedin.com/jobs/view/123"
    assert (d.title, d.company, d.location) == ("Python Developer", "Acme", "Dublin, County Dublin, Ireland")
    assert d.description.splitlines()[:4] == [
        "Senior Python Developer",
        "Key Responsibilities",
        "• Build APIs.",
        "• Review code.",
    ]
    assert d.responsibilities == ["Build APIs.", "Review code."]
    assert d.requirements == ["5+ years of Python.", "FastAPI or Django"]
    assert (d.seniority, d.employment_type, d.job_function) == ("Mid-Senior level", "Full-time", None)
    assert (d.applicants, d.posted_ago) == ("66 applicants", "1 day ago")


def test_job_detail_rejects_unknown_ids():
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app).get("/jobs/indeed:1").status_code == 404


def test_search_links_encode_filters():
    f = JobFilters(
        q="python developer",
        workplace=[Workplace.hybrid, Workplace.remote],
        posted_within=PostedWithin.week,
        experience=[Experience.mid_senior],
        job_type=[JobType.full_time],
    )
    links = search_links(f)

    li = parse_qs(urlsplit(links["linkedin"]).query)
    assert li["f_TPR"] == ["r604800"]
    assert li["f_WT"] == ["3,2"]
    assert li["f_E"] == ["4"]
    assert li["f_JT"] == ["F"]

    indeed = parse_qs(urlsplit(links["indeed"]).query)
    assert indeed == {"q": ["python developer"], "l": ["Dublin"], "fromage": ["7"], "jt": ["fulltime"]}

    assert links["irishjobs"] == "https://www.irishjobs.ie/jobs/python-developer/in-dublin"
