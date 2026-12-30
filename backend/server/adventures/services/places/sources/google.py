"""Google Places as a place source."""

from typing import Any, Dict, List, Optional

from django.conf import settings

from adventures.providers import google
from adventures.services.places.model import Place
from adventures.services.places.photos import proxy_photo_url
from adventures.services.recommendations.categories import Category
from core.results import ProviderResult

NAME = 'google'
LABEL = 'Google Places'
MAX_RADIUS_M = 50000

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
MIN_RATING = 3.0
MIN_REVIEWS_FOR_RATING_FILTER = 10


def search(query: str, limit: int, language: Optional[str]) -> ProviderResult[List[Place]]:
    """The names come in Google's default language, whatever the reader's."""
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
    place.description = long_description(raw)
    place.description_source = NAME if place.description else None
    return place


def long_description(raw: Dict[str, Any]) -> Optional[str]:
    """Google's summary of a place and two of its reviews that say something, as Markdown."""
    parts = []
    summary = (_text(raw.get('editorialSummary')) or '').strip()
    if summary:
        parts.append(f'### About\n\n{summary}')
    reviews = [(_text(review.get('text')) or '').strip() for review in raw.get('reviews') or []]
    reviews = [f'- {review}' for review in reviews if len(review) >= 40][:2]
    if reviews:
        parts.append('### Visitor Highlights\n\n' + '\n'.join(reviews))
    return '\n\n'.join(parts) or None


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
