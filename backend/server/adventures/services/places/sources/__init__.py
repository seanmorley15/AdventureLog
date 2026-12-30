"""
The services places come from, each a module that turns its provider's answers into ``Place``s.

A source knows nothing of the others. It has a ``NAME`` (in the API), a ``LABEL`` (in messages) and
a ``MAX_RADIUS_M``, and answers ``search``, ``nearby``, ``at``, ``address``, ``details`` and
``describe``. Any of them may return None: the source has no such lookup, and is skipped. ``nearby``
is told when it is a ``top_up`` of places another source already gave, which a slow one must not hold up.

A source that finds places by name says whether its search is ``THOROUGH``. One that is not is quick,
but misses what a place is also called.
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
    The sources that find places by name and tell what is at a point, preferred first.

    With a Photon server, Google and the public Nominatim server are not asked, unless a Nominatim
    address is set too.
    """
    if settings.PHOTON_URL:
        return [photon, osm] if settings.NOMINATIM_BASE_URL else [photon]
    return active_sources()


def search_as_you_type() -> bool:
    """Whether a search may run at every pause in typing. The public Nominatim server forbids it."""
    own_nominatim = settings.NOMINATIM_BASE_URL and 'nominatim.openstreetmap.org' not in settings.NOMINATIM_BASE_URL
    return bool(settings.PHOTON_URL or settings.GOOGLE_MAPS_API_KEY or own_nominatim)
