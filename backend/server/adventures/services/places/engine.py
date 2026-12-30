"""
The place engine: every way AdventureLog looks a place up.

Each function asks the sources that are on (``sources``), the preferred one first, and puts their
answers together. What two answers have in common is decided in ``matching``, and which come first
in ``ranking``. The world data a point is matched to is not theirs: ``geocoding``.
"""

import logging
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from adventures.services.geocoding.matching import extract_iso_code
from adventures.services.places import descriptions
from adventures.services.places.categories import get_category
from adventures.services.places.enrich import enrich
from adventures.services.places.matching import coordinates, merge, namesake, normalize_name, without_repeats
from adventures.services.places.model import Place, Result
from adventures.services.places.ranking import best_first, best_known, relevance
from adventures.services.places.sources import active_sources, geocoders
from adventures.services.places.sources import search_as_you_type  # noqa: F401 (for the apps)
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


def search(query: str, language: Optional[str] = None, typing: bool = False) -> Result:
    """
    Places by name or address.

    While ``typing`` only the preferred source is asked, which is quick. Otherwise the next ones are
    too when it failed, found little, or is not ``THOROUGH``.
    """
    first, *others = geocoders()
    found, errors, enough = {}, [], False
    for source in [first] if typing else [first, *others]:
        answer = source.search(query, SEARCH_LIMIT, language)
        if answer is None:
            continue
        places = found[source.NAME] = answer.data or []
        if answer.error:
            errors.append(answer.error)
        if (
            source.THOROUGH
            and len(places) >= ENOUGH_FOUND
            and relevance(places, query) >= RELEVANT
            and not coordinates(query)
        ):
            enough = True
            break

    if first.THOROUGH:
        places, used = _best_fitting(found, query)
    else:
        quick = found.pop(first.NAME, [])
        other = [place for places in found.values() for place in places]
        if not (typing or others or errors):
            other = _by_full_name(first, query, language)
        # What a thorough search finds best is on top, even if its name is unlike the text: "uconn".
        places = other[:1] + quick + other[1:]
        found = {first.NAME: quick, **found}
        used = next((name for name, given in found.items() if given), first.NAME)
    if typing:
        more = not enough and bool(others or not first.THOROUGH and descriptions.may_be_short(query))
    else:
        # The preferred source's places are shown, but the one asked after it failed.
        more = bool(errors and found.get(first.NAME))
    return Result(
        without_repeats(places)[:SEARCH_LIMIT],
        {name: len(places) for name, places in found.items()},
        errors if places or errors else ['No locations found for the given query.'],
        used=used if places else None,
        failed=bool(errors) and not places,
        more=more,
    )


def _best_fitting(found: Dict[str, List[Place]], query: str) -> Tuple[List[Place], Optional[str]]:
    """The places of the source whose answers fit a search best, or of several that fit alike."""
    fit = {name: relevance(places, query) for name, places in found.items() if places}
    if not fit:
        return [], None
    best = max(fit.values())
    shown = [name for name in fit if best - fit[name] <= ALIKE * max(best, 0.1)]
    return [place for name in shown for place in found[name]], shown[0] if len(shown) == 1 else 'mixed'


def _by_full_name(source, query: str, language: Optional[str]) -> List[Place]:
    """The place an abbreviation stands for, if there is one of exactly that name."""
    name = descriptions.full_name(query, language)
    places = source.search(name, 1, language).data if name else None
    return [place for place in places or [] if normalize_name(place.name) == normalize_name(name)]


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
    best_first(merged, radius_m)
    enrich(merged)
    best_first(merged, radius_m)
    return Result(merged[:limit], counts, warnings, repeated=len(found) - len(merged))


def at(
    lat: float, lon: float, clicked: Optional[Place] = None, language: Optional[str] = None,
    sources: Optional[list] = None,
) -> Optional[Place]:
    """
    The place at a point, or None.

    ``clicked`` is the place the map itself shows there. It keeps its name, and a source that knows
    a place of that name there adds the photos; the same name elsewhere is another place. On a spot
    where the map has nothing, the best-known place is taken.
    """
    for source in geocoders() if sources is None else sources:
        around = source.at(lat, lon, language)
        if around is None:
            continue
        if clicked:
            found = namesake(clicked, around) or namesake(
                clicked, source.at(lat, lon, language, name=clicked.name) or []
            )
        else:
            found = best_known(around, lat, lon)
        if found:
            return replace(found, name=clicked.name) if clicked else found
    return clicked


def locate(
    lat: float, lon: float, user, language: Optional[str] = None, with_place: bool = True
) -> Optional[Dict[str, Any]]:
    """
    The country, region and city of our world data at a point, with its label and street address.

    None when there is nothing at the point, and an error when no source answered. ``with_place`` also
    finds the place itself, which takes more requests; leave it out when only the area is wanted.

    The sources are asked in English, because the world data is; ``language`` is for the name shown.
    One that does not settle the city is followed by the next, and last by the names used locally
    ("Köln" where the data has no "Cologne").
    """
    areas, answered, failed, clicked = [], [], [], None

    def match(source, address):
        area = extract_iso_code(user, {'address': address.parts, 'location_name': address.name}, lat=lat, lon=lon)
        if not area.get('error'):
            areas.append({**area, 'address': address.street, 'provider': source.NAME, 'provider_used': source.NAME})

    def city_is_known():
        return any(area.get('whole_city') for area in areas)

    for source in geocoders():
        if city_is_known() and (clicked or not with_place):
            break
        answer = source.address(lat, lon, language)
        if answer is None:
            continue
        if answer.error:
            failed.append(source)
            continue
        answered.append(source)
        clicked = clicked or answer.data.place
        if not city_is_known():
            match(source, answer.data)
    for source in answered:
        if city_is_known():
            break
        answer = source.address(lat, lon, language, local_names=True)
        if answer and not answer.error:
            match(source, answer.data)

    if not answered:
        raise ServiceError('No place could be found for these coordinates.', code='upstream_error', status=502)
    if not areas:
        return None
    # The first of the most exact: the preferred source wins a tie. A city says more than a district
    # of one, a region or a country.
    exactness = ('whole_city', 'city_id', 'region_id', 'country_id')
    area = max(areas, key=lambda area: [bool(area.get(part)) for part in exactness])
    area.pop('whole_city', None)
    # One that just failed is not kept waiting for again.
    working = [source for source in geocoders() if source not in failed]
    area['place'] = at(lat, lon, clicked, language, working) if with_place else None
    if area['place']:
        area['location_name'] = area['place'].name
    return area


def details(
    place_id: Optional[str] = None, name: str = '', language: Optional[str] = None, osm_id: Optional[str] = None
) -> Optional[Place]:
    """
    What is known about one place, or None, given one of its ids.

    With an ``osm_id`` its own Wikipedia article describes it, if it has one. A ``place_id`` does not
    tell which article that is: ``name`` finds it.
    """
    if osm_id:
        [source] = active_sources('osm')
        place = source.by_osm_id(osm_id)
        if place:
            enrich([place])
            descriptions.add_article(place, language)
        return place
    known = next(filter(None, (source.details(place_id) for source in active_sources())), None)
    place = known or Place()
    descriptions.add_background(place, name, language)
    return place if known or place.description else None


def describe(
    name: str,
    language: Optional[str] = None,
    only: Optional[str] = None,
    place_id: Optional[str] = None,
    code: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    A text about a place or topic, with its title, or None.

    From Wikipedia, where an ISO 3166 ``code`` tells which country or region, or from the one source
    asked for with ``only``, where ``place_id`` tells which place.
    """
    if not only:
        if code:
            return descriptions.article_by_code(code, name, language)
        return descriptions.article(name, language)
    [source] = active_sources(only)
    return source.describe(name, place_id)


def pictures(name: str, language: Optional[str] = None) -> List[Dict[str, Any]]:
    """Pictures of a place or topic from Wikipedia, the best fit first."""
    return descriptions.pictures(name, language)
