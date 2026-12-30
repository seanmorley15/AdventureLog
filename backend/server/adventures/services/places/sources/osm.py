"""OpenStreetMap as a place source: Nominatim for names, Overpass for what is around a point."""

from typing import Any, Dict, List, Optional

from adventures.providers import nominatim, overpass
from adventures.services.geocoding.naming import extract_osm_location_name, looks_like_street_address
from adventures.services.places.model import Place
from adventures.services.recommendations.categories import Category
from core.results import ProviderResult

NAME = 'osm'
LABEL = 'OpenStreetMap'
MAX_RADIUS_M = 10000

TYPE_TAGS = ('tourism', 'leisure', 'amenity', 'natural', 'historic', 'attraction', 'shop', 'sport')
# Objects whose name is not that of a place to visit.
NOT_A_PLACE = {'highway', 'boundary', 'place', 'landuse'}


def search(query: str, limit: int, language: Optional[str]) -> ProviderResult[List[Place]]:
    answer = nominatim.search_places(query, limit=limit, language=language)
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
    """Not a lookup of its own: Nominatim names the place along with the address. See ``place_at``."""


def details(place_id: str) -> None:
    """None of its places has a ``place_id``."""


def place_at(raw: Optional[Dict[str, Any]], lat: float, lon: float, language: Optional[str]) -> Optional[Place]:
    """The place in Nominatim's answer for a point, or None: it answers with the nearest thing, however far."""
    if not raw or not raw.get('name') or raw.get('category') in NOT_A_PLACE:
        return None
    try:
        south, north, west, east = (float(edge) for edge in raw['boundingbox'])
        margin = 0.0005  # some 50 m
        if not (south - margin <= lat <= north + margin and west - margin <= lon <= east + margin):
            return None
    except (KeyError, TypeError, ValueError):
        pass
    name = extract_osm_location_name(raw, language)
    if looks_like_street_address(name):
        return None
    tags = raw.get('extratags') or {}
    return _named_place(
        raw, name=name, lat=lat, lon=lon,
        other_names=[raw['name'], (raw.get('namedetails') or {}).get('name')],
        website=tags.get('website') or tags.get('contact:website'),
        phone_number=tags.get('phone') or tags.get('contact:phone'),
    )


def overpass_query(category: Category, lat: float, lon: float, radius_m: float) -> str:
    """Rounded coordinates make nearby searches share a cache entry."""
    around = f'(around:{int(min(radius_m, MAX_RADIUS_M))},{round(lat, 4)},{round(lon, 4)})'
    selectors = '\n'.join(f'  nwr["{tag}"~"^({pattern})$"]{around};' for tag, pattern in category.osm_selectors)
    return f'[out:json][timeout:8];\n(\n{selectors}\n);\nout center tags 80;'


def _number(value: Any) -> Optional[float]:
    """Nominatim sends its numbers as text."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _named_place(raw: Dict[str, Any], **known) -> Place:
    """A place from Nominatim."""
    return Place(
        sources=[NAME], powered_by='nominatim', address=raw.get('display_name'), type=raw.get('type'),
        category=raw.get('category'), addresstype=raw.get('addresstype'), **known,
    )


def _tagged_place(element: Dict[str, Any]) -> Optional[Place]:
    """A place from Overpass, or None when it has no name, position or type, or is no longer there."""
    tags = element.get('tags') or {}
    # Areas have a center instead of a position of their own.
    position = element if element.get('lat') is not None else element.get('center') or {}
    lat, lon = position.get('lat'), position.get('lon')
    name = tags.get('name') or tags.get('official_name') or tags.get('alt_name')
    types = [tags[tag] for tag in TYPE_TAGS if tags.get(tag)]
    if not name or lat is None or lon is None or not types:
        return None
    if tags.get('disused') or tags.get('construction') or tags.get('abandoned'):
        return None

    street = ' '.join(filter(None, (tags.get('addr:street'), tags.get('addr:housenumber'))))
    area = tags.get('addr:suburb') or tags.get('addr:neighbourhood')
    address = (street, area, *(tags.get(f'addr:{part}') for part in ('city', 'state', 'postcode', 'country')))
    return Place(
        name=name,
        lat=lat,
        lon=lon,
        sources=[NAME],
        id=f"osm:{element['type']}:{element.get('id')}",
        external_id=str(element.get('id')),
        type=types[0],
        types=types,
        address=', '.join(filter(None, address)) or None,
        description=tags.get('description') or tags.get('note'),
        website=tags.get('website') or tags.get('contact:website') or tags.get('url'),
        phone_number=tags.get('phone') or tags.get('contact:phone'),
        photos=[tags['image']] if tags.get('image', '').startswith('http') else [],
        is_verified=bool(tags.get('wikipedia') or tags.get('wikidata')),
        opening_hours=[tags['opening_hours']] if tags.get('opening_hours') else None,
        osm_type=element['type'],
        wikipedia=tags.get('wikipedia'),
        wikidata=tags.get('wikidata'),
        stars=tags.get('stars'),
        cuisine=tags.get('cuisine'),
    )
