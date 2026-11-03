"""Place details from the Wikipedia and Wikidata APIs (free, no key).

Two batched calls per 20/50 places, cached for a week, so the whole catalogue costs a
handful of requests per week.
"""

import hashlib
import re
from urllib.parse import quote

from app import cache, http
from app.config import BOT_UA, PLACES_TTL

WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
# Bot-generated stub wikis that inflate counts for geographic features.
_STUB_WIKIS = {"cebwiki", "warwiki"}
_NON_WIKIPEDIA = {"commonswiki", "specieswiki", "metawiki", "wikidatawiki", "mediawikiwiki", "sourceswiki"}


class WikiError(RuntimeError):
    pass


def _chunks(items: list[str], size: int) -> list[list[str]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def clean_extract(text: str | None) -> str | None:
    """Tidy the plain-text intro: pronunciation leftovers like "(; Irish: …)" and extra spaces."""
    if not text:
        return None
    # Native-name and pronunciation asides add little in a card: "(Irish: Caisleán …)", "( HOHTH; …)".
    text = re.sub(r"\s*\([^()]*\b(?:Irish|IPA|Latin)\b[^()]*\)", "", text)
    text = re.sub(r"\(\s*[;,]\s*", "(", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+([,.;])", r"\1", " ".join(text.split()))
    return text or None


async def _get(url: str, params: dict) -> dict:
    try:
        resp = await http.request("GET", url, delay=0.2, params=params, headers={"User-Agent": BOT_UA})
    except Exception as e:
        raise WikiError(f"{url.split('/')[2]} unreachable ({type(e).__name__})") from e
    if resp.status_code != 200:
        raise WikiError(f"{url.split('/')[2]} returned HTTP {resp.status_code}")
    return resp.json()


async def summaries(titles: list[str]) -> dict[str, dict]:
    """Map each requested title to {qid, summary, image, lat, lon, url}. Missing articles are left out."""
    out: dict[str, dict] = {}
    for batch in _chunks(titles, 20):  # 20 is the API's limit for intro extracts
        data = await _get(
            WIKIPEDIA_API,
            {
                "action": "query",
                "format": "json",
                "formatversion": "2",
                "redirects": "1",
                "titles": "|".join(batch),
                "prop": "extracts|pageimages|coordinates|pageprops|info",
                "exintro": "1",
                "explaintext": "1",
                "exsentences": "3",
                "exlimit": "20",
                "piprop": "thumbnail",
                "pithumbsize": "800",
                "inprop": "url",
                "ppprop": "wikibase_item",
            },
        )
        query = data.get("query", {})
        # Follow normalisation ("_" → " ") and redirects back to the title we asked for.
        alias = {t: t for t in batch}
        for step in ("normalized", "redirects"):
            for hop in query.get(step, []):
                for original, current in alias.items():
                    if current == hop["from"]:
                        alias[original] = hop["to"]
        pages = {p["title"]: p for p in query.get("pages", []) if not p.get("missing")}
        for original, final in alias.items():
            page = pages.get(final)
            if page is None:
                continue
            coords = (page.get("coordinates") or [{}])[0]
            out[original] = {
                "qid": page.get("pageprops", {}).get("wikibase_item"),
                "summary": clean_extract(page.get("extract")),
                "image": page.get("thumbnail", {}).get("source"),
                "lat": coords.get("lat"),
                "lon": coords.get("lon"),
                "url": page.get("fullurl") or f"https://en.wikipedia.org/wiki/{quote(final.replace(' ', '_'))}",
            }
    return out


def count_languages(sitelinks: dict) -> int:
    return sum(1 for k in sitelinks if k.endswith("wiki") and k not in _NON_WIKIPEDIA and k not in _STUB_WIKIS)


async def language_counts(qids: list[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for batch in _chunks(qids, 50):
        data = await _get(
            WIKIDATA_API, {"action": "wbgetentities", "format": "json", "ids": "|".join(batch), "props": "sitelinks"}
        )
        for qid, entity in data.get("entities", {}).items():
            out[qid] = count_languages(entity.get("sitelinks", {}))
    return out


async def coordinates(qids: list[str]) -> dict[str, tuple[float, float]]:
    """Wikidata coordinates for items whose article has none, falling back to where the item is kept
    (the Book of Kells has no coordinates of its own, but Trinity College does)."""
    if not qids:
        return {}
    query = f"""
    SELECT ?item ?coord ?held WHERE {{
      VALUES ?item {{ {" ".join(f"wd:{q}" for q in qids)} }}
      OPTIONAL {{ ?item wdt:P625 ?coord. }}
      OPTIONAL {{ ?item wdt:P276/wdt:P625 ?held. }}
    }}"""
    data = await _get(WIKIDATA_SPARQL, {"query": query, "format": "json"})
    out: dict[str, tuple[float, float]] = {}
    for row in data.get("results", {}).get("bindings", []):
        qid = row["item"]["value"].rsplit("/", 1)[-1]
        point = (row.get("coord") or row.get("held") or {}).get("value", "")
        match = re.match(r"Point\(([-\d.]+) ([-\d.]+)\)", point)  # WKT is "Point(lon lat)"
        if match and (qid not in out or "coord" in row):
            out[qid] = (float(match[2]), float(match[1]))
    return out


async def details(titles: list[str]) -> dict[str, dict]:
    """Summaries plus a `languages` count, cached as one blob per catalogue."""
    # Stable across restarts (unlike hash()), and changes whenever the catalogue does.
    key = "places:v2:" + hashlib.sha1("|".join(sorted(titles)).encode()).hexdigest()[:12]
    cached = cache.get(key)
    if cached is not None:
        return cached
    found = await summaries(titles)
    counts = await language_counts([d["qid"] for d in found.values() if d["qid"]])
    try:
        coords = await coordinates([d["qid"] for d in found.values() if d["qid"] and d["lat"] is None])
    except WikiError:
        coords = {}  # optional: places without coordinates just have no map link or distance
    for d in found.values():
        d["languages"] = counts.get(d["qid"], 0)
        if d["lat"] is None and d["qid"] in coords:
            d["lat"], d["lon"] = coords[d["qid"]]
    cache.set(key, found, PLACES_TTL)
    return found
