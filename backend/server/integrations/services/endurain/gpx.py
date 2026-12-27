"""An Endurain activity's track, as a GPX file."""

from integrations.errors import IntegrationError
from integrations.models import EndurainIntegration

from .client import api_get
from .responses import invalid_response, read_json


def export_activity_gpx(integration: EndurainIntegration, activity_id: str) -> bytes:
    """The GPX file Endurain writes for the activity."""
    response = api_get(integration, f'/activities/{activity_id}/export', params={'format': 'gpx'})
    if response.status_code in (400, 404):
        raise IntegrationError(
            'This activity has no GPS track.', code='endurain.gpx_unavailable', status_code=404,
        )
    if not response.headers.get('Content-Type', '').startswith('application/gpx+xml'):
        read_json(response, 'Failed to fetch the GPS track.')
        raise invalid_response()
    return response.content
