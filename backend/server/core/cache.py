import hashlib
import logging
from typing import Callable, Optional, TypeVar
from urllib.parse import quote

from django.conf import settings
from django.core.cache import cache
from django.core.cache.backends.base import InvalidCacheKey

from core.results import ProviderResult

logger = logging.getLogger(__name__)

T = TypeVar('T')


def build_cache_key(prefix: str, *parts: str) -> str:
    # Memcached rejects whitespace and control characters. Encoding rather than replacing them
    # keeps different text, in any alphabet, on different keys.
    encoded_parts = [quote((part or '').strip().lower(), safe='') for part in parts]
    normalized = ':'.join(part for part in encoded_parts if part)
    key = f'{prefix}:{normalized}' if normalized else prefix
    if len(key) > 200:
        digest = hashlib.sha256(f'{prefix}:{normalized}'.encode()).hexdigest()
        return f'{prefix}:{digest}'
    return key


def endpoint_cache_key(*urls: str) -> str:
    """The key part for a configurable service address, so answers from two servers stay apart."""
    # Hashed because an address can hold an API key, and its letter case matters.
    return hashlib.sha256(repr(urls).encode()).hexdigest()


def get_cached(prefix: str, *parts: str) -> Optional[T]:
    try:
        return cache.get(build_cache_key(prefix, *parts))
    except InvalidCacheKey:
        logger.warning('Skipping invalid cache key for prefix %s', prefix)
        return None


def set_cached(prefix: str, *parts: str, value: T, timeout: Optional[int] = None) -> T:
    try:
        cache.set(
            build_cache_key(prefix, *parts),
            value,
            timeout or getattr(settings, 'EXTERNAL_API_CACHE_TIMEOUT', 60 * 60 * 24),
        )
    except InvalidCacheKey:
        logger.warning('Unable to store cache key for prefix %s', prefix)
    return value


def get_or_fetch_cached(
    prefix: str,
    *parts: str,
    fetch_fn: Callable[[], Optional[T]],
    timeout: Optional[int] = None,
) -> Optional[T]:
    cached = get_cached(prefix, *parts)
    if cached is not None:
        return cached

    value = fetch_fn()
    if value is not None:
        set_cached(prefix, *parts, value=value, timeout=timeout)
    return value


def cached_provider(prefix: str, key_fn: Callable[..., tuple], timeout: Optional[int] = None):
    """
    Cache a provider call that returns a ``ProviderResult``.

    Only a successful result (``data`` present, no error) is stored, so a timeout or
    a provider error is retried on the next request. ``key_fn`` receives the call's
    arguments and returns the key parts; it must not include API keys or user ids, so
    the cached data is the same for everyone. Never use this for user-scoped
    integrations (Immich, Strava).
    """
    import functools

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            parts = tuple(str(part) for part in key_fn(*args, **kwargs))
            cached = get_cached(prefix, *parts)
            if cached is not None:
                return ProviderResult(data=cached)
            result = func(*args, **kwargs)
            if getattr(result, 'error', None) is None and getattr(result, 'data', None) not in (None, {}, []):
                set_cached(prefix, *parts, value=result.data, timeout=timeout)
            return result

        return wrapper

    return decorator


def coordinate_key(value, places: int) -> str:
    """A coordinate rounded for a cache key (5 places is about 1 m, 3 about 100 m)."""
    try:
        return f'{float(value):.{places}f}'
    except (TypeError, ValueError):
        return str(value)
