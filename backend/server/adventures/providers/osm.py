import hashlib

from django.conf import settings


def nominatim_url(operation: str) -> str:
    base_url = settings.NOMINATIM_BASE_URL or 'https://nominatim.openstreetmap.org'
    return f"{base_url.rstrip('/')}/{operation}"


def endpoint_cache_key(*urls: str) -> str:
    # Hashed because an address can hold an API key, and its letter case matters.
    return hashlib.sha256(repr(urls).encode()).hexdigest()
