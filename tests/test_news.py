import asyncio

import pytest
from fastapi import HTTPException

from app.news import feeds, router
from app.news.models import NewsScope

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>RTÉ</title>
  <item>
    <title><![CDATA[Luas Green line delays after collision]]></title>
    <link>https://www.rte.ie/news/2026/1103/luas/</link>
    <description><![CDATA[<p>Services between <b>Ranelagh</b> and Dundrum were suspended.</p>]]></description>
    <pubDate>Tue, 03 Nov 2026 17:24:49 +0100</pubDate>
    <category>Ireland</category>
    <media:content url="https://img.rte.ie/luas.jpg" type="image/jpeg" />
  </item>
  <item>
    <title>Cork harbour plan approved</title>
    <link>https://www.rte.ie/news/2026/1103/cork/</link>
    <enclosure url="https://img.rte.ie/cork.jpg" type="image/jpeg" length="1" />
    <pubDate>not a date</pubDate>
  </item>
  <item><title>No link, skipped</title></item>
</channel></rss>"""

ATOM = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Examiner</title>
  <entry>
    <title>Cork harbour plan approved</title>
    <link href="https://www.irishexaminer.com/news/arid-1.html" rel="alternate"/>
    <link href="https://www.irishexaminer.com/img/1.jpg" rel="enclosure" type="image/jpeg"/>
    <summary>Councillors voted for the plan.</summary>
    <published>2026-11-03T18:00:00+00:00</published>
  </entry>
</feed>"""


def test_parse_rss():
    luas, cork = feeds.parse_feed("rte", RSS)
    assert luas.title == "Luas Green line delays after collision"
    assert luas.summary == "Services between Ranelagh and Dundrum were suspended."
    assert luas.published_at == "2026-11-03T16:24:49+00:00"  # normalised to UTC
    assert luas.image == "https://img.rte.ie/luas.jpg"
    assert luas.category == "Ireland"
    assert luas.dublin
    assert luas.id.startswith("rte:")
    assert cork.image == "https://img.rte.ie/cork.jpg"
    assert cork.published_at is None
    assert not cork.dublin


def test_parse_atom():
    [entry] = feeds.parse_feed("irishexaminer", ATOM)
    assert entry.url == "https://www.irishexaminer.com/news/arid-1.html"
    assert entry.image == "https://www.irishexaminer.com/img/1.jpg"
    assert entry.summary == "Councillors voted for the plan."
    assert entry.published_at == "2026-11-03T18:00:00+00:00"


def test_bad_xml_raises():
    with pytest.raises(feeds.FeedError):
        feeds.parse_feed("rte", "<html>blocked")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Fire in Tallaght", True),
        ("Rents rise in D8", True),
        ("Dún Laoghaire pier reopens", True),
        ("Limerick wins the hurling", False),
        ("Dubliners exhibition in Cork", False),  # "Dublin" as part of another word doesn't count
    ],
)
def test_is_dublin(text, expected):
    assert feeds.is_dublin(text) is expected


@pytest.fixture
def two_feeds(monkeypatch):
    parsed = {"rte": feeds.parse_feed("rte", RSS), "irishexaminer": feeds.parse_feed("irishexaminer", ATOM)}

    async def fake_fetch(source):
        if source == "thejournal":
            raise feeds.FeedError("HTTP 503")
        return parsed[source]

    monkeypatch.setattr(feeds, "fetch", fake_fetch)


def _news(**kwargs):
    defaults = {"scope": NewsScope.ireland, "q": None, "sources": "rte,irishexaminer,thejournal", "limit": 60}
    return asyncio.run(router.latest_news(**{**defaults, **kwargs}))


def test_news_merges_dedupes_and_sorts(two_feeds):
    res = _news()
    # The Cork story appears in both feeds; the dated (newer) copy wins and the duplicate is dropped.
    assert [a.title for a in res.results] == ["Cork harbour plan approved", "Luas Green line delays after collision"]
    assert res.results[0].source == "irishexaminer"
    assert res.sources == {"rte": "ok (2)", "irishexaminer": "ok (1)", "thejournal": "error: HTTP 503"}


def test_news_dublin_scope_and_query(two_feeds):
    assert [a.title for a in _news(scope=NewsScope.dublin).results] == ["Luas Green line delays after collision"]
    assert [a.source for a in _news(q="councillors").results] == ["irishexaminer"]


def test_news_rejects_unknown_source():
    with pytest.raises(HTTPException) as e:
        _news(sources="rte,bbc")
    assert e.value.status_code == 400


def test_news_502_when_every_feed_fails(monkeypatch):
    async def broken(source):
        raise feeds.FeedError("HTTP 500")

    monkeypatch.setattr(feeds, "fetch", broken)
    with pytest.raises(HTTPException) as e:
        _news(sources="rte")
    assert e.value.status_code == 502
