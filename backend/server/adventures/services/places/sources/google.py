"""Google Places as a place source."""

from typing import Any, Dict, List, Optional, Tuple

from django.conf import settings

from adventures.providers import google
from adventures.services.geocoding.naming import first_preferred_location_name
from adventures.services.places.categories import Category
from adventures.services.places.descriptions import add_section
from adventures.services.places.matching import normalize_name
from adventures.services.places.model import Address, Place
from adventures.services.places.photos import proxy_photo_url
from core.errors import ServiceError
from core.results import ProviderResult

NAME = 'google'
LABEL = 'Google Places'
MAX_RADIUS_M = 50000
THOROUGH = True

PRICE_LEVELS = {
    'PRICE_LEVEL_FREE': 0,
    'PRICE_LEVEL_INEXPENSIVE': 1,
    'PRICE_LEVEL_MODERATE': 2,
    'PRICE_LEVEL_EXPENSIVE': 3,
    'PRICE_LEVEL_VERY_EXPENSIVE': 4,
}
ADDRESS_TYPES = {
    'locality': 'city',
    'sublocality': 'neighborhood',
    'administrative_area_level_1': 'region',
    'administrative_area_level_2': 'county',
    'country': 'country',
    'premise': 'building',
    'point_of_interest': 'poi',
    'route': 'road',
    'street_address': 'address',
}
# What each part of a geocoded address is called in our own matching.
ADDRESS_PARTS = {
    'country': 'country',
    'administrative_area_level_1': 'state',
    'administrative_area_level_2': 'county',
    'administrative_area_level_3': 'municipality',
    'locality': 'city',
    'sublocality': 'suburb',
    'neighborhood': 'neighbourhood',
    'route': 'road',
    'street_address': 'address',
}
# The parts of an address that name the place itself, the best first.
PLACE_PARTS = (
    'premise', 'point_of_interest', 'establishment', 'subpremise', 'natural_feature', 'airport', 'park',
    'tourist_attraction', 'shopping_mall', 'university', 'school', 'hospital',
)
# Whose place name is the best, of all the addresses at a point.
BEST_NAMED = (
    'point_of_interest', 'establishment', 'premise', 'subpremise', 'tourist_attraction', 'park', 'airport',
    'shopping_mall', 'university', 'school', 'hospital', 'street_address', 'route',
)
EXACT_AS_A_STREET = {
    'street_address', 'route', 'premise', 'subpremise', 'establishment', 'point_of_interest', 'intersection',
}
DOWN = 'Google Maps could not be reached.'
MIN_RATING = 3.0
MIN_REVIEWS_FOR_RATING_FILTER = 10


def search(
    query: str, limit: int, language: Optional[str], near: Optional[Tuple[float, float]] = None
) -> ProviderResult[List[Place]]:
    """The names come in Google's default language, whatever the reader's. ``near`` is not used."""
    return _by_importance(google.search_places(query, settings.GOOGLE_MAPS_API_KEY, max_results=limit))


def nearby(
    lat: float, lon: float, radius_m: float, category: Category, language: Optional[str], top_up: bool
) -> ProviderResult[List[Place]]:
    answer = google.nearby_recommendations(
        lat, lon, radius_m, settings.GOOGLE_MAPS_API_KEY, list(category.google_types), language_code=language or ''
    )
    places = []
    for raw in filter(_worth_visiting, answer.data or []):
        place = _place(raw)
        # The number as it is dialled there.
        place.phone_number = raw.get('nationalPhoneNumber') or place.phone_number
        place.review_count = place.review_count or 0
        places.append(place)
    return ProviderResult(data=places, error=answer.error)


def at(lat: float, lon: float, language: Optional[str], name: Optional[str] = None) -> List[Place]:
    """The best-known places within a few metres of a point, or those around it called ``name``."""
    key = settings.GOOGLE_MAPS_API_KEY
    if name:
        answer = google.search_places(name, key, max_results=5, near=(lat, lon), language=language)
    else:
        answer = google.search_nearby(lat, lon, key, language)
    return _by_importance(answer).data


def details(place_id: str) -> Optional[Place]:
    raw = google.fetch_place_details(place_id, settings.GOOGLE_MAPS_API_KEY).data
    if raw is None:
        return None
    place = _place(raw)
    place.description = _long_description(raw)
    place.description_source = NAME if place.description else None
    return place


def describe(name: str, place_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """What Google says of a place, given its id or found by its name. Never what it says of another."""
    place = _described(place_id) if place_id else _named(name)
    if not (place and place.description):
        return None
    return {'extract': place.description, 'title': place.name or None, 'source': NAME}


def _described(place_id: str) -> Place:
    place = details(place_id)
    if place is None:
        raise ServiceError(DOWN, code='upstream_error', status=502)
    return place


def _named(name: str) -> Optional[Place]:
    """
    The one place of that name, with its description, or None.

    Names may differ in words of the address: "Louvre Museum Paris" is the Louvre Museum in Paris.
    """
    def words(text):
        return set(normalize_name(text).split())

    answer = google.search_places(name, settings.GOOGLE_MAPS_API_KEY, max_results=8)
    if answer.error:
        raise ServiceError(DOWN, code='upstream_error', status=502)
    places = [place for place in map(_place, answer.data or []) if words(place.name)]
    exact = [place for place in places if normalize_name(place.name) == normalize_name(name)]
    found = exact or [place for place in places if words(place.name) ^ words(name) <= words(place.address)]
    if len(found) != 1:
        return None
    [place] = found
    if not place.description:
        return _described(place.place_id) if place.place_id else None
    place.description = add_section(None, 'About', place.description)
    return place


def _long_description(raw: Dict[str, Any]) -> Optional[str]:
    """Google's summary of a place and two of its reviews that say something, as Markdown."""
    reviews = [(_text(review.get('text')) or '').strip() for review in raw.get('reviews') or []]
    reviews = [f'- {review}' for review in reviews if len(review) >= 40][:2]
    text = add_section(None, 'About', _text(raw.get('editorialSummary')))
    return add_section(text, 'Visitor Highlights', '\n'.join(reviews))


def address(
    lat: float, lon: float, language: Optional[str], local_names: bool = False
) -> Optional[ProviderResult[Address]]:
    """It knows the addresses at a point in English only, and not which place its map shows there."""
    if local_names:
        return None
    answer = google.reverse_geocode(lat, lon, settings.GOOGLE_MAPS_API_KEY)
    if answer.error:
        return ProviderResult(error=answer.error)
    results = answer.data.get('results') or [{}]
    nearest = next((result for result in results if 'plus_code' not in result.get('types', [])), results[0])
    return ProviderResult(data=Address(
        parts=_address_parts(nearest.get('address_components', [])),
        name=_spot_name(results),
        street=nearest.get('formatted_address') if EXACT_AS_A_STREET & set(nearest.get('types', [])) else None,
    ))


def _address_parts(components: List[Dict[str, Any]]) -> Dict[str, Any]:
    parts, codes = {}, {}
    for component in components:
        name = component.get('long_name')
        for kind in component.get('types', []):
            codes[kind] = component.get('short_name')
            if kind == 'postal_town':
                parts.setdefault('city', name)
            elif kind in ADDRESS_PARTS or kind.startswith('sublocality_level_'):
                parts[ADDRESS_PARTS.get(kind, 'suburb')] = name
    country, state = codes.get('country'), codes.get('administrative_area_level_1')
    if country:
        parts['ISO3166-1'] = country
    if country and state:
        parts['ISO3166-2-lvl1'] = f'{country}-{state}'
    return parts


def _spot_name(results: List[Dict[str, Any]]) -> Optional[str]:
    """The best name for what is at a point: of a place there, else the address."""
    def rank(result):
        types = result.get('types', [])
        return next((i for i, kind in enumerate(BEST_NAMED) if kind in types), len(BEST_NAMED))

    def place_name(result):
        parts = result.get('address_components', [])
        part = next((part for kind in PLACE_PARTS for part in parts if kind in part.get('types', [])), {})
        return part.get('long_name') or part.get('short_name')

    return first_preferred_location_name(map(place_name, sorted(results, key=rank))) or first_preferred_location_name(
        [result.get('formatted_address') for result in results], allow_address_fallback=True
    )


def _text(value: Any) -> Optional[str]:
    """Google wraps texts in an object, except in its older API."""
    return value.get('text') if isinstance(value, dict) else value


def _worth_visiting(raw: Dict[str, Any]) -> bool:
    location = raw.get('location') or {}
    if location.get('latitude') is None or location.get('longitude') is None:
        return False
    if not _text(raw.get('displayName')) or not raw.get('id'):
        return False
    if raw.get('businessStatus') in ('CLOSED_PERMANENTLY', 'CLOSED_TEMPORARILY'):
        return False
    rating, reviews = raw.get('rating'), raw.get('userRatingCount') or 0
    return not (rating and rating < MIN_RATING and reviews >= MIN_REVIEWS_FOR_RATING_FILTER)


def _by_importance(answer: ProviderResult) -> ProviderResult[List[Place]]:
    places = [_place(raw) for raw in answer.data or []]
    places.sort(key=lambda place: place.importance or 0, reverse=True)
    return ProviderResult(data=places, error=answer.error)


def _place(raw: Dict[str, Any]) -> Place:
    location = raw.get('location') or {}
    types = raw.get('types') or []
    rating, reviews = raw.get('rating'), raw.get('userRatingCount')
    price = raw.get('priceLevel')
    return Place(
        name=_text(raw.get('displayName')),
        lat=location.get('latitude'),
        lon=location.get('longitude'),
        sources=[NAME],
        powered_by='google',
        id=f"google:{raw.get('id')}",
        external_id=raw.get('id'),
        place_id=raw.get('id'),
        category=_category(types),
        type=types[0] if types else None,
        types=types,
        address=raw.get('formattedAddress'),
        addresstype=ADDRESS_TYPES.get(types[0]) if types else None,
        description=_text(raw.get('editorialSummary')),
        website=raw.get('websiteUri'),
        phone_number=raw.get('internationalPhoneNumber') or raw.get('nationalPhoneNumber'),
        google_maps_url=raw.get('googleMapsUri'),
        photos=_photo_urls(raw.get('photos') or []),
        rating=rating,
        review_count=reviews,
        importance=round(rating * reviews / 100, 2) if rating is not None and reviews else None,
        # The older API sends the number itself.
        price_level=price if isinstance(price, int) else PRICE_LEVELS.get(price),
        business_status=raw.get('businessStatus'),
        is_verified=raw.get('businessStatus') == 'OPERATIONAL',
        is_open_now=(raw.get('currentOpeningHours') or {}).get('openNow'),
        opening_hours=(raw.get('regularOpeningHours') or {}).get('weekdayDescriptions') or None,
    )


def _photo_urls(photos: List[Dict[str, Any]]) -> List[str]:
    """App addresses for a place's photos; the Google key stays on the server."""
    return [
        proxy_photo_url(name=photo.get('name'), reference=photo.get('photo_reference'))
        for photo in photos[:5]
        if photo.get('name') or photo.get('photo_reference')
    ]


def _category(types: List[str]) -> Optional[str]:
    """The AdventureLog category that fits a searched place."""
    if 'restaurant' in types:
        return 'food'
    if 'lodging' in types:
        return 'accommodation'
    if 'park' in types or 'natural_feature' in types:
        return 'nature'
    if 'museum' in types or 'tourist_attraction' in types:
        return 'attraction'
    if 'locality' in types or 'administrative_area_level_1' in types:
        return 'region'
    return types[0] if types else None
