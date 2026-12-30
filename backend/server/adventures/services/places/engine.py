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
from adventures.services.places.matching import (
    coordinates, distance_from, is_named, merge, namesake, normalize_name, without_repeats,
)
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
# This near to where someone is looking, a place of just the name they typed is the one they mean.
HERE_KM = 25
# The middle of something large, such as a park, differs from map to map.
AT_THE_ARTICLE_KM = 10
# Stops, signs and car parks, which are often named after the sight they are at.
NAMED_AFTER = {
    'bus_stop', 'platform', 'stop', 'stop_position', 'tram_stop', 'guidepost', 'information', 'parking', 'parking_entrance',
}


def search(
    query: str, language: Optional[str] = None, typing: bool = False, near: Optional[Tuple[float, float]] = None
) -> Result:
    """
    Places by name or address. ``near`` (lat, lon) is where the person is looking: what is there comes first.

    While ``typing`` only the preferred source is asked, which is quick. Otherwise the next ones are
    too when it failed, found little, or is not ``THOROUGH``, and so is Wikipedia, for what the text
    means: "uconn", or "eifel tower".
    """
    first, *others = geocoders()
    # Rounded to about a kilometre: people near each other share an answer, and nobody learns the exact spot.
    near = near and (round(near[0], 2), round(near[1], 2))
    found, errors, enough, working = {}, [], False, None
    for source in [first] if typing else [first, *others]:
        answer = source.search(query, SEARCH_LIMIT, language, near)
        if answer is None:
            continue
        places = found[source.NAME] = _named_after_last(answer.data or [])
        if answer.error:
            errors.append(answer.error)
            continue
        working = working or source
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
        quick = found.get(first.NAME, [])
        other = [place for name, given in found.items() if name != first.NAME for place in given]
        here = [place for place in quick if near and _is_here(place, query, near)]
        # What a thorough search finds best is on top, even if its name is unlike the text.
        places = here + other[:1] + quick + other[1:]
        used = next((name for name, given in found.items() if given), first.NAME)
    if working and not (typing or coordinates(query) or first.THOROUGH and places):
        # Where a place has every word of the text, none of them is taken for a mere addition to a famous name.
        spelled = any(set(normalize_name(query).split()) <= set(normalize_name(place.name).split()) for place in places)
        known = _well_known(working, query, language, extra_word=not spelled)
        # One that was found anyway has its address, and its name in the language that was typed.
        known = [next((place for place in places if place.osm_id and place.osm_id == one.osm_id), one) for one in known]
        places = here + known + places if not first.THOROUGH else known
        used = used or working.NAME
    if typing:
        more = not enough and bool(others or not (first.THOROUGH or coordinates(query)))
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


def _named_after_last(places: List[Place]) -> List[Place]:
    return sorted(places, key=lambda place: place.type in NAMED_AFTER)


def _is_here(place: Place, query: str, near: Tuple[float, float]) -> bool:
    """Whether a place has just the name that was typed, where the person is looking."""
    return place.type not in NAMED_AFTER and normalize_name(place.name) == normalize_name(query) and distance_from(*near, place) <= HERE_KM


def _well_known(source, query: str, language: Optional[str], extra_word: bool) -> List[Place]:
    """What Wikipedia says a text means, as the map has it: by its name where the article is, or else by its Wikidata item."""
    article = descriptions.known_place(query, language, extra_word)
    if not article:
        return []
    spot, name = (article['lat'], article['lon']), article['title'].split(' (')[0]
    for place in source.search(name, SEARCH_LIMIT, language, spot).data or []:
        if (
            is_named(name, place.name or '') and place.type not in NAMED_AFTER
            and distance_from(*spot, place) <= AT_THE_ARTICLE_KM
        ):
            return [place]
    [osm] = active_sources('osm')
    place = article['wikidata'] and osm.by_wikidata(article['wikidata'], *spot, AT_THE_ARTICLE_KM * 1000)
    if not place or place.lat is None:
        return []
    # The map has it under its local name only. Searched by that, it comes with its address like any other.
    named = source.search(place.name or name, SEARCH_LIMIT, language, spot).data or []
    place = next((other for other in named if other.osm_id == place.osm_id), place)
    return [replace(place, name=name)]


def _best_fitting(found: Dict[str, List[Place]], query: str) -> Tuple[List[Place], Optional[str]]:
    """The places of the source whose answers fit a search best, or of several that fit alike."""
    fit = {name: relevance(places, query) for name, places in found.items() if places}
    if not fit:
        return [], None
    best = max(fit.values())
    shown = [name for name in fit if best - fit[name] <= ALIKE * max(best, 0.1)]
    return [place for name in shown for place in found[name]], shown[0] if len(shown) == 1 else 'mixed'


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
            descriptions.link_article(place)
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
