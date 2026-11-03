import asyncio

import pytest
from fastapi import HTTPException

from app.places import router, wiki
from app.places.catalog import CATALOG
from app.places.models import PlaceCategory as C
from app.places.models import PlaceRegion as R

CATALOG_FIXTURE = [
    ("Dublin Castle", C.history, R.dublin),
    ("St Patrick's Cathedral, Dublin", C.history, R.dublin),
    ("Phoenix Park", C.nature, R.dublin),
    ("Cliffs of Moher", C.nature, R.ireland),
    ("Missing Article", C.museum, R.dublin),
]


def _detail(qid, languages, lat=53.34, lon=-6.26):
    return {
        "qid": qid,
        "summary": "s",
        "image": None,
        "lat": lat,
        "lon": lon,
        "url": f"https://en.wikipedia.org/wiki/{qid}",
        "languages": languages,
    }


FOUND = {
    "Dublin Castle": _detail("Q1", 38),
    "St Patrick's Cathedral, Dublin": _detail("Q2", 33),
    "Phoenix Park": _detail("Q3", 28, lat=None, lon=None),
    "Cliffs of Moher": _detail("Q4", 40, lat=52.97, lon=-9.43),
}


def test_rank_by_languages_with_popularity_relative_to_catalogue():
    places = router.rank_places(CATALOG_FIXTURE, FOUND, R.dublin, None)
    assert [(p.rank, p.name) for p in places] == [
        (1, "Dublin Castle"),
        (2, "St Patrick's Cathedral"),  # ", Dublin" disambiguator dropped
        (3, "Phoenix Park"),
    ]
    # Relative to Cliffs of Moher (40), even though it's filtered out of the Dublin list.
    assert places[0].popularity == 0.95
    assert places[0].distance_km is not None and places[0].maps_url
    assert places[2].distance_km is None and places[2].maps_url is None


def test_ireland_includes_dublin_and_category_filters():
    everything = router.rank_places(CATALOG_FIXTURE, FOUND, R.ireland, None)
    assert everything[0].name == "Cliffs of Moher"
    assert len(everything) == 4
    nature = router.rank_places(CATALOG_FIXTURE, FOUND, R.ireland, C.nature)
    assert [p.name for p in nature] == ["Cliffs of Moher", "Phoenix Park"]


def test_endpoint_notes_missing_articles_and_maps_errors(monkeypatch):
    async def fake_details(titles):
        return {t: d for t, d in FOUND.items() if t in titles}

    monkeypatch.setattr(wiki, "details", fake_details)
    monkeypatch.setattr(router, "CATALOG", CATALOG_FIXTURE)
    res = asyncio.run(router.top_places(region=R.dublin, category=None, limit=2))
    assert res.total == 2
    assert any("Missing Article" in n for n in res.notes)

    async def down(titles):
        raise wiki.WikiError("en.wikipedia.org returned HTTP 503")

    monkeypatch.setattr(wiki, "details", down)
    with pytest.raises(HTTPException) as e:
        asyncio.run(router.top_places(region=R.dublin, category=None, limit=2))
    assert e.value.status_code == 502


def test_clean_extract_drops_native_names_and_pronunciations():
    raw = "The Ha'penny Bridge ( HAYP-nee; Irish: Droichead na Leathphingine) is a bridge (built 1816) ."
    assert wiki.clean_extract(raw) == "The Ha'penny Bridge is a bridge (built 1816)."


def test_count_languages_skips_bot_and_non_wikipedia_sites():
    assert wiki.count_languages({"enwiki": {}, "gawiki": {}, "cebwiki": {}, "commonswiki": {}, "enwikivoyage": {}}) == 2


def test_catalog_titles_are_unique():
    titles = [t for t, _, _ in CATALOG]
    assert len(titles) == len(set(titles))
