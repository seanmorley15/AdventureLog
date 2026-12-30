"""
A small map in the place of a missing photo.

One picture per spot, drawn once in the background and kept in the media storage, never as one of
an item's photos. It can be deleted at any time: it is drawn again when it is next looked at.
"""

import hashlib
import logging
from typing import Optional, Tuple

from django.conf import settings
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from core.geo import point_to_lat_lon

from .drawing import draw_map
from .tiles import MapSourceError, is_openfreemap

logger = logging.getLogger(__name__)

__all__ = ['MapSourceError', 'is_openfreemap', 'map_picture', 'spot_of', 'store_map_picture']

# Raise it when the drawing changes: every picture is then drawn again.
VERSION = 2
# A spot is not asked for again while it waits for the worker, or right after it failed.
ASKED_SECONDS = 60 * 60


def _name(lat, lon) -> str:
    # About ten meters: two items at one address share a picture.
    spot = f'{VERSION}:{lat:.4f}:{lon:.4f}'
    return f'map-pictures/{hashlib.sha256(spot.encode()).hexdigest()}.webp'


def _asked_key(name: str) -> str:
    return f'asked:{name}'


def spot_of(item) -> Tuple[Optional[float], Optional[float]]:
    """Where a location, a stay or a journey is, as latitude and longitude. A journey is where it ends."""
    point = item.coordinates if hasattr(item, 'coordinates') else item.destination or item.origin
    return point_to_lat_lon(point)


def map_picture(item) -> Optional[bytes]:
    """The stored map of where an item is. ``None`` when there is none yet: it is then drawn in the background."""
    lat, lon = spot_of(item)
    if not settings.MAP_PICTURES or lat is None or lon is None:
        return None
    name = _name(lat, lon)
    try:
        with default_storage.open(name) as stored:
            return stored.read()
    except FileNotFoundError:
        pass
    if cache.add(_asked_key(name), True, ASKED_SECONDS):
        from adventures.tasks import draw_map_picture

        draw_map_picture.defer(model_label=item._meta.label, item_id=str(item.pk))
    return None


def store_map_picture(lat, lon) -> bool:
    """Draw and keep the map around a spot, unless it is there. Raises ``MapSourceError``."""
    name = _name(lat, lon)
    if default_storage.exists(name):
        return False
    default_storage.save(name, ContentFile(draw_map(lat, lon)))
    # So that it is drawn again if someone deletes the file.
    cache.delete(_asked_key(name))
    return True
