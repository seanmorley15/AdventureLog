"""Places worth visiting near a point, from Google and OpenStreetMap."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import viewsets
from rest_framework.response import Response

from adventures.serializers.places import RecommendationQuerySerializer, RecommendationResponseSerializer
from adventures.services.places import engine
from adventures.services.places.categories import resolve_category_key
from adventures.throttling import ExternalRecommendationsThrottle
from adventures.utils.language import resolve_request_language
from core.errors import ServiceError
from core.exceptions import APIError
from core.serializers import validated


class RecommendationsViewSet(viewsets.ViewSet):
    openapi_tags = ['Places']
    throttle_classes = [ExternalRecommendationsThrottle]
    list_returns_object = True

    @extend_schema(
        parameters=[RecommendationQuerySerializer],
        responses={
            200: RecommendationResponseSerializer,
            400: OpenApiResponse(description='Invalid input, or `location` could not be found (`location_not_found`).'),
            503: OpenApiResponse(description='No source could be reached (`upstream_error`) or Google was asked for but is not configured (`not_configured`).'),
        },
    )
    def list(self, request):
        """
        Find recommendations nearby

        Places to see, eat, drink or stay within `radius` meters of a point, ranked by quality and
        distance. Google results are topped up with OpenStreetMap when Google finds few places, and
        the same place from both is merged. Give the point as `lat` and `lon`, or as a `location`
        name to look up first.
        """
        params = validated(RecommendationQuerySerializer, request.query_params)
        lang = resolve_request_language(request)
        lat, lon = params.get('lat'), params.get('lon')
        if lat is None or lon is None:
            answer = engine.search(params['location'], language=lang)
            if answer.failed:
                raise ServiceError('The search is not available right now.', code='upstream_error', status=503)
            places = answer.places
            if not places or places[0].lat is None or places[0].lon is None:
                raise APIError('That location could not be found.', code='location_not_found')
            lat, lon = places[0].lat, places[0].lon

        found = engine.nearby(
            lat, lon, params['radius'], params['category'], limit=params['limit'], language=lang,
            only=None if params['sources'] == 'both' else params['sources'],
        )
        return Response(RecommendationResponseSerializer({
            'count': len(found.places),
            'category': resolve_category_key(params['category']),
            'results': found.places,
            'sources_used': {'google': 0, 'osm': 0, **found.counts, 'merged': found.repeated},
            'warnings': found.warnings,
        }).data)
