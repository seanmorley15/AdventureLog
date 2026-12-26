"""Endurain: read activities, and export them as GPX, with the user's API key.

``connection`` holds server URLs and the request helper, ``client`` calls the API,
``activities`` and ``gpx`` shape what comes back.
"""

from .activities import normalize_activity
from .client import (
    fetch_activity_by_id,
    fetch_user_activities,
    validate_connection,
)
from .connection import ENDURAIN_USER_AGENT, normalize_server_url
from .gpx import export_activity_gpx

__all__ = [
    'ENDURAIN_USER_AGENT', 'export_activity_gpx', 'fetch_activity_by_id', 'fetch_user_activities',
    'normalize_activity', 'normalize_server_url', 'validate_connection',
]
