"""OpenStreetMap as a place source: Nominatim for names, Overpass for what is around a point."""

import re
from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from django.core.cache import cache

from adventures.providers import nominatim, overpass, wikimedia
from adventures.services.geocoding.naming import first_preferred_location_name, looks_like_street_address
from adventures.services.places.categories import Category
from adventures.services.places.model import OSM_ID, Address, Place
from core.parsing import clean_url
from core.results import ProviderResult

NAME = 'osm'
LABEL = 'OpenStreetMap'
MAX_RADIUS_M = 10000
THOROUGH = True
OBJECT_KEY = 'osm_object_v1'

TYPE_TAGS = ('tourism', 'leisure', 'amenity', 'natural', 'historic', 'attraction', 'shop', 'sport')
# Enough for every one that is in Wikidata in the middle of a large city.
MOST_KNOWN = 1000
NAME_IN_A_LANGUAGE = re.compile(r'name:[a-z]{2,3}(-\w+)?')
# Objects whose name is not that of a place to visit.
NOT_A_PLACE = {'highway', 'boundary', 'place', 'landuse'}
NAMED_AFTER = {'shop', 'office', 'highway', 'public_transport', 'railway'}
# Where the parts of an address name the place itself.
PLACE_PARTS = (
    'amenity', 'tourism', 'attraction', 'building', 'shop', 'leisure', 'historic', 'man_made', 'office', 'aeroway',
    'railway', 'public_transport', 'craft', 'house_name',
)


def search(
    query: str, limit: int, language: Optional[str], near: Optional[Tuple[float, float]] = None
) -> ProviderResult[List[Place]]:
    answer = nominatim.search_places(query, limit=limit, language=language, near=near)
    _remember(answer.data or [])
    places = [
        _named_place(raw, name=raw.get('name'), lat=_number(raw.get('lat')), lon=_number(raw.get('lon')),
                     importance=_number(raw.get('importance')))
        for raw in answer.data or []
    ]
    return ProviderResult(data=places, error=answer.error)


def nearby(
    lat: float, lon: float, radius_m: float, category: Category, language: Optional[str], top_up: bool
) -> ProviderResult[List[Place]]:
    # Public servers can be slow.
    answer = overpass.execute_overpass_query(
        overpass_query(category, lat, lon, radius_m), timeout=5 if top_up else 15, max_mirrors=2 if top_up else 3
    )
    places = [_tagged_place(element) for element in (answer.data or {}).get('elements') or []]
    return ProviderResult(data=[place for place in places if place], error=answer.error)


def at(lat: float, lon: float, language: Optional[str], name: Optional[str] = None) -> None:
    """Not a lookup of its own: Nominatim names the place along with the ``address``."""


def details(place_id: str) -> None:
    """None of its places has a ``place_id``."""


def by_osm_id(osm_id: str) -> Optional[Place]:
    """What the map tells about one of its objects, such as ``way/5013364``, or None."""
    if not OSM_ID.fullmatch(osm_id):
        return None
    known = cache.get(f'{OBJECT_KEY}:{osm_id}')
    if known is None:
        kind, number = osm_id.split('/')
        answer = overpass.execute_overpass_query(
            f'[out:json][timeout:5];{kind}({number});out center tags;', timeout=5, max_mirrors=2
        )
        found = (answer.data or {}).get('elements')
        if not found:
            return None
        known = found[0]
    return _known_object(osm_id, known)


def by_wikidata(item: str, lat: float, lon: float, radius_m: int) -> Optional[Place]:
    """The object near a point that the map links to a Wikidata item, whatever language its name is in, or None."""
    answer = overpass.execute_overpass_query(
        f'[out:json][timeout:5];nwr["wikidata"="{item}"](around:{radius_m},{lat},{lon});out center tags 1;',
        timeout=5, max_mirrors=2,
    )
    for known in (answer.data or {}).get('elements', []):
        osm_id = f"{known['type']}/{known['id']}"
        # Opening it then asks nobody again.
        cache.set(f'{OBJECT_KEY}:{osm_id}', known, nominatim.OSM_CACHE_TIMEOUT)
        # The item tells that it is the place itself, even when it is a station or a shop.
        return replace(_known_object(osm_id, known), **_position(known))
    return None


def _known_object(osm_id: str, known: Dict[str, Any]) -> Place:
    tags = known.get('tags') or {}
    # A shop or a stop named after a sight is not that sight, so nothing of its name is looked for around it.
    position = {} if NAMED_AFTER & set(tags) else _position(known)
    return Place(
        name=tags.get('name'), **position, sources=[NAME], osm_id=osm_id, types=_types(tags),
        other_names=_english_name(tags), **_facts(tags),
    )


def _remember(raws: List[Dict[str, Any]]) -> None:
    """Keep what Nominatim sent along, so that opening one of these places asks nobody for them again."""
    cache.set_many({
        f'{OBJECT_KEY}:{_osm_id(raw)}': {
            'lat': _number(raw.get('lat')), 'lon': _number(raw.get('lon')),
            'tags': {
                'name': raw.get('name'), raw.get('category'): raw.get('type'), **(raw.get('extratags') or {}),
                # Its own names: the one above is in the language of whoever searched.
                **(raw.get('namedetails') or {}),
            },
        }
        for raw in raws if _osm_id(raw)
    }, nominatim.OSM_CACHE_TIMEOUT)


def _osm_id(raw: Dict[str, Any]) -> Optional[str]:
    return f"{raw['osm_type']}/{raw['osm_id']}" if raw.get('osm_type') and raw.get('osm_id') else None


def describe(name: str, place_id: Optional[str] = None) -> None:
    """It has facts, but no texts."""


def address(lat: float, lon: float, language: Optional[str], local_names: bool = False) -> ProviderResult[Address]:
    answer = nominatim.reverse_geocode(lat, lon) if local_names else nominatim.reverse_geocode(lat, lon, language='en')
    if answer.error:
        return ProviderResult(error=answer.error)
    _remember([answer.data])
    parts = answer.data.get('address') or {}
    return ProviderResult(data=Address(
        parts=parts, name=spot_name(answer.data, language), street=street_address(parts),
        place=place_at(answer.data, lat, lon, language),
    ))


def spot_name(raw: Dict[str, Any], language: Optional[str] = None) -> Optional[str]:
    """
    The best name for what is at a point.

    The lookup itself is in English, to match the world data. The place keeps its name in the
    reader's language, or its own.
    """
    names, parts, tags = (raw.get(key) or {} for key in ('namedetails', 'address', 'extratags'))
    primary = (language or 'en').replace('_', '-').split('-')[0].lower()
    return first_preferred_location_name([
        names.get(f'name:{primary}'),
        raw.get('name') if primary == 'en' else None,
        names.get('name'),
        raw.get('name'),
        *(names.get(key) for key in ('official_name', 'short_name', 'brand', 'loc_name')),
        *(parts.get(key) for key in PLACE_PARTS),
        *(tags.get(key) for key in ('name', 'official_name', 'brand', 'operator')),
    ]) or first_preferred_location_name(
        # Nothing there has a name: the street does, better than the whole address.
        [raw.get('name'), _street(parts), raw.get('display_name')], allow_address_fallback=True,
    )


def street_address(parts: Dict[str, Any]) -> Optional[str]:
    """The full address, when it is as exact as a street."""
    if not (parts.get('road') or parts.get('pedestrian')):
        return None
    town = next((parts[key] for key in ('city', 'town', 'village', 'municipality') if parts.get(key)), None)
    postal = ' '.join(filter(None, (parts.get('postcode'), town)))
    return ', '.join(filter(None, (_street(parts), postal, parts.get('country'))))


def _street(parts: Dict[str, Any]) -> str:
    return ' '.join(filter(None, (parts.get('house_number'), parts.get('road') or parts.get('pedestrian'))))


def place_at(raw: Dict[str, Any], lat: float, lon: float, language: Optional[str]) -> Optional[Place]:
    """The place in Nominatim's answer for a point, or None: it answers with the nearest thing, however far."""
    if not raw.get('name') or raw.get('category') in NOT_A_PLACE:
        return None
    try:
        south, north, west, east = (float(edge) for edge in raw['boundingbox'])
        margin = 0.0005  # some 50 m
        if not (south - margin <= lat <= north + margin and west - margin <= lon <= east + margin):
            return None
    except (KeyError, TypeError, ValueError):
        pass
    name = spot_name(raw, language)
    if looks_like_street_address(name):
        return None
    return _named_place(
        raw, name=name, lat=lat, lon=lon,
        other_names=[raw['name'], (raw.get('namedetails') or {}).get('name')],
    )


def overpass_query(category: Category, lat: float, lon: float, radius_m: float) -> str:
    """
    The places that are in Wikidata, then up to 80 others. In one list, the well-known ones could be
    cut off: Overpass sorts by id.

    Rounded coordinates make nearby searches share a cache entry.
    """
    around = f'(around:{int(min(radius_m, MAX_RADIUS_M))},{round(lat, 4)},{round(lon, 4)})'
    selectors = '\n'.join(
        f'  nwr["{tag}"~"^({pattern})$"]{only}{around};'
        for only, wanted in (('', category.osm_selectors), ('["wikidata"]', category.osm_selectors_if_known))
        for tag, pattern in wanted
    )
    return (
        f'[out:json][timeout:8];\n(\n{selectors}\n)->.all;\n'
        f'nwr.all["wikidata"]->.known;\n.known out center tags {MOST_KNOWN};\n(.all; - .known;);\nout center tags 80;'
    )


def _number(value: Any) -> Optional[float]:
    """Nominatim sends its numbers as text."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _types(tags: Dict[str, str]) -> List[str]:
    return [tags[tag] for tag in TYPE_TAGS if tags.get(tag)]


def _english_name(tags: Dict[str, str]) -> List[str]:
    return [tags['name:en']] if tags.get('name:en') else []


def _facts(tags: Dict[str, str]) -> Dict[str, Any]:
    """What the tags of a place tell about it."""
    photo = tags.get('wikimedia_commons', '')
    return {
        # Not the note: that is from one mapper to the next.
        'description': tags.get('description'),
        'website': clean_url(tags.get('website') or tags.get('contact:website') or tags.get('url')),
        'phone_number': tags.get('phone') or tags.get('contact:phone'),
        'opening_hours': [tags['opening_hours']] if tags.get('opening_hours') else None,
        'wikipedia': tags.get('wikipedia'),
        'wikidata': tags.get('wikidata'),
        'languages': sum(bool(NAME_IN_A_LANGUAGE.fullmatch(tag)) for tag in tags),
        # Photos elsewhere are left out: nothing tells whose they are.
        'commons_file': photo.removeprefix('File:') if photo.startswith('File:') else wikimedia.commons_file_name(
            tags.get('image')
        ),
    }


def _named_place(raw: Dict[str, Any], **known) -> Place:
    """A place from Nominatim."""
    return Place(
        **_facts(raw.get('extratags') or {}),
        sources=[NAME], powered_by='nominatim',
        osm_id=_osm_id(raw),
        address=raw.get('display_name'), type=raw.get('type'),
        category=raw.get('category'), addresstype=raw.get('addresstype'), **known,
    )


def _position(element: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Areas have a center instead of a position of their own."""
    position = element if element.get('lat') is not None else element.get('center') or {}
    return {'lat': position.get('lat'), 'lon': position.get('lon')}


def _tagged_place(element: Dict[str, Any]) -> Optional[Place]:
    """A place from Overpass, or None when it has no name, position or type, or is no longer there."""
    tags = element.get('tags') or {}
    position = _position(element)
    name = tags.get('name') or tags.get('official_name') or tags.get('alt_name')
    types = _types(tags)
    if not name or None in position.values() or not types:
        return None
    if tags.get('disused') or tags.get('construction') or tags.get('abandoned'):
        return None

    street = ' '.join(filter(None, (tags.get('addr:street'), tags.get('addr:housenumber'))))
    area = tags.get('addr:suburb') or tags.get('addr:neighbourhood')
    address = (street, area, *(tags.get(f'addr:{part}') for part in ('city', 'state', 'postcode', 'country')))
    return Place(
        name=name,
        **position,
        sources=[NAME],
        id=f"osm:{element['type']}:{element.get('id')}",
        external_id=str(element.get('id')),
        type=types[0],
        types=types,
        address=', '.join(filter(None, address)) or None,
        is_verified=bool(tags.get('wikipedia') or tags.get('wikidata')),
        osm_type=element['type'],
        osm_id=f"{element['type']}/{element.get('id')}",
        stars=tags.get('stars'),
        cuisine=tags.get('cuisine'),
        other_names=_english_name(tags),
        **_facts(tags),
    )
