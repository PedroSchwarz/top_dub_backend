import json

import pytest

from app.rentals import myhome, scoring
from app.rentals.models import Listing
from app.rentals.router import _area


def _page(key: str, payload: dict) -> str:
    return f'<html><script id="ng-state" type="application/json">{json.dumps({key: payload})}</script></html>'


SEARCH_HTML = _page(
    "SEARCH_RESOLVER:/rentals/dublin/property-to-rent",
    {
        "ResultCount": 1,
        "PageSize": 20,
        "SearchResults": [
            {
                "PropertyId": 1,
                "DisplayAddress": "The Maples, Dunstaffnage Hall, Stillorgan, Dublin",
                "SeoUrl": "/rentals/brochure/the-maples/1",
                "PriceAsString": "€2,300 / month",
                "NumberOfBeds": 2,
                "NumberOfBathrooms": 2,
                "BerRating": "B",
                "PropertyType": "Apartment",
                "GroupName": "Some Agent",
                "MainPhoto": "https://photos.example/a_l.jpg",
                "Photos": ["https://photos.example/a_l.jpg", "https://photos.example/b_l.jpg"],
            },
            {"Address": "ad slot without an id"},
        ],
    },
)

BROCHURE_HTML = _page(
    "BROCHURE_RESOLVER:/rentals/brochure/the-maples/1",
    {
        "Brochure": {
            "Features": ["Furnished"],
            "Property": {
                "LocalityName": "Stillorgan",
                "Photos": ["https://photos.example/a_l.jpg", "https://photos.example/c_l.jpg"],
                "Images": [{"Url": "https://photos.example/d_l.jpg", "ThumbUrl": "https://photos.example/d_t.jpg"}],
                "Eircode": "A94 W205",
                "Price": {"MinMonthlyRentalPrice": 2300, "Deposit": 2300, "AvailableOn": "2026-11-03T00:00:00"},
                "BrochureContent": [{"ContentType": "Description", "Content": "West-facing balcony and parking."}],
            },
        }
    },
)


def test_parse_search():
    parsed = myhome.parse_search(SEARCH_HTML)
    assert parsed["total"] == 1
    [x] = parsed["listings"]
    assert x.id == "myhome:1"
    assert x.price_monthly == 2300
    assert x.locality == "Stillorgan"
    assert x.url == "https://www.myhome.ie/rentals/brochure/the-maples/1"
    assert x.photos == ["https://photos.example/a_l.jpg", "https://photos.example/b_l.jpg"]


def test_enrich_from_brochure():
    x = myhome.enrich_from_brochure(myhome.parse_search(SEARCH_HTML)["listings"][0], BROCHURE_HTML)
    assert x.eircode == "A94 W205"
    assert x.deposit == 2300
    assert x.available_from == "2026-11-03"
    assert x.photos == [f"https://photos.example/{c}_l.jpg" for c in "abcd"]
    assert set(scoring.find_perks(x)) == {"balcony", "parking", "furnished"}


def test_missing_state_raises():
    with pytest.raises(myhome.ScrapeError):
        myhome.parse_search("<html>Security Check</html>")


@pytest.mark.parametrize(
    "text, expected",
    [("€2,300 / month", 2300), ("€500 / week", 2166.67), ("Price on application", None), (None, None)],
)
def test_parse_price(text, expected):
    assert myhome.parse_price(text) == expected


@pytest.mark.parametrize(
    "address, expected",
    [("The Maples, Stillorgan, Dublin", "Stillorgan"), ("12 Main St, Dublin 8", "Dublin 8"), ("Dublin", "Dublin")],
)
def test_guess_locality(address, expected):
    assert myhome.guess_locality(address) == expected


def test_area_falls_back_to_district_for_city_centre():
    x = Listing(id="a", source="t", url="u", address="Flat 1, Aungier St, Dublin 2", locality="South City Centre")
    assert _area(x) == "Dublin 2"
    assert _area(x.model_copy(update={"locality": "Rathmines"})) == "Rathmines"


@pytest.mark.parametrize(
    "description, perk, present",
    [
        ("Pets allowed with deposit.", "pets_allowed", True),
        ("No smokers or pets are allowed.", "pets_allowed", False),
        ("Parking is not available.", "parking", False),
        ("No parking. Fully furnished.", "furnished", True),
        ("Unfurnished apartment.", "furnished", False),
        ("Bills included in rent.", "bills_included", True),
    ],
)
def test_find_perks_handles_negation(description, perk, present):
    x = Listing(id="a", source="t", url="u", address="", description=description)
    assert (perk in scoring.find_perks(x)) is present


def test_value_score():
    assert scoring.value_score(2000, 2000) == 0.5
    assert scoring.value_score(1000, 2000) == 1.0
    assert scoring.value_score(3000, 2000) == 0.0
    assert scoring.value_score(None, 2000) is None


def test_median_prices_needs_three_per_group():
    xs = [
        Listing(id=str(i), source="t", url="u", address="", beds=b, price_monthly=p)
        for i, (b, p) in enumerate([(1, 1500), (1, 1700), (1, 2000), (2, 2500)])
    ]
    assert scoring.median_prices(xs) == {1: 1700}


def test_reviews_score_shrinks_small_samples():
    few = scoring.reviews_score(5.0, 2)
    many = scoring.reviews_score(5.0, 500)
    assert few < many <= 1.0


def test_combine_ignores_missing_components():
    weights = {"value": 0.5, "location": 0.5, "reviews": 1.0}
    assert scoring.combine({"value": 1.0, "location": 0.0, "reviews": None}, weights) == 0.5
