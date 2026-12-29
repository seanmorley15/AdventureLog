import hashlib

from django.conf import settings


def nominatim_url(operation: str) -> str:
    base_url = settings.NOMINATIM_BASE_URL or 'https://nominatim.openstreetmap.org'
    return f"{base_url.rstrip('/')}/{operation}"


def endpoint_cache_key(*urls: str) -> str:
    # The cache normalizes case and punctuation, which can distinguish URL paths and ports.
    return hashlib.sha256(repr(urls).encode()).hexdigest()
