"""How good a place is: near a point, for a searched text, and at a clicked spot."""

import math
from typing import List, Optional

from adventures.services.geocoding.naming import looks_like_street_address
from adventures.services.places.matching import distance_from
from adventures.services.places.model import Place

PRIOR_RATING = 4.0
PRIOR_WEIGHT = 20


def score(place: Place, radius_m: float) -> float:
    """0-100, on the same scale for every source: quality, then distance, then how much is known."""
    return round(_quality(place) + _proximity(place.distance_km, radius_m) + _completeness(place), 2)


def best_first(places: List[Place], radius_m: float) -> None:
    for place in places:
        place.quality_score = score(place, radius_m)
    places.sort(key=lambda place: place.quality_score, reverse=True)


def _quality(place: Place) -> float:
    """0-60. Reviews where there are any, otherwise signs that the place is notable."""
    if place.rating:
        n = place.review_count or 0
        weighted = (place.rating * n + PRIOR_RATING * PRIOR_WEIGHT) / (n + PRIOR_WEIGHT)
        stars = max(0.0, (weighted - 2.5) / 2.5) * 40  # 2.5 stars -> 0, 5 stars -> 40
        return min(60.0, stars + min(20.0, math.log10(n + 1) * 6))
    return min(60.0, (
        _renown(place)
        + 8 * bool(place.website)
        + 6 * bool(place.opening_hours)
        + 6 * bool(place.photos)
        + 5 * bool(place.stars or place.cuisine)
        + 5 * bool(place.address)
    ))


def _renown(place: Place) -> float:
    """0-40. Known in a hundred languages is a sight, in one a listed house."""
    if not (place.wikidata or place.wikipedia):
        return 0
    return 20 + min(20.0, 10 * math.log10(place.languages + 1))


def _proximity(distance_km: float, radius_m: float) -> float:
    """0-30, falling off smoothly across the search radius."""
    return 30.0 * (1.0 - min(1.0, distance_km * 1000.0 / radius_m)) ** 0.7


def _completeness(place: Place) -> float:
    """0-10."""
    return (
        4 * bool(place.photos)
        + 2 * bool(place.opening_hours)
        + 2 * bool(place.website or place.phone_number)
        + 2 * bool(place.description)
    )


def relevance(places: List[Place], query: str) -> float:
    """
    How well a source's five best answers fit a searched text, to choose between sources.

    ``score`` cannot tell: it measures from a point, which a search does not have, and does not look
    at the text.
    """
    def fit(place):
        return (
            math.log1p(abs(place.importance or 0))
            + (place.rating or 0) / 5
            + math.log1p(place.review_count or 0) / 3
            + 0.5 * bool(place.place_id)
            + 1.5 * (query.lower() in f'{place.name} {place.address}'.lower())
        )

    best = sorted(map(fit, places), reverse=True)[:5]
    return sum(best) / len(best) if best else 0.0


def best_known(places: List[Place], lat: float, lon: float) -> Optional[Place]:
    """
    The nearest place, unless one a few steps further is much better known: a museum, not its kiosk.

    Within a few metres that takes a far steeper distance than ``score`` has.
    """
    named = [place for place in places if place.name and not looks_like_street_address(place.name)]
    return max(
        named,
        key=lambda place: math.log1p(place.review_count or 0) - distance_from(lat, lon, place) * 100,
        default=None,
    )
