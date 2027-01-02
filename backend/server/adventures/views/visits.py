from django.db import transaction
from django.db.models import Prefetch, Q
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from adventures.access.audience import can_edit
from adventures.models import ContentAttachment, ContentImage, Visit
from adventures.permissions import IsOwnerOrSharedWithFullAccess
from adventures.serializers import CollectionItineraryItemSerializer, VisitSerializer
from adventures.serializers.day_plan import (
    MarkedVisitSerializer,
    UndoMarkResultSerializer,
    UndoMarkSerializer,
    VisitCreateResultSerializer,
)
from adventures.services import travelers
from adventures.services.day_plan.dates import is_visit_all_day, visit_local_dates
from adventures.services.day_plan.visit_sync import (
    link_stop,
    move_stop_to_visit,
    place_stop_for_visit,
    undo_mark,
    unlogged_stop_on,
)
from adventures.services.visited import ensure_not_in_future, resolve_visit_zone
from adventures.services.visit_access import (
    ensure_can_change_visit,
    ensure_can_move_trip_visit,
    ensure_travelers_share_trip_dates,
    ensure_visit_in_trip_dates,
    readable_visits_q,
)
from adventures.services.geocoding.assignment import geocode_and_assign_location
from core.openapi import ErrorSerializer
from core.serializers import validated
from core.sync import ClientIdsMixin, ConditionalWritesMixin


class VisitDeleteQuerySerializer(serializers.Serializer):
    for_everyone = serializers.BooleanField(
        default=False,
        help_text='Delete the visit for every traveler. Only the location owner may (whoever marked it uses '
        '`undo` instead). Otherwise only you are removed from it.',
    )


class VisitDetachedSerializer(serializers.Serializer):
    result = serializers.ChoiceField(choices=['detached'], help_text='Always `detached`.')


@extend_schema_view(
    destroy=extend_schema(
        description='A traveler is removed from the visit, which is deleted when they were its last traveler. '
        'The location owner deletes it for everyone with `for_everyone`, and without it deletes a visit nobody '
        'travelled on (whoever marked the visit takes it back with `undo`). 204 when the visit '
        'was deleted; 200 `{"result": "detached"}` when you came off it and it stays for its other travelers. '
        'The location owner not on a visit others travelled on gets 409 `visit_has_travelers`; anyone else not '
        'on it gets 403 `not_a_traveler`.',
        parameters=[VisitDeleteQuerySerializer],
        responses={
            200: OpenApiResponse(
                response=VisitDetachedSerializer,
                description='You were taken off the visit, which stays for its other travelers.',
            ),
            204: OpenApiResponse(description='The visit was deleted.'),
            403: OpenApiResponse(
                response=ErrorSerializer,
                description='`not_a_traveler`: you are neither on the visit nor the location owner; '
                '`permission_denied`: `for_everyone` from someone other than the location owner, or a viewer.'
            ),
            409: OpenApiResponse(
                response=ErrorSerializer,
                description='`visit_has_travelers`: others travelled on it; use `for_everyone`.',
            ),
        },
    ),
    list=extend_schema(
        description='Visits to locations you own or that are in collections you own or belong to, and that you '
        'may see: the ones you travelled on, the ones that belong to a trip you own or belong to, and every visit '
        'to a location you own. Others are left out (and a direct read is a 404).'
    ),
    create=extend_schema(
        description='Send `location`. A visit in the past makes the location visited, which also marks its '
        'region and city visited. With `collection` (a folder or trip you can edit that holds the location; '
        'otherwise 403) the visit belongs to it, and a stop of that trip on the visit\'s day with no visit yet '
        'is marked visited by it. With `place_on_day`, a trip location with no stop on the plan gets one on the '
        "visit's day, marked visited by it, when the trip has dates and that is one of its days (`placed_item`). "
        'Without `timezone`, the zone comes from `device_timezone` as described there.',
        responses={201: VisitCreateResultSerializer},
    ),
    partial_update=extend_schema(description='The location of a visit cannot be changed.'),
)
class VisitViewSet(ConditionalWritesMixin, ClientIdsMixin, viewsets.ModelViewSet):
    """
    Visits: the dates you were at a location, with notes and a time zone.

    Owners and editors of a collection the location is in can add and change its visits.
    """

    openapi_tags = ['Visits']
    queryset = Visit.objects.all()
    serializer_class = VisitSerializer
    permission_classes = [IsOwnerOrSharedWithFullAccess]

    def get_queryset(self):
        """
        Visits to locations you can read (you own the location, or own or belong to a collection
        holding it) that you may see (``visit_access``). Leaving also finds a visit you travelled
        on after losing the location, so you can still take yourself off it; nothing else does, so
        its notes and other people's activities stay out of reach.
        """
        if getattr(self, 'swagger_fake_view', False):
            return Visit.objects.none()
        user = self.request.user
        if not user or not user.is_authenticated:
            raise NotAuthenticated()
        reach = readable_visits_q(user)
        if self.action == 'leave':
            reach |= Q(pk__in=Visit.objects.filter(travelers=user).values('pk'))
        # What the serializer reads (travelers and who may see them), loaded once for the whole page.
        return Visit.objects.filter(reach).select_related('location').prefetch_related(
            'travelers', 'location__collections__shared_with', 'activities',
            Prefetch('images', queryset=ContentImage.objects.select_related('user')),
            Prefetch('attachments', queryset=ContentAttachment.objects.select_related('user')),
        )

    def perform_create(self, serializer):
        """
        Set the user when creating a visit and check permissions.
        """
        location = serializer.validated_data.get('location')

        if not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, location):
            raise PermissionDenied("You do not have permission to add a visit to this location.")
        data = serializer.validated_data
        trip = data.get('collection')
        if trip is not None and not (
            can_edit(self.request, trip) and trip.locations.filter(pk=location.pk).exists()
        ):
            raise PermissionDenied('You can only mark a visit from a collection you can edit that holds this location.')
        start, end = data.get('start_date'), data.get('end_date')
        trip_zone = trip.timezone if trip is not None else None
        # The trip's stop for this day, which the visit marks visited (as Mark visited on it would).
        stop = unlogged_stop_on(trip, location.pk, visit_local_dates(start, end, data.get('timezone') or trip_zone)[0])
        device_zone = data.pop('device_timezone', None)
        place_on_day = data.pop('place_on_day', False)
        if not data.get('timezone'):
            # No zone chosen: the stop's, the device's or the collection's, as Mark visited records.
            data['timezone'] = resolve_visit_zone(
                stop.timezone if stop else None, device_zone, trip_zone,
                visit_local_dates(start, end)[0] if is_visit_all_day(start, end) else None,
            )
        ensure_not_in_future(start, data.get('timezone'), end=end)
        ensure_visit_in_trip_dates(
            self.request, location, start, data.get('end_date'), data.get('timezone'), trip
        )

        # A visit nobody can be named on is refused whole: nothing is saved.
        with transaction.atomic():
            visit = serializer.save(created_by=travelers.account_of(self.request))
            link_stop(stop, visit)
            self._placed = place_stop_for_visit(trip, location.pk, visit) if place_on_day and stop is None else None
            people = serializer.validated_data.get('traveler_uuids')
            travelers.set_travelers(
                visit, people if people is not None else [self.request.user], self.request.user, fresh=True,
                collection=trip,
            )

        # This will update any visited regions or cities based on if it's now visited
        geocode_and_assign_location(str(location.id))

    def create(self, request, *args, **kwargs):
        """The new visit, with its trip's ``trip_visit`` and the stop ``place_on_day`` placed."""
        self._placed = None
        response = super().create(request, *args, **kwargs)
        if response.status_code == status.HTTP_201_CREATED:
            visit = Visit.objects.select_related('collection').get(pk=response.data['id'])
            placed = self._placed
            response.data['trip_visit'] = self._trip_visit(visit)
            response.data['placed_item'] = (
                CollectionItineraryItemSerializer(placed, context=self.get_serializer_context()).data if placed else None
            )
        return response

    def _trip_visit(self, visit):
        """The ``trip_visit`` now of ``visit``'s location on the trip it was marked from, or None."""
        return travelers.trip_visit_of(visit.collection, [visit.location_id], self.request).get(str(visit.location_id))

    def perform_update(self, serializer):
        instance = serializer.instance
        new_location = serializer.validated_data.get('location')
        
        # Prevent changing location after creation
        if new_location and new_location != instance.location:
            raise PermissionDenied("Cannot change visit location after creation. Create a new visit instead.")

        # Check permission for updates to the existing location
        if not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, instance.location):
            raise PermissionDenied("You do not have permission to update this visit.")
        ensure_can_change_visit(self.request, instance)
        # The trip a visit was marked from is fixed.
        serializer.validated_data.pop('collection', None)
        # Moving a visit's dates follows the trip rule; changing its notes or travelers does not.
        data = serializer.validated_data
        dates = {field: data.get(field, getattr(instance, field)) for field in ('start_date', 'end_date', 'timezone')}
        if any(dates[field] != getattr(instance, field) for field in dates):
            ensure_can_move_trip_visit(self.request, instance)
            ensure_not_in_future(dates['start_date'], dates['timezone'], end=dates['end_date'], visit=instance)
            ensure_visit_in_trip_dates(
                self.request, instance.location, dates['start_date'], dates['end_date'], dates['timezone'],
                instance.collection,
            )

        dates_moved = any(dates[field] != getattr(instance, field) for field in dates)
        old_days = visit_local_dates(instance.start_date, instance.end_date, instance.timezone)
        with transaction.atomic():
            visit = serializer.save()
            people = serializer.validated_data.get('traveler_uuids')
            if people is not None:
                travelers.set_travelers(visit, people, self.request.user)
            # A trip's visit is held to its trip's dates above; any other to those shared with its people.
            if visit.collection_id is None and old_days != visit_local_dates(
                visit.start_date, visit.end_date, visit.timezone
            ):
                ensure_travelers_share_trip_dates(self.request, visit, visit.travelers.all())
            if dates_moved:
                # Its stop follows it to the new day.
                move_stop_to_visit(visit)

        geocode_and_assign_location(str(instance.location.id))

    def destroy(self, request, *args, **kwargs):
        if self.perform_destroy(self.get_object()) == 'detached':
            return Response({'result': 'detached'})
        return Response(status=status.HTTP_204_NO_CONTENT)

    def perform_destroy(self, instance):
        """``'deleted'`` when the visit is gone, ``'detached'`` when only the requester came off it."""
        if not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, instance.location):
            raise PermissionDenied("You do not have permission to delete this visit.")

        params = validated(VisitDeleteQuerySerializer, self.request.query_params)
        return travelers.remove_or_delete(instance, self.request.user, params['for_everyone'])

    @extend_schema(
        request=None,
        responses={
            200: MarkedVisitSerializer,
            403: OpenApiResponse(response=ErrorSerializer, description='You cannot join this visit.'),
        },
    )
    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def join(self, request, pk=None):
        """
        Join a visit

        Adds you as a traveler. Any member of a collection holding the location may join a visit
        they can see (one of a trip they own or belong to), viewers included. People who cannot see
        the visit, such as a visit that belongs only to the owner's other trips, get a 404.
        """
        visit = self.get_object()
        travelers.join(visit, request.user)
        body = self.get_serializer(self.get_queryset().get(pk=visit.pk)).data
        return Response({**body, 'trip_visit': self._trip_visit(visit)})

    @extend_schema(
        request=UndoMarkSerializer,
        responses={
            200: UndoMarkResultSerializer,
            400: OpenApiResponse(
                response=ErrorSerializer,
                description='`invalid`: `placed_item` or `return_to_ideas` is a stop this visit does not log.',
            ),
            403: OpenApiResponse(
                response=ErrorSerializer,
                description='`permission_denied`: you did not mark this visit, or marked it over a minute ago.',
            ),
        },
    )
    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def undo(self, request, pk=None):
        """
        Undo marking a visit

        Whoever marked a visit takes it back within a minute of marking it: the visit is deleted for
        everyone, with `placed_item`, the stop the mark placed on the plan (`place_on_day`), and
        `return_to_ideas`, the stop the mark moved out of Ideas, goes back there. Other stops logging
        the visit stay; a stop already gone is skipped. All of it happens or none does. The
        e-mails to the people on the visit wait that minute, so none is sent. Answers with what
        changed on the plan and the location's `trip_visit` now.
        """
        visit = self.get_object()
        if not IsOwnerOrSharedWithFullAccess().has_object_permission(request, self, visit.location):
            raise PermissionDenied('You do not have permission to delete this visit.')
        data = validated(UndoMarkSerializer, request.data)
        trip, location_id = visit.collection, visit.location_id
        removed, moved = undo_mark(visit, request.user, data.get('placed_item'), data.get('return_to_ideas'))
        context = self.get_serializer_context()
        return Response({
            'removed_items': removed,
            'items': CollectionItineraryItemSerializer([moved] if moved else [], many=True, context=context).data,
            'location': str(location_id),
            'trip_visit': travelers.trip_visit_of(trip, [location_id], request).get(str(location_id)),
        })

    def _still_readable(self, request, visit):
        """The visit, or 204 when the requester can no longer read it."""
        still = self.get_queryset().filter(readable_visits_q(request.user), pk=visit.pk).first()
        if still is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(self.get_serializer(still).data)

    @extend_schema(
        request=None,
        responses={
            200: VisitSerializer,
            204: OpenApiResponse(
                description='The visit was deleted (you were its last traveler), or you can no longer read it.'
            ),
        },
    )
    @action(detail=True, methods=['post'], permission_classes=[IsAuthenticated])
    def leave(self, request, pk=None):
        """
        Leave a visit

        Removes you as a traveler. When nobody is left the visit is deleted. Answers with the
        visit, or 204 when it was deleted or you can no longer read its location (a traveler
        who has left the trip can still leave, but not read the visit).
        """
        visit = self.get_object()
        if travelers.leave(visit, request.user):
            return Response(status=status.HTTP_204_NO_CONTENT)
        return self._still_readable(request, visit)
