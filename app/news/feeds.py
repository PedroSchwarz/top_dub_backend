"""Irish news from publishers' public RSS/Atom feeds.

Feeds are the publishers' own syndication format, so no scraping is involved. Each feed is
cached for NEWS_TTL so refreshing the app doesn't re-hit the sites.
"""

import hashlib
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

from app import cache, http
from app.config import NEWS_TTL
from app.news.models import Article

FEEDS: dict[str, str] = {
    "rte": "https://www.rte.ie/feeds/rss/?index=/news/",
    "irishtimes": "https://www.irishtimes.com/arc/outboundfeeds/feed-irish-news/?from=0&size=30",
    "independent": "https://www.independent.ie/irish-news/rss",
    "thejournal": "https://www.thejournal.ie/feed/",
    "irishexaminer": "https://www.irishexaminer.com/feed/35-top_news.xml",
    "dublinlive": "https://www.dublinlive.ie/?service=rss",
}

MEDIA = "{http://search.yahoo.com/mrss/}"
ATOM = "{http://www.w3.org/2005/Atom}"
SUMMARY_MAX = 300

# Dublin, its postal districts and the places people actually say instead of "Dublin".
_DUBLIN = re.compile(
    r"\b(dublin|d\d{1,2}w?|luas|dart|fingal|tallaght|swords|blanchardstown|clondalkin|lucan|"
    r"d[uú]n laoghaire|howth|malahide|rathmines|ranelagh|drumcondra|finglas|ballymun|"
    r"crumlin|santry|sandyford|dundrum|stillorgan|balbriggan|skerries|"
    r"temple bar|o'connell street|grafton street|phoenix park|croke park|aviva stadium)\b",
    re.IGNORECASE,
)


class FeedError(RuntimeError):
    pass


def is_dublin(*texts: str | None) -> bool:
    return any(t and _DUBLIN.search(t) for t in texts)


def _text(el: ET.Element | None) -> str | None:
    if el is None:
        return None
    value = " ".join("".join(el.itertext()).split())
    return value or None


def _plain(html: str | None) -> str | None:
    """Strip markup from a feed summary and keep it short."""
    if not html:
        return None
    text = " ".join(BeautifulSoup(html, "html.parser").get_text(" ").split())
    if len(text) > SUMMARY_MAX:
        text = text[: SUMMARY_MAX - 1].rsplit(" ", 1)[0] + "…"
    return text or None


def _iso(raw: str | None) -> str | None:
    if not raw:
        return None
    try:
        dt = parsedate_to_datetime(raw)  # RSS: "Tue, 03 Nov 2026 17:24:49 +0000"
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(raw)  # Atom: "2026-11-03T16:20:00+00:00"
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat()


def _rss_image(item: ET.Element) -> str | None:
    for el in item.findall(f"{MEDIA}content"):
        if el.get("url") and (el.get("medium") == "image" or el.get("type", "image").startswith("image")):
            return el.get("url")
    enclosure = item.find("enclosure")
    if enclosure is not None and enclosure.get("type", "").startswith("image") and enclosure.get("url"):
        return enclosure.get("url")
    thumb = item.find(f"{MEDIA}thumbnail")
    return thumb.get("url") if thumb is not None else None


def _article_id(source: str, url: str) -> str:
    return f"{source}:{hashlib.sha1(url.encode()).hexdigest()[:12]}"


def parse_feed(source: str, xml: str | bytes) -> list[Article]:
    """Parse an RSS 2.0 or Atom document into articles. Raises FeedError on bad XML."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        raise FeedError(f"unreadable feed ({e})") from e

    articles = []
    if root.tag == f"{ATOM}feed":
        for entry in root.findall(f"{ATOM}entry"):
            links = entry.findall(f"{ATOM}link")
            url = next((link.get("href") for link in links if link.get("rel", "alternate") == "alternate"), None)
            title = _text(entry.find(f"{ATOM}title"))
            if not (url and title):
                continue
            image = next(
                (
                    link.get("href")
                    for link in links
                    if link.get("rel") == "enclosure" and link.get("type", "").startswith("image")
                ),
                None,
            )
            category = entry.find(f"{ATOM}category")
            articles.append(
                Article(
                    id=_article_id(source, url),
                    source=source,
                    title=title,
                    url=url,
                    summary=_plain(_text(entry.find(f"{ATOM}summary")) or _text(entry.find(f"{ATOM}content"))),
                    published_at=_iso(_text(entry.find(f"{ATOM}published")) or _text(entry.find(f"{ATOM}updated"))),
                    image=image,
                    category=category.get("label") if category is not None else None,
                )
            )
    else:
        for item in root.iter("item"):
            url = _text(item.find("link"))
            title = _text(item.find("title"))
            if not (url and title):
                continue
            articles.append(
                Article(
                    id=_article_id(source, url),
                    source=source,
                    title=title,
                    url=url,
                    summary=_plain(_text(item.find("description"))),
                    published_at=_iso(_text(item.find("pubDate"))),
                    image=_rss_image(item),
                    category=_text(item.find("category")),
                )
            )

    for a in articles:
        a.dublin = is_dublin(a.title, a.summary, a.category)
    return articles


async def fetch(source: str) -> list[Article]:
    url = FEEDS[source]
    key = f"news:{source}"
    xml = cache.get(key)
    if xml is None:
        try:
            resp = await http.request("GET", url, headers={"Accept": "application/rss+xml, application/xml"})
        except Exception as e:  # network errors, timeouts
            raise FeedError(type(e).__name__) from e
        if resp.status_code != 200:
            raise FeedError(f"HTTP {resp.status_code}")
        xml = resp.text
        parse_feed(source, xml)  # don't cache something we can't read
        cache.set(key, xml, NEWS_TTL)
    return parse_feed(source, xml)
