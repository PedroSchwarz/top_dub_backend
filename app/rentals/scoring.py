"""Pure scoring functions. Every component returns 0..1, or None when there's no data."""

import math
import re
import statistics
from collections import defaultdict

from app.rentals.models import Listing

# name -> (pattern, points). Matched against description + features.
PERKS: dict[str, tuple[str, float]] = {
    "parking": (r"\bparking\b|car ?park|parking space|garage", 1.5),
    "balcony": (r"\bbalcon(y|ies)\b|\bterrace\b", 1.0),
    "garden": (r"\bgarden\b|\bpatio\b|courtyard", 0.75),
    "furnished": (r"(?<!un)furnished", 1.0),
    "dishwasher": (r"dishwasher", 0.5),
    "washing_machine": (r"washing machine|washer", 0.5),
    "dryer": (r"\bdryer\b|tumble", 0.5),
    "ensuite": (r"en[- ]?suite", 0.75),
    "gym": (r"\bgym\b|fitness", 0.75),
    "concierge": (r"concierge|24.?hour (security|reception)", 0.5),
    "lift": (r"\blift\b|\belevator\b", 0.25),
    "bike_storage": (r"bike (storage|store|room)|bicycle (storage|parking)", 0.5),
    "storage": (r"\bstorage\b", 0.25),
    "pets_allowed": (r"pets? (are )?(allowed|welcome|considered)|pet[- ]friendly", 1.0),
    "bills_included": (r"bills included|utilities included|all bills", 1.5),
    "wifi_included": (r"(wifi|broadband|internet) included", 0.5),
}
_PERK_RE = {name: re.compile(pattern, re.I) for name, (pattern, _) in PERKS.items()}
BER_POINTS = {"A": 1.5, "B": 1.0, "C": 0.5}
# Points needed for a perfect perks score; a well-equipped apartment lands around here.
PERKS_FULL_MARKS = 7.0

# Bayesian prior for agent ratings: treat every agent as having 10 reviews at 3.8 stars.
PRIOR_REVIEWS, PRIOR_RATING = 10, 3.8


# "No smokers or pets are allowed", "parking not included", "unfortunately no parking".
_NEGATION_BEFORE = re.compile(r"\b(no|not|without|non)\b[^.;!?\n]{0,25}$", re.I)
_NEGATION_AFTER = re.compile(r"^[^.;!?\n]{0,15}\b(not|unavailable)\b", re.I)


def _mentions(rx: "re.Pattern[str]", text: str) -> bool:
    """True if any match of `rx` isn't negated in the surrounding clause."""
    for m in rx.finditer(text):
        before, after = text[max(0, m.start() - 40) : m.start()], text[m.end() : m.end() + 20]
        if not (_NEGATION_BEFORE.search(before) or _NEGATION_AFTER.search(after)):
            return True
    return False


def find_perks(listing: Listing) -> list[str]:
    text = " ".join([listing.description, *listing.features])
    return [name for name, rx in _PERK_RE.items() if _mentions(rx, text)]


def perks_score(perks: list[str], ber: str | None) -> float:
    points = sum(PERKS[p][1] for p in perks)
    points += BER_POINTS.get((ber or "").strip().upper()[:1], 0.0)
    return min(points / PERKS_FULL_MARKS, 1.0)


def median_prices(listings: list[Listing]) -> dict[int | None, float]:
    """Median monthly rent per bedroom count across the scraped set."""
    groups: dict[int | None, list[float]] = defaultdict(list)
    for x in listings:
        if x.price_monthly:
            groups[x.beds].append(x.price_monthly)
    return {beds: statistics.median(prices) for beds, prices in groups.items() if len(prices) >= 3}


def value_score(price: float | None, median: float | None) -> float | None:
    """0.5 at the median, 1.0 at half the median, 0.0 at 1.5x the median."""
    if not price or not median:
        return None
    return max(0.0, min(1.0, 0.5 + (median - price) / median))


def location_score(distance_km: float | None, transit_points: int | None) -> float | None:
    if distance_km is None:
        return None
    # ~0.85 at 1km, ~0.43 at 5km, ~0.19 at 10km.
    dist = math.exp(-distance_km / 6)
    if transit_points is None:
        return dist
    return 0.7 * dist + 0.3 * min(transit_points / 60, 1.0)


def reviews_score(rating: float | None, count: int | None) -> float | None:
    if rating is None:
        return None
    n = count or 0
    bayes = (PRIOR_REVIEWS * PRIOR_RATING + n * rating) / (PRIOR_REVIEWS + n)
    return (bayes - 1) / 4


def combine(components: dict[str, float | None], weights: dict[str, float]) -> float:
    """Weighted mean over the components that have data; missing ones don't drag the score down."""
    present = {k: v for k, v in components.items() if v is not None and weights.get(k, 0) > 0}
    total = sum(weights[k] for k in present)
    if total == 0:
        return 0.0
    return sum(v * weights[k] for k, v in present.items()) / total
