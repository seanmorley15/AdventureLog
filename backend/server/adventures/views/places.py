"""Looking places up with the map providers: search, details, reverse geocoding, descriptions, images."""

import logging

import requests
from django.conf import settings
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from adventures.serializers.places import (
    DescriptionQuerySerializer,
    DescriptionSerializer,
    ImageLookupQuerySerializer,
    ImageLookupSerializer,
    PlaceDetailsQuerySerializer,
    PlacePhotoQuerySerializer,
    PlaceDetailsSerializer,
    PlaceSearchQuerySerializer,
    PlaceSearchResponseSerializer,
    PlaceSearchResultSerializer,
    ReverseGeocodeQuerySerializer,
    ReverseGeocodeSerializer,
)
from adventures.services.descriptions.google import fetch_google_description
from adventures.services.descriptions.wikipedia import WikipediaDescriptionService
from adventures.services.geocoding.reverse import reverse_geocode
from adventures.services.places import engine
from adventures.services.places.photos import PHOTO_ERROR_MESSAGES, PhotoError, fetch_google_photo
from adventures.throttling import ExternalGeocodeThrottle, ExternalWikipediaThrottle, PlacePhotoThrottle
from adventures.utils.language import resolve_request_language
from core.exceptions import APIError
from core.serializers import validated

logger = logging.getLogger(__name__)

_UPSTREAM = OpenApiResponse(description='The provider failed (`upstream_error`).')
_NOT_FOUND = OpenApiResponse(description='Nothing was found (`not_found`).')


class PlacesViewSet(viewsets.ViewSet):
    """
    Lookups against the map and encyclopedia providers.

    Google is used when the server has a Google Maps API key, with OpenStreetMap as the
    fallback; descriptions and pictures come from Wikipedia unless Google is asked for.
    Results are cached on the server.
    """

    openapi_tags = ['Places']
    throttle_classes = [ExternalGeocodeThrottle]

    @extend_schema(parameters=[PlaceSearchQuerySerializer], responses=PlaceSearchResponseSerializer)
    @action(detail=False, methods=['get'])
    def search(self, request):
        """
        Search for places

        Finds places by name or address, or what is at a `lat,lon` point. When every provider
        fails the answer is still 200, with no results and a `warning`.
        """
        query = validated(PlaceSearchQuerySerializer, request.query_params)['q']
        found = engine.search(query, language=resolve_request_language(request))
        body = {
            'count': len(found.places),
            'results': PlaceSearchResultSerializer(found.places, many=True).data,
            'provider_used': found.used,
            'providers_attempted': list(found.counts),
        }
        if not found.places:
            body['warning'] = found.warnings[0]
        return Response(body)

    @extend_schema(
        parameters=[PlaceDetailsQuerySerializer],
        responses={200: PlaceDetailsSerializer, 502: _UPSTREAM},
    )
    @action(detail=False, methods=['get'])
    def details(self, request):
        """
        Get a place's details

        Address, contact details, rating and a short description for a `place_id` from a search.
        """
        params = validated(PlaceDetailsQuerySerializer, request.query_params)
        place = engine.details(params['place_id'], params['name'], language=resolve_request_language(request))
        if not place:
            raise APIError(
                'Unable to enrich place description', code='upstream_error', status=status.HTTP_502_BAD_GATEWAY
            )
        return Response(PlaceDetailsSerializer(place).data)

    @extend_schema(
        parameters=[ReverseGeocodeQuerySerializer],
        responses={200: ReverseGeocodeSerializer, 502: _UPSTREAM},
    )
    @action(detail=False, methods=['get'])
    def reverse(self, request):
        """
        Reverse geocode a point

        The country, region and city at a point, matched to AdventureLog's world data, and
        whether you have visited them.
        """
        params = validated(ReverseGeocodeQuerySerializer, request.query_params)
        selection = reverse_geocode(
            params['lat'], params['lon'], request.user, language=resolve_request_language(request)
        )
        data = selection.data
        if isinstance(data, dict) and data.get('error'):
            raise APIError(
                'No place could be found for these coordinates.', code='upstream_error',
                status=status.HTTP_502_BAD_GATEWAY,
            )
        place = data['place'] and PlaceSearchResultSerializer(data['place']).data
        return Response({**data, 'place': place})

    @extend_schema(
        parameters=[DescriptionQuerySerializer],
        responses={200: DescriptionSerializer, 404: _NOT_FOUND, 502: _UPSTREAM,
                   503: OpenApiResponse(description='`source=google` but Google Maps is not set up (`not_configured`).')},
    )
    @action(detail=False, methods=['get'], url_path='description', throttle_classes=[ExternalWikipediaThrottle])
    def describe(self, request):
        """
        Get a description

        A short plain-text description of a place or topic from Wikipedia, or from Google's
        place summary and reviews with `source=google`.
        """
        params = validated(DescriptionQuerySerializer, request.query_params)
        name = params['name'].strip()
        try:
            if params['source'] == 'google':
                if not (getattr(settings, 'GOOGLE_MAPS_API_KEY', '') or '').strip():
                    raise RuntimeError('google_maps_disabled')
                page = fetch_google_description(name, place_id=params.get('place_id') or None)
            else:
                service = WikipediaDescriptionService()
                page = service.get_description(name, service.get_language(params.get('lang')))
        except RuntimeError:
            raise APIError('Google Maps is not configured on this server.', code='not_configured', status=503)
        except (requests.exceptions.RequestException, ValueError):
            logger.exception('Failed to fetch a description for %s', name)
            raise APIError('The description service could not be reached.', code='upstream_error', status=502)
        if not page:
            raise APIError('No description found.', code='not_found', status=status.HTTP_404_NOT_FOUND)
        return Response(page)

    @extend_schema(
        parameters=[ImageLookupQuerySerializer],
        responses={200: ImageLookupSerializer, 404: _NOT_FOUND, 502: _UPSTREAM},
    )
    @action(detail=False, methods=['get'], throttle_classes=[ExternalWikipediaThrottle])
    def images(self, request):
        """
        Find pictures

        Up to eight pictures of a place or topic from Wikipedia, for importing into a record
        with `POST /api/images/import-from-urls/`.
        """
        params = validated(ImageLookupQuerySerializer, request.query_params)
        service = WikipediaDescriptionService()
        try:
            images = service.get_images(params['name'].strip(), service.get_language(params.get('lang')))
        except (requests.exceptions.RequestException, ValueError):
            logger.exception('Failed to fetch Wikipedia images')
            raise APIError('Wikipedia could not be reached.', code='upstream_error', status=502)
        if not images:
            raise APIError('No pictures found.', code='not_found', status=status.HTTP_404_NOT_FOUND)
        return Response({'images': images})

    @extend_schema(
        parameters=[PlacePhotoQuerySerializer],
        responses={
            (200, 'image/*'): OpenApiResponse(response=bytes, description='The photo.'),
            404: _NOT_FOUND,
            502: _UPSTREAM,
            503: OpenApiResponse(description='Google Maps is not configured (`not_configured`).'),
            504: OpenApiResponse(description='Google was too slow (`upstream_timeout`).'),
        },
    )
    @action(detail=False, methods=['get'], throttle_classes=[PlacePhotoThrottle])
    def photo(self, request):
        """
        Get a Google place photo

        The picture behind a `photos` address from a place search or recommendation. The server
        fetches it from Google with its own API key, so the key never reaches the browser. Only
        signed-in users can use it, and the browser does not keep a copy.
        """
        params = validated(PlacePhotoQuerySerializer, request.query_params)
        try:
            image = fetch_google_photo(name=params.get('name'), reference=params.get('reference'), size=params['size'])
        except PhotoError as exc:
            if exc.status >= 500 and exc.code != 'not_configured':
                logger.warning('Google photo fetch failed: %s', exc.code)
            raise APIError(PHOTO_ERROR_MESSAGES[exc.code], code=exc.code, status=exc.status)
        response = HttpResponse(image['content'], content_type=image['content_type'])
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
