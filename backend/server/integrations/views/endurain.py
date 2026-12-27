import logging

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core.exceptions import APIError
from core.serializers import validated
from integrations.models import EndurainIntegration
from integrations.serializers import EndurainIntegrationSerializer
from integrations.services.endurain import (
    export_activity_gpx,
    fetch_activity_by_id,
    fetch_user_activities,
    normalize_activity,
    normalize_server_url,
    validate_connection,
)
from integrations.throttling import EndurainAuthThrottle

logger = logging.getLogger(__name__)


class EndurainActivitiesQuerySerializer(serializers.Serializer):
    start_date = serializers.CharField(required=False, help_text='ISO 8601 date; activities from this day.')
    end_date = serializers.CharField(required=False, help_text='ISO 8601 date; activities until this day.')
    page = serializers.IntegerField(default=1, min_value=1)
    per_page = serializers.IntegerField(default=50, min_value=1, max_value=200)


ENDURAIN_ACTIVITY = {
    'type': 'object',
    'description': 'An activity normalized from Endurain, in the same units as Strava activities, with `export_gpx`.',
}
ACTIVITY_ID = OpenApiParameter(
    'activity_id', OpenApiTypes.UUID, OpenApiParameter.PATH, description='The Endurain activity id.'
)
_NOT_CONNECTED = OpenApiResponse(description='You have not connected Endurain (`endurain.not_authorized`).')
_REFUSED = OpenApiResponse(description='Endurain refused the API key (`endurain.reconnect_required`, '
                           '`endurain.missing_scope`), is not version 0.22 or newer (`endurain.invalid_response`) or '
                           'could not be reached (`endurain.connection_failed`, `endurain.invalid_server_url`).')
_UPSTREAM = OpenApiResponse(description='Endurain answered with an error (`endurain.fetch_failed`).')
_UNAVAILABLE = OpenApiResponse(description='Endurain is busy or finishing an upgrade (`endurain.unavailable`).')

# Endurain's ids are UUIDs. Anything else is a 404 here and never becomes part of a path there.
_ACTIVITY_PATH = r'activities/(?P<activity_id>[0-9a-fA-F-]{36})'


class EndurainViewSet(viewsets.GenericViewSet):
    """
    Your connection to an Endurain fitness server, for importing activities. Routed as a
    singleton. The API key is never returned.
    """

    openapi_tags = ['Integrations']
    queryset = EndurainIntegration.objects.none()
    serializer_class = EndurainIntegrationSerializer

    def get_throttles(self):
        if getattr(self, 'action', None) == 'connect':
            return [EndurainAuthThrottle()]
        return super().get_throttles()

    def get_integration(self):
        integration = EndurainIntegration.objects.filter(user=self.request.user).first()
        if integration is None:
            raise APIError(
                'Connect Endurain first.', code='endurain.not_authorized', status=status.HTTP_404_NOT_FOUND
            )
        return integration

    @extend_schema(responses={200: EndurainIntegrationSerializer, 404: _NOT_CONNECTED})
    def retrieve(self, request):
        """Get your Endurain connection"""
        return Response(EndurainIntegrationSerializer(self.get_integration()).data)

    @extend_schema(responses={204: OpenApiResponse(description='Disconnected.'), 404: _NOT_CONNECTED})
    def destroy(self, request):
        """Disconnect Endurain"""
        self.get_integration().delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(
        request=EndurainIntegrationSerializer,
        responses={
            201: EndurainIntegrationSerializer,
            400: _REFUSED,
            409: OpenApiResponse(description='Already connected (`endurain.integration_exists`).'),
            429: OpenApiResponse(description='Too many attempts. This limit is always on.'),
            502: _UPSTREAM,
            503: _UNAVAILABLE,
        },
    )
    @action(detail=False, methods=['post'], url_path='connect')
    def connect(self, request):
        """
        Connect Endurain

        Needs Endurain 0.22 or newer and an API key with the `activities:read` scope. Checks
        them against the server before saving.
        """
        if EndurainIntegration.objects.filter(user=request.user).exists():
            raise APIError(
                'Endurain is already connected. Disconnect first to reconnect.',
                code='endurain.integration_exists', status=status.HTTP_409_CONFLICT,
            )
        params = validated(EndurainIntegrationSerializer, request.data)
        integration = EndurainIntegration(
            user=request.user, server_url=normalize_server_url(params['server_url']), api_key=params['api_key'],
        )
        validate_connection(integration)
        integration.save()
        return Response(EndurainIntegrationSerializer(integration).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[EndurainActivitiesQuerySerializer],
        responses={
            200: inline_serializer('EndurainActivityList', fields={
                'activities': serializers.ListField(child=serializers.DictField()),
                'count': serializers.IntegerField(help_text='Activities on this page.'),
                'page': serializers.IntegerField(),
                'per_page': serializers.IntegerField(),
            }),
            400: _REFUSED,
            404: _NOT_CONNECTED,
            502: _UPSTREAM,
            503: _UNAVAILABLE,
        },
    )
    @action(detail=False, methods=['get'], url_path='activities')
    def activities(self, request):
        """
        List your Endurain activities

        A page at a time, optionally between two dates.
        """
        params = validated(EndurainActivitiesQuerySerializer, request.query_params)
        integration = self.get_integration()
        raw_activities = fetch_user_activities(
            integration,
            start_date=params.get('start_date'),
            end_date=params.get('end_date'),
            page_number=params['page'],
            num_records=params['per_page'],
        )
        activities = [normalize_activity(activity, integration.server_url) for activity in raw_activities]
        return Response({
            'activities': activities,
            'count': len(activities),
            'page': params['page'],
            'per_page': params['per_page'],
        })

    @extend_schema(
        parameters=[ACTIVITY_ID],
        responses={
            200: ENDURAIN_ACTIVITY,
            400: _REFUSED,
            404: _NOT_CONNECTED,
            502: _UPSTREAM,
            503: _UNAVAILABLE,
        },
    )
    @action(detail=False, methods=['get'], url_path=_ACTIVITY_PATH)
    def activity_detail(self, request, activity_id=None):
        """Get an Endurain activity"""
        integration = self.get_integration()
        activity = fetch_activity_by_id(integration, activity_id)
        return Response(normalize_activity(activity, integration.server_url))

    @extend_schema(
        parameters=[ACTIVITY_ID],
        responses={
            (200, 'application/gpx+xml'): OpenApiResponse(response=bytes, description='The GPX track.'),
            400: _REFUSED,
            404: OpenApiResponse(description='No such activity, or it has no GPS data (`endurain.gpx_unavailable`).'),
            502: _UPSTREAM,
            503: _UNAVAILABLE,
        },
    )
    @action(detail=False, methods=['get'], url_path=f'{_ACTIVITY_PATH}/gpx')
    def activity_gpx(self, request, activity_id=None):
        """
        Download an activity's GPX track

        The file Endurain writes for the activity, for attaching to an AdventureLog activity.
        """
        gpx_bytes = export_activity_gpx(self.get_integration(), activity_id)
        response = HttpResponse(gpx_bytes, content_type='application/gpx+xml')
        response['Content-Disposition'] = f'attachment; filename="endurain-{activity_id}.gpx"'
        return response
