"""Photon, a search engine for OpenStreetMap, over HTTP: place search and reverse geocoding."""
from typing import Dict, List, Optional, Tuple

import requests

from django.conf import settings

from core import http
from core.cache import cached_provider, coordinate_key, endpoint_cache_key
from core.results import ProviderResult

# How far from a point its nearest address may be. Photon looks 1 km away by itself, which finds
# nothing in empty country.
REVERSE_RADIUS_KM = 20
# From 0 to 1: how much being well known counts against being near.
KNOWN_FAR_AWAY = 0.4


def _features(operation: str, params: Dict, language: Optional[str]) -> ProviderResult[List[Dict]]:
    """
    The GeoJSON features Photon answers with. No error ever holds the address, which may carry a key.

    The language goes in a header: Photon knows only a few, and refuses a ``lang`` it does not know
    where it answers the header with the local names.
    """
    headers = {'User-Agent': settings.EXTERNAL_USER_AGENT}
    if language:
        headers['Accept-Language'] = language.replace('_', '-')
    if settings.PHOTON_API_KEY:
        if not settings.PHOTON_URL.lower().startswith('https://'):
            return ProviderResult(error='Photon API keys require HTTPS')
        headers['X-Api-Key'] = settings.PHOTON_API_KEY
    try:
        response = http.get(
            f"{settings.PHOTON_URL.rstrip('/')}/{operation}", params=params, headers=headers, timeout=(2, 5),
            allow_redirects=False,
        )
        if response.status_code != 200:
            return ProviderResult(error='Photon service error')
        features = response.json()['features']
        for feature in features:
            # Without these it is not an answer of Photon's.
            _ = feature['properties'].keys(), feature['geometry']['coordinates'][1]
        return ProviderResult(data=features)
    except (requests.exceptions.RequestException, ValueError, AttributeError, LookupError, TypeError):
        return ProviderResult(error='Photon service error')


@cached_provider(
    'photon_search',
    lambda query, limit, language, near=None: (
        endpoint_cache_key(settings.PHOTON_URL), query, limit, language or '', near or '',
    ),
    settings.OSM_CACHE_TIMEOUT,
)
def search_places(
    query: str, limit: int, language: Optional[str], near: Optional[Tuple[float, float]] = None
) -> ProviderResult[List[Dict]]:
    """``near`` (lat, lon) prefers what is around a point, unless something far away is much better known."""
    params = {'q': query, 'limit': limit}
    if near:
        params.update(lat=near[0], lon=near[1], location_bias_scale=KNOWN_FAR_AWAY)
    return _features('api', params, language)


@cached_provider(
    'photon_reverse',
    lambda lat, lon, language: (
        endpoint_cache_key(settings.PHOTON_URL), coordinate_key(lat, 5), coordinate_key(lon, 5), language or '',
    ),
    settings.OSM_CACHE_TIMEOUT,
)
def reverse_geocode(lat: float, lon: float, language: Optional[str]) -> ProviderResult[List[Dict]]:
    """What is nearest to a point, at most one feature. Without a ``language`` the names are the local ones."""
    return _features('reverse', {'lat': lat, 'lon': lon, 'limit': 1, 'radius': REVERSE_RADIUS_KM}, language)
