"""Calling the Endurain API with the user's API key."""

import logging
from datetime import date, datetime
from urllib.parse import urlparse
import requests
from integrations.errors import IntegrationError
from integrations.models import EndurainIntegration

from .connection import ENDURAIN_USER_AGENT, api_url, assert_host_not_metadata, endurain_request, format_server_url
from .responses import invalid_response, read_json

logger = logging.getLogger(__name__)

# Endurain caps page size at 200 and rejects larger num_records values.
MAX_ACTIVITY_PAGE_SIZE = 200


def api_get(integration: EndurainIntegration, path: str, *, params: dict | None = None) -> requests.Response:
    """GET from the Endurain API. Raises when the key is refused or the server isn't available."""
    # Re-check resolved IPs on each outbound call to mitigate DNS rebinding to metadata.
    hostname = urlparse(format_server_url(integration.server_url)).hostname
    if hostname:
        assert_host_not_metadata(hostname)

    url = api_url(integration.server_url, path)
    try:
        response = endurain_request(
            'GET',
            url,
            headers={'X-API-Key': integration.api_key, 'User-Agent': ENDURAIN_USER_AGENT},
            params=params,
            timeout=20,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        logger.error('Endurain API request failed %s: %s', url, exc)
        raise IntegrationError(
            'Unable to communicate with Endurain server.',
            code='endurain.connection_failed',
        ) from exc

    if response.is_redirect:
        raise IntegrationError(
            'Unexpected redirect from Endurain server.',
            code='endurain.connection_failed',
        )
    if response.status_code == 401:
        raise IntegrationError(
            "Endurain didn't accept the API key. It may have expired or been revoked. "
            'Create a new one and connect again.',
            code='endurain.reconnect_required',
            status_code=401,
            status=400,
        )
    if response.status_code == 403:
        raise IntegrationError(
            "This API key can't read activities. Create one with the activities:read scope.",
            code='endurain.missing_scope',
            status_code=403,
            status=400,
        )
    # 502 and 504 come from a proxy in front of an Endurain that is restarting.
    if response.status_code in (502, 503, 504):
        raise IntegrationError(
            'Endurain is busy or finishing an upgrade. Try again later.',
            code='endurain.unavailable',
            status_code=response.status_code,
            status=503,
        )
    return response


def validate_connection(integration: EndurainIntegration) -> None:
    """Confirm the API key can read this user's activities."""
    fetch_user_activities(integration, page_number=1, num_records=1)


def _parse_date_param(value: str | None) -> date | None:
    if not value:
        return None
    try:
        if 'T' in value:
            return datetime.fromisoformat(value.replace('Z', '+00:00')).date()
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def fetch_user_activities(
    integration: EndurainIntegration,
    *,
    start_date: str | None = None,
    end_date: str | None = None,
    page_number: int = 1,
    num_records: int = 50,
) -> list[dict]:
    params = {
        'page_number': max(1, int(page_number)),
        'num_records': min(MAX_ACTIVITY_PAGE_SIZE, max(1, int(num_records))),
    }
    parsed_start = _parse_date_param(start_date)
    parsed_end = _parse_date_param(end_date)
    if parsed_start:
        params['start_date'] = parsed_start.isoformat()
    if parsed_end:
        params['end_date'] = parsed_end.isoformat()

    response = api_get(integration, '/activities', params=params)
    # Endurain always has this route, so its absence means another server or a wrong path.
    if response.status_code == 404:
        raise invalid_response()
    data = read_json(response, 'Failed to fetch activities.')
    if not isinstance(data, dict) or not isinstance(data.get('items'), list):
        raise invalid_response()
    return data['items']


def fetch_activity_by_id(integration: EndurainIntegration, activity_id: str) -> dict:
    response = api_get(integration, f'/activities/{activity_id}')
    if response.status_code == 404:
        raise IntegrationError('Activity not found.', code='endurain.activity_not_found', status_code=404)
    data = read_json(response, 'Failed to fetch activity.')
    if not isinstance(data, dict):
        raise invalid_response()
    return data
