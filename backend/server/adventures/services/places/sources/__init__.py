"""
The services places come from, each a module that turns its provider's answers into ``Place``s.

A source knows nothing of the others. It has a ``NAME`` (in the API), a ``LABEL`` (in messages) and
a ``MAX_RADIUS_M``, and answers ``search``, ``nearby``, ``at``, ``address``, ``details`` and
``describe``. Any of them may return None: the source has no such lookup, and is skipped. ``nearby``
is told when it is a ``top_up`` of places another source already gave, which a slow one must not hold up.
"""

from typing import Optional

from django.conf import settings

from adventures.services.places.sources import google, osm, photon
from core.errors import ServiceError


def active_sources(only: Optional[str] = None) -> list:
    """The sources that are on, preferred first: the one place that decides it. ``only`` asks for one by name."""
    if only == google.NAME and not settings.GOOGLE_MAPS_API_KEY:
        raise ServiceError('Google Maps is not configured.', code='not_configured', status=503)
    sources = [google, osm] if settings.GOOGLE_MAPS_API_KEY else [osm]
    return [source for source in sources if only in (None, source.NAME)]


def geocoders() -> list:
    """
    The sources that find places by name and tell what is at a point: only Photon where a server
    is set, so that what people type and where they are goes to nobody else.
    """
    return [photon] if settings.PHOTON_URL else active_sources()


def search_as_you_type() -> bool:
    """Whether a search may run at every pause in typing. The public Nominatim server forbids it."""
    return bool(settings.PHOTON_URL or settings.GOOGLE_MAPS_API_KEY or settings.NOMINATIM_BASE_URL)
