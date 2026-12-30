"""
The place engine: every way AdventureLog looks a place up.

Each function asks the sources that are on (``sources.active_sources``), the preferred one first,
and puts their answers together as ``Place`` records. What two answers have in common is decided in
``matching``, and which come first in ``ranking``.
"""

import logging
import re
from dataclasses import replace
from typing import Optional

from adventures.services.places.enrich import add_background
from adventures.services.places.matching import merge, namesake, without_repeats
from adventures.services.places.model import Place, Result
from adventures.services.places.ranking import best_known, relevance, score
from adventures.services.places.sources import active_sources
from adventures.services.recommendations.categories import get_category
from core.errors import ServiceError
from core.geo import distance_km

logger = logging.getLogger(__name__)

SEARCH_LIMIT = 20
# The next source is asked when one gives fewer usable places than this.
ENOUGH_NEARBY = 8
ENOUGH_FOUND = 3
# ... or when what a search found fits the text less than this.
RELEVANT = 1.5
# Sources whose answers fit a search this nearly as well as the best are shown together.
ALIKE = 0.15

COORDINATES = re.compile(r'\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*')


def search(query: str, language: Optional[str] = None) -> Result:
    """Places by name or address, from the source whose answers fit best, or from several that fit alike."""
    found, errors = {}, []
    for source in active_sources():
        answer = source.search(query, SEARCH_LIMIT, language)
        if answer is None:
            continue
        places = found[source.NAME] = answer.data or []
        if answer.error:
            errors.append(answer.error)
        if (
            len(places) >= ENOUGH_FOUND
            and relevance(places, query) >= RELEVANT
            and not COORDINATES.fullmatch(query)
        ):
            break

    counts = {name: len(places) for name, places in found.items()}
    fit = {name: relevance(places, query) for name, places in found.items() if places}
    if not fit:
        return Result([], counts, errors or ['No locations found for the given query.'])
    best = max(fit.values())
    shown = [name for name in fit if best - fit[name] <= ALIKE * max(best, 0.1)]
    if len(shown) == 1:
        return Result(found[shown[0]], counts, errors, used=shown[0])
    places = without_repeats([place for name in shown for place in found[name]])
    return Result(places[:SEARCH_LIMIT], counts, errors, used='mixed')


def nearby(
    lat: float,
    lon: float,
    radius_m: float,
    category: str,
    limit: int = 30,
    language: Optional[str] = None,
    only: Optional[str] = None,
) -> Result:
    """Places of a category worth visiting near a point, best first. ``only`` keeps to one source."""
    wanted = get_category(category)
    found, warnings, failed, counts = [], [], 0, {}
    for source in active_sources(only):
        answer = source.nearby(lat, lon, radius_m, wanted, language, top_up=bool(counts))
        if answer is None:
            continue
        if radius_m > source.MAX_RADIUS_M:
            warnings.append(f'{source.LABEL} results are limited to a {source.MAX_RADIUS_M // 1000} km radius.')
        places = answer.data or []
        found += places
        counts[source.NAME] = len(places)
        if answer.error:
            failed += 1
            warnings.append(f'{source.LABEL}: {answer.error}')
            logger.warning('Nearby places from %s failed: %s', source.LABEL, answer.error)
        elif len(places) >= ENOUGH_NEARBY:
            break
    if failed == len(counts):
        raise ServiceError(
            'No recommendation source is available right now. Please try again later.',
            code='upstream_error',
            status=503,
        )

    merged = merge(found)
    for place in merged:
        place.category = wanted.key
        place.distance_km = round(distance_km(lat, lon, place.lat, place.lon), 2)
        place.quality_score = score(place, radius_m)
    merged.sort(key=lambda place: place.quality_score, reverse=True)
    return Result(merged[:limit], counts, warnings, repeated=len(found) - len(merged))


def at(lat: float, lon: float, clicked: Optional[Place] = None, language: Optional[str] = None) -> Optional[Place]:
    """
    The place at a point, or None.

    ``clicked`` is the place the map itself shows there. It keeps its name, and a source that knows
    a place of that name there adds the photos; the same name elsewhere is another place. On a spot
    where the map has nothing, the best-known place is taken.
    """
    for source in active_sources():
        around = source.at(lat, lon, language)
        if around is None:
            continue
        if clicked:
            found = namesake(clicked, around) or namesake(clicked, source.at(lat, lon, language, name=clicked.name))
        else:
            found = best_known(around, lat, lon)
        if found:
            return replace(found, name=clicked.name) if clicked else found
    return clicked


def details(place_id: str, name: str = '', language: Optional[str] = None) -> Optional[Place]:
    """What is known about one place, with a description, or None. ``name`` finds it in Wikipedia."""
    place = Place()
    for source in active_sources():
        known = source.details(place_id)
        if known:
            place = known
            break
    add_background(place, name, language)
    return place if place.description else None
