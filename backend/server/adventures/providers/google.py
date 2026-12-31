"""Google Maps Platform over HTTP: place search and details, geocoding and nearby places."""
import logging
from typing import Dict, List, Optional, Tuple

import requests

from core import http
from core.results import ProviderResult

# Google's Maps Platform terms allow caching only place IDs and coordinates, so Google
# results are never cached here. See documentation/docs/configuration/caching.md.

logger = logging.getLogger(__name__)

SEARCH_URL = "https://places.googleapis.com/v1/places:searchText"
DETAILS_URL = "https://places.googleapis.com/v1/places/{place_id}"
NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"

SEARCH_FIELD_MASK = (
    "places.id,places.displayName.text,places.formattedAddress,places.location,"
    "places.types,places.rating,places.userRatingCount,places.websiteUri,"
    "places.nationalPhoneNumber,places.internationalPhoneNumber,"
    "places.editorialSummary.text,places.googleMapsUri,places.photos.name"
)

DETAILS_FIELD_MASK = (
    "id,displayName.text,formattedAddress,location,editorialSummary.text,types,"
    "rating,userRatingCount,websiteUri,nationalPhoneNumber,"
    "internationalPhoneNumber,googleMapsUri,reviews.text.text"
)

# Only the fields the results use, as Google's policy asks (and cheaper).
RECOMMENDATION_FIELD_MASK = (
    "places.id,"
    "places.displayName.text,"
    "places.formattedAddress,"
    "places.location,"
    "places.types,"
    "places.rating,"
    "places.userRatingCount,"
    "places.businessStatus,"
    "places.priceLevel,"
    "places.websiteUri,"
    "places.googleMapsUri,"
    "places.nationalPhoneNumber,"
    "places.editorialSummary.text,"
    "places.photos.name,"
    "places.currentOpeningHours.openNow,"
    "places.regularOpeningHours.weekdayDescriptions"
)


def search_places(
    query: str,
    api_key: str,
    max_results: int = 20,
    near: Optional[Tuple[float, float]] = None,
    language: Optional[str] = None,
) -> ProviderResult[List[Dict]]:
    """Places by name or address. ``near`` (lat, lon) puts those around a point first."""
    if not api_key:
        return ProviderResult(error="Google Maps API key not configured")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": SEARCH_FIELD_MASK,
    }
    payload = {
        "textQuery": query,
        "maxResultCount": max_results,
    }
    if near:
        payload["locationBias"] = {
            "circle": {"center": {"latitude": near[0], "longitude": near[1]}, "radius": 500.0}
        }
    if language:
        payload["languageCode"] = language

    try:
        response = http.post(SEARCH_URL, json=payload, headers=headers, timeout=(2, 5))
        response.raise_for_status()
        data = response.json() or {}
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting Google Maps")
    except requests.exceptions.RequestException:
        return ProviderResult(error="Google Maps service error")

    return ProviderResult(data=data.get("places", []))


def fetch_place_details(place_id: str, api_key: str) -> ProviderResult[Dict]:
    if not api_key:
        return ProviderResult(error="Google Maps API key not configured")

    headers = {
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": DETAILS_FIELD_MASK,
    }

    try:
        response = http.get(
            DETAILS_URL.format(place_id=place_id),
            headers=headers,
            timeout=(2, 6),
        )
        response.raise_for_status()
        data = response.json() or {}
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting Google Maps")
    except requests.exceptions.RequestException:
        return ProviderResult(error="Google Maps service error")

    return ProviderResult(data=data)


def reverse_geocode(lat: float, lon: float, api_key: str) -> ProviderResult[Dict]:
    """The addresses at a point, in English like the world data they are matched to."""
    if not api_key:
        return ProviderResult(error="Google Maps API key not configured")

    params = {"latlng": f"{lat},{lon}", "key": api_key, "language": "en"}

    try:
        response = http.get(GEOCODE_URL, params=params, timeout=(2, 5))
        response.raise_for_status()
        data = response.json() or {}
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting Google Maps")
    except requests.exceptions.RequestException:
        return ProviderResult(error="Google Maps service error")

    status = data.get("status")
    if status and status != "OK":
        return ProviderResult(error=f"Google Maps geocoding error: {status}")

    return ProviderResult(data=data)


def search_nearby(lat: float, lon: float, api_key: str, language: Optional[str] = None) -> ProviderResult[List[Dict]]:
    """The best-known places within a few metres of a point, with the fields a search has."""
    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": SEARCH_FIELD_MASK,
    }
    payload = {
        "maxResultCount": 20,
        "rankPreference": "POPULARITY",
        "locationRestriction": {
            "circle": {
                "center": {"latitude": float(lat), "longitude": float(lon)},
                "radius": 45.0,
            }
        },
    }
    if language:
        payload["languageCode"] = language

    try:
        response = http.post(NEARBY_URL, headers=headers, json=payload, timeout=(2, 5))
        response.raise_for_status()
        places = (response.json() or {}).get("places", [])
    except requests.exceptions.RequestException as error:
        logger.warning("Google nearby search failed: %s", getattr(error.response, "text", error))
        return ProviderResult(error="Google Maps nearby search error")

    return ProviderResult(data=places)


def nearby_recommendations(
    lat: float,
    lon: float,
    radius: float,
    api_key: str,
    included_types: List[str],
    max_results: int = 20,
    language_code: str = '',
) -> ProviderResult[List[Dict]]:
    if not api_key:
        return ProviderResult(error="Google Maps API key not configured")

    headers = {
        "Content-Type": "application/json",
        "X-Goog-Api-Key": api_key,
        "X-Goog-FieldMask": RECOMMENDATION_FIELD_MASK,
    }
    payload = {
        "includedTypes": included_types,
        "maxResultCount": max_results,
        "rankPreference": "POPULARITY",
        **({"languageCode": language_code} if language_code else {}),
        "locationRestriction": {
            "circle": {
                "center": {"latitude": float(lat), "longitude": float(lon)},
                "radius": float(radius),
            }
        },
    }

    try:
        response = http.post(NEARBY_URL, json=payload, headers=headers, timeout=15)
        response.raise_for_status()
        data = response.json() or {}
    except requests.exceptions.Timeout:
        return ProviderResult(error="Google Places API timeout")
    except requests.exceptions.RequestException as e:
        # If v1 API returns 400 Bad Request, attempt legacy Places NearbySearch as a fallback
        try:
            status = getattr(e.response, 'status_code', None)
        except Exception:
            status = None

        if status == 400:
            # Legacy NearbySearch
            try:
                legacy_url = "https://maps.googleapis.com/maps/api/place/nearbysearch/json"
                params = {
                    'key': api_key,
                    'location': f"{lat},{lon}",
                    'radius': int(min(radius, 50000)),
                    # Use the first included type as the 'type' or use keyword
                }
                if included_types:
                    params['type'] = included_types[0]
                if language_code:
                    params['language'] = language_code

                legacy_resp = http.get(legacy_url, params=params, timeout=10)
                legacy_resp.raise_for_status()
                legacy_data = legacy_resp.json() or {}
                places = []
                for item in legacy_data.get('results', [])[:max_results]:
                    loc = item.get('geometry', {}).get('location', {})
                    photos = item.get('photos') or []
                    places.append({
                        'id': item.get('place_id'),
                        'displayName': item.get('name'),
                        'formattedAddress': item.get('vicinity') or item.get('formatted_address'),
                        'location': {'latitude': loc.get('lat'), 'longitude': loc.get('lng')},
                        'types': item.get('types'),
                        'rating': item.get('rating'),
                        'userRatingCount': item.get('user_ratings_total') or item.get('userRatingCount'),
                        'businessStatus': None,
                        'priceLevel': item.get('price_level'),
                        'websiteUri': None,
                        'googleMapsUri': None,
                        'nationalPhoneNumber': None,
                        'internationalPhoneNumber': None,
                        'editorialSummary': None,
                        'photos': [{'photo_reference': p.get('photo_reference')} for p in photos],
                        'currentOpeningHours': {'openNow': item.get('opening_hours', {}).get('open_now')} if item.get('opening_hours') else None,
                        'regularOpeningHours': None,
                    })

                return ProviderResult(data=places)
            except requests.exceptions.RequestException:
                return ProviderResult(error="Google Places API error")

        return ProviderResult(error="Google Places API error")

    return ProviderResult(data=data.get("places", []))
