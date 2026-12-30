from django.conf import settings
import requests
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from adventures.services.places import engine
from core.exceptions import APIError
from integrations.errors import IntegrationError
from integrations.models import EndurainIntegration, ImmichIntegration, StravaToken, WandererIntegration
from integrations.serializers import IntegrationStatusSerializer, IntegrationTestResultSerializer
from integrations.services.endurain.client import validate_connection as validate_endurain
from integrations.services.wanderer import validate_wanderer_connection
from .immich import ImmichViewSet
from .strava import STRAVA_REQUEST_TIMEOUT, StravaViewSet


def immich_web_url(server_url):
    """The Immich web app's address: the saved API address without its ``/api`` suffix."""
    url = (server_url or '').rstrip('/')
    return url[: -len('/api')] if url.endswith('/api') else url


class IntegrationStatusView(APIView):
    openapi_tags = ['Integrations']

    @extend_schema(responses=IntegrationStatusSerializer)
    def get(self, request):
        """
        Get your integrations

        Which outside services you have connected, and which the server supports.
        """
        immich = ImmichIntegration.objects.filter(user=request.user).first()
        return Response({
            'immich': {
                'exists': immich is not None,
                'copy_locally': immich.copy_locally if immich else False,
                # Links such as a place's spot on the Immich map (#1117).
                'web_url': immich_web_url(immich.server_url) if immich else None,
            },
            'google_maps': settings.GOOGLE_MAPS_API_KEY != '',
            'photon': bool(settings.PHOTON_URL),
            'search_as_you_type': engine.search_as_you_type(),
            'strava': {
                'global': settings.STRAVA_CLIENT_ID != '' and settings.STRAVA_CLIENT_SECRET != '',
                'user': StravaToken.objects.filter(user=request.user).exists(),
            },
            'wanderer': {'exists': WandererIntegration.objects.filter(user=request.user).exists()},
            'endurain': {'exists': EndurainIntegration.objects.filter(user=request.user).exists()},
        })


def _test_immich(user):
    integration = ImmichIntegration.objects.filter(user=user).first()
    if integration is None:
        return 'immich.integration_missing', 'Connect Immich first.'
    ok, _, error = ImmichViewSet()._validate_immich_connection(integration.server_url, integration.api_key)
    return (None, None) if ok else ('immich.connection_failed', error)


def _test_wanderer(user):
    integration = WandererIntegration.objects.filter(user=user).first()
    if integration is None:
        return 'wanderer.not_connected', 'Connect Wanderer first.'
    validate_wanderer_connection(integration.server_url, integration.api_key)
    return None, None


def _test_endurain(user):
    integration = EndurainIntegration.objects.filter(user=user).first()
    if integration is None:
        return 'endurain.not_authorized', 'Connect Endurain first.'
    validate_endurain(integration)
    return None, None


def _test_strava(user):
    token = StravaViewSet().refresh_strava_token_if_needed(user)
    response = requests.get(
        'https://www.strava.com/api/v3/athlete',
        headers={'Authorization': f'Bearer {token.access_token}'},
        timeout=STRAVA_REQUEST_TIMEOUT,
    )
    if response.status_code in (401, 403):
        return 'strava.not_authorized', 'Strava rejected the saved connection. Reconnect Strava.'
    if response.status_code != 200:
        return 'strava.fetch_failed', 'Strava did not accept the request.'
    return None, None


_TESTS = {'immich': _test_immich, 'wanderer': _test_wanderer, 'endurain': _test_endurain, 'strava': _test_strava}


class IntegrationTestView(APIView):
    openapi_tags = ['Integrations']

    @extend_schema(
        request=None,
        parameters=[OpenApiParameter('name', str, OpenApiParameter.PATH, enum=sorted(_TESTS))],
        responses=IntegrationTestResultSerializer,
    )
    def post(self, request, name):
        """
        Test an integration's connection

        Makes the cheapest call the service allows with your saved credentials. Always answers 200:
        `ok` says whether it worked, and `code` and `message` say why not.
        """
        if name not in _TESTS:
            raise APIError('Unknown integration.', code='integration.unknown', status=status.HTTP_404_NOT_FOUND)
        try:
            code, message = _TESTS[name](request.user)
        except IntegrationError as exc:
            code, message = exc.code, exc.user_message
        except APIError as exc:
            code, message = exc.detail.code, str(exc.detail)
        except requests.RequestException:
            code, message = f'{name}.connection_failed', 'Could not reach the server.'
        return Response({'ok': code is None, 'code': code, 'message': message})
