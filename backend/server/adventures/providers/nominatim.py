"""Nominatim, OpenStreetMap's geocoder, over HTTP: place search and reverse geocoding."""
import time
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlsplit

import requests

from django.conf import settings
from django.core.cache import cache

from core import http
from core.cache import cached_provider, coordinate_key, endpoint_cache_key
from core.net import is_resolvable
from core.results import ProviderResult

# How far around a point a search prefers what it finds.
NEAR_DEGREES = 0.5
PUBLIC_SERVER = 'https://nominatim.openstreetmap.org'
MOST_WAITS = 3
# OpenStreetMap's usage policies ask clients to cache. One setting covers every OSM lookup.
OSM_CACHE_TIMEOUT = getattr(settings, 'OSM_CACHE_TIMEOUT', 60 * 60 * 24)


def _headers(language: Optional[str]) -> Dict[str, str]:
    headers = {"User-Agent": settings.EXTERNAL_USER_AGENT}
    if language:
        headers["Accept-Language"] = language
    return headers


def nominatim_url(operation: str) -> str:
    base_url = settings.NOMINATIM_BASE_URL or PUBLIC_SERVER
    return f"{base_url.rstrip('/')}/{operation}"


def _wait_for_turn(url: str) -> None:
    """The public server takes one request a second from everyone here together. Others are not held back."""
    if not url.startswith(PUBLIC_SERVER):
        return
    for _ in range(MOST_WAITS):
        now = time.time()
        if cache.add(f'nominatim_turn:{int(now)}', True, 10):
            return
        time.sleep(1 - now % 1)


# Names come back in the requested language, so the language is part of the key.
@cached_provider(
    'osm_search',
    lambda query, limit=20, language=None, near=None: (
        endpoint_cache_key(nominatim_url('search')), query, limit, language or '', near or '',
    ),
    OSM_CACHE_TIMEOUT,
)
def search_places(
    query: str,
    limit: int = 20,
    language: Optional[str] = None,
    near: Optional[Tuple[float, float]] = None,
) -> ProviderResult[List[Dict]]:
    """``near`` (lat, lon) prefers what is around a point."""
    headers = _headers(language)
    params = {
        "q": query,
        "format": "jsonv2",
        "namedetails": 1,
        "extratags": 1,
        "limit": limit,
    }
    if near:
        lat, lon = near
        params["viewbox"] = f'{lon - NEAR_DEGREES},{lat - NEAR_DEGREES},{lon + NEAR_DEGREES},{lat + NEAR_DEGREES}'

    url = nominatim_url('search')
    _wait_for_turn(url)
    try:
        response = http.get(url, headers=headers, params=params, timeout=(2, 5))
        response.raise_for_status()
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting OpenStreetMap")
    except requests.exceptions.RequestException:
        return ProviderResult(error="OpenStreetMap service error")

    try:
        data = response.json()
    except ValueError:
        # Nominatim answers blocks and rate limits with an HTML page, not JSON.
        return ProviderResult(error="OpenStreetMap returned an unreadable response")
    return ProviderResult(data=data or [])


@cached_provider(
    'osm_reverse',
    # Names come back in the requested language, so the language is part of the key.
    lambda lat, lon, language=None, **k: (
        endpoint_cache_key(nominatim_url('reverse')),
        coordinate_key(lat, 5),
        coordinate_key(lon, 5),
        language or '',
    ),
    OSM_CACHE_TIMEOUT,
)
def reverse_geocode(
    lat: float,
    lon: float,
    language: Optional[str] = None,
) -> ProviderResult[Dict]:
    url = nominatim_url('reverse')
    try:
        hostname = urlsplit(url).hostname
    except ValueError:
        hostname = None
    if not hostname or not is_resolvable(hostname):
        return ProviderResult(error="Unable to resolve OpenStreetMap service")

    params = {
        "format": "jsonv2",
        "addressdetails": 1,
        "namedetails": 1,
        "extratags": 1,
        "zoom": 18,
        "lat": lat,
        "lon": lon,
    }
    headers = _headers(language)

    _wait_for_turn(url)
    try:
        response = http.get(url, headers=headers, params=params, timeout=(1, 5))
        response.raise_for_status()
        data = response.json() or {}
    except requests.exceptions.Timeout:
        return ProviderResult(error="Request timed out while contacting OpenStreetMap")
    except (requests.exceptions.RequestException, ValueError):
        # Asked too often, it answers with a page instead of JSON.
        return ProviderResult(error="OpenStreetMap service error")

    return ProviderResult(data=data)
