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
