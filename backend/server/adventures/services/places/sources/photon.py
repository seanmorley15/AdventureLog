"""OpenStreetMap through a Photon server, in place of Nominatim: places by name, and what is at a point."""

from dataclasses import replace
from typing import Any, Dict, List, Optional, Tuple

from adventures.providers import photon
from adventures.services.places.matching import coordinates
from adventures.services.places.model import Address, Place
from adventures.services.places.sources.osm import NOT_A_PLACE, street_address
from core.geo import distance_km
from core.results import ProviderResult

NAME = 'photon'
THOROUGH = False

# What each part of an address is called in our own matching.
ADDRESS_PARTS = {
    'street': 'road',
    'locality': 'suburb',
    'district': 'city_district',
    'city': 'city',
    'county': 'county',
    'state': 'state',
    'country': 'country',
}
OSM_TYPES = {'N': 'node', 'W': 'way', 'R': 'relation'}
# Photon answers with the nearest thing, however far. Only this near is it what is at the point.
HERE_KM = 0.05
# Lines: the box around one is mostly not the line.
LINES = {'highway', 'waterway', 'railway', 'aerialway', 'route'}


def search(
    query: str, limit: int, language: Optional[str], near: Optional[Tuple[float, float]] = None
) -> ProviderResult[List[Place]]:
    point = coordinates(query)
    answer = photon.reverse_geocode(*point, language) if point else photon.search_places(query, limit, language, near)
    return ProviderResult(data=[_place(feature) for feature in answer.data or []], error=answer.error)


def at(lat: float, lon: float, language: Optional[str], name: Optional[str] = None) -> None:
    """Not a lookup of its own: the place comes along with the ``address``."""


def address(lat: float, lon: float, language: Optional[str], local_names: bool = False) -> ProviderResult[Address]:
    answer = photon.reverse_geocode(lat, lon, None if local_names else 'en')
    if answer.error:
        return ProviderResult(error=answer.error)
    if not answer.data:
        return ProviderResult(data=Address(parts={}, name=None, street=None))
    feature = answer.data[0]
    parts, place = _address_parts(feature), _place(feature)
    if _distance(feature, place, lat, lon) > HERE_KM:
        return ProviderResult(data=Address(parts=parts, name=None, street=None))
    is_place = feature['properties'].get('name') and place.category not in NOT_A_PLACE | LINES
    return ProviderResult(data=Address(
        parts=parts, name=place.name, street=street_address(parts),
        place=replace(place, lat=lat, lon=lon) if is_place else None,
    ))


def _address_parts(feature: Dict[str, Any]) -> Dict[str, Any]:
    known = feature['properties']
    parts = {ours: known.get(theirs) for theirs, ours in ADDRESS_PARTS.items()}
    # A street, a city or a state is itself that part of the address.
    if known.get('type') in ADDRESS_PARTS:
        parts[ADDRESS_PARTS[known['type']]] = known.get('name')
    parts.update(
        house_number=known.get('housenumber'), postcode=known.get('postcode'), country_code=known.get('countrycode'),
    )
    return {part: value for part, value in parts.items() if value}


def _place(feature: Dict[str, Any]) -> Place:
    known = feature['properties']
    lon, lat = feature['geometry']['coordinates'][:2]
    street = known.get('street') and ' '.join(filter(None, (known.get('housenumber'), known['street'])))
    osm_type, osm_id = OSM_TYPES.get(known.get('osm_type')), known.get('osm_id')
    area = (known.get(part) for part in ('district', 'city', 'county', 'state', 'postcode', 'country'))
    label = dict.fromkeys(filter(None, (known.get('name'), street, *area)))
    return Place(
        name=next(iter(label), None),
        lat=lat,
        lon=lon,
        sources=[NAME],
        powered_by=NAME,
        osm_id=f'{osm_type}/{osm_id}' if osm_type and osm_id else None,
        address=', '.join(label) or None,
        type=known.get('osm_value'),
        category=known.get('osm_key'),
        addresstype=known.get('type'),
    )


def _distance(feature: Dict[str, Any], place: Place, lat: float, lon: float) -> float:
    """In kilometres, and none inside the box around a large place."""
    box = None if place.category in LINES else feature['properties'].get('extent')
    west, north, east, south = box or (place.lon, place.lat, place.lon, place.lat)
    return distance_km(lat, lon, min(max(lat, south), north), min(max(lon, west), east))
