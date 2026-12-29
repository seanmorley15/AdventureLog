from django.db.models import F
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from adventures.access.audience import can_edit, member_collections_q
from adventures.models import Activity, CollectionItineraryItem, Visit
from adventures.permissions import IsOwnerOrSharedWithFullAccess
from adventures.serializers import (
    ActivityAnalysisSerializer,
    ActivityAnalyzeRequestSerializer,
    ActivitySerializer,
    CollectionItineraryItemSerializer,
    VisitSerializer,
)
from adventures.serializers.collection import TripVisitSerializer
from adventures.serializers.day_plan import TRIP_VISIT_HELP, DayDateField, LogVisitSerializer
from adventures.services import travelers
from adventures.services.activities import analyze_track, prepare_activity_file, read_track, track_to_gpx
from adventures.services.day_plan import DayPlanError
from adventures.services.day_plan.files import activity_collection, promote_day_activity
from adventures.utils.geojson import gpx_bytes_to_geojson
from adventures.services.media_quota import get_uploaded_file_size, media_storage_room
from adventures.services.stored_files import delete_replaced_file
from adventures.services.visit_access import ensure_can_change_visit, readable_visits_q
from adventures.services.visited import where_ive_been_q
from core.exceptions import APIError
from core.queries import in_any
from core.serializers import validated


class ActivityListQuerySerializer(serializers.Serializer):
    limit = serializers.IntegerField(
        required=False, min_value=1, max_value=500, help_text='At most this many. All of them by default.'
    )
    offset = serializers.IntegerField(default=0, min_value=0, help_text='Skip this many.')


class ActivityLogVisitSerializer(LogVisitSerializer):
    placement = serializers.UUIDField(
        required=False, allow_null=True,
        help_text='The location stop to log it on, when the day has more than one.',
    )
    date = DayDateField(required=False, allow_null=True, help_text='The visit date, for an undated trip.')


_QUOTA = OpenApiResponse(description="The GPX file would exceed the owner's media storage (`media_quota_exceeded`).")


@extend_schema_view(
    list=extend_schema(
        description='Activities on the visits you may see at places you own or have been to (you are a traveler on '
        'one of its visits and still reach it through a collection), plus the day and Ideas activities of your '
        'trips: what your map shows. Other places of shared trips are left out here; their activities can still be '
        'read one by one. Each carries its whole track, so ask for a part at a time with `limit` and `offset` '
        'until you get fewer than `limit`. Newest first.',
        parameters=[ActivityListQuerySerializer],
    ),
    create=extend_schema(
        description='Attach it to a `visit`, a trip `day`, or a `collection` (its Ideas). Send `multipart/form-data` '
        'with a `gpx_file` (a GPX, FIT, TCX, KML or KMZ track) to fill in the activity: every field missing from the '
        'request is worked out from the file, and the file is stored as GPX. A visit activity belongs to you, the '
        'person adding it; a day or Ideas activity belongs to the collection owner.',
        responses={201: ActivitySerializer, 413: _QUOTA},
    ),
    update=extend_schema(responses={200: ActivitySerializer, 413: _QUOTA}),
    partial_update=extend_schema(
        description='The visit, day or collection cannot be changed. A new `gpx_file` replaces the track and fills '
        'the fields missing from the request.',
        responses={200: ActivitySerializer, 413: _QUOTA},
    ),
)
class ActivityViewSet(viewsets.ModelViewSet):
    """
    Activities: a hike, run, ride or other recorded outing, with distances, times and an optional GPX track.

    An activity is on a visit (of a location), on a trip day, or in a collection's Ideas.
    """

    openapi_tags = ['Activities']
    queryset = Activity.objects.all()
    serializer_class = ActivitySerializer
    permission_classes = [IsOwnerOrSharedWithFullAccess]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        """
        Returns activities based on location permissions.
        Users can only see activities in locations they have access to for editing/updating/deleting.
        This means they are either:
        - The owner of the location
        - The location is in a collection that is shared with the user
        - The location is in a collection that the user owns
        and the visit is one they may see (``services.visit_access``).
        """
        if getattr(self, 'swagger_fake_view', False):
            return Activity.objects.none()
        user = self.request.user
        authenticated = bool(user and user.is_authenticated)

        # Day activities and Ideas activities, through the collection's members and guest links.
        shown = [
            Activity.objects.filter(member_collections_q(self.request, 'day__collection__')).values('pk'),
            Activity.objects.filter(member_collections_q(self.request, 'collection__')).values('pk'),
        ]
        if authenticated:
            # Place activities, through the visits you may see at places you reach (``visit_access``).
            visits = Visit.objects.filter(readable_visits_q(user)).values_list('pk', flat=True)
            if self.action == 'list':
                # The list feeds your map: only places you own or have been to, not every place of every trip.
                # The ids are read first: as a subquery, PostgreSQL expects a few visits and compares
                # every activity with each of thousands.
                visits = list(visits.filter(where_ive_been_q(user, field='location_id')))
            shown.append(Activity.objects.filter(visit__in=visits).values('pk'))
        return self._with_related(Activity.objects.filter(in_any(*shown)))

    def list(self, request, *args, **kwargs):
        params = validated(ActivityListQuerySerializer, request.query_params)
        rows = self.get_queryset().order_by(F('start_date').desc(nulls_last=True), 'id')
        start = params['offset']
        rows = rows[start:start + params['limit']] if 'limit' in params else rows[start:]
        return Response(self.get_serializer(rows, many=True).data)

    @staticmethod
    def _with_related(queryset):
        """Load what ActivitySerializer reads per row (owner, day index, promoted copy's visit).

        Without this each activity in a list costs up to three more queries.
        """
        return queryset.select_related('user', 'visit', 'day', 'promoted_activity__visit')

    def _storage_owner(self, visit, day, ideas):
        if day is not None:
            return day.collection.user
        if ideas is not None:
            return ideas.user
        return visit.location.user

    def _assert_parent_access(self, visit, day, ideas):
        if day is not None:
            if not can_edit(self.request, day.collection):
                raise PermissionDenied("You do not have permission to add an activity to this day.")
            return
        if ideas is not None:
            if not can_edit(self.request, ideas):
                raise PermissionDenied("You do not have permission to add an activity to this collection.")
            return
        if visit is None or visit.location is None:
            raise APIError('An activity belongs to a visit, a trip day, or Ideas.', code='invalid')
        if not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, visit):
            raise PermissionDenied("You do not have permission to add an activity to this location.")
        ensure_can_change_visit(self.request, visit)

    def perform_create(self, serializer):
        """
        Set the user when creating an activity.

        A visit activity belongs to the person who added it, so it counts in their stats and goes with them when they leave. A
        day or Ideas activity is owned by the collection owner and does not create a visit. The
        track counts towards the storage of whoever the activity belongs to.
        """
        visit = serializer.validated_data.get('visit')
        day = serializer.validated_data.get('day')
        ideas = serializer.validated_data.get('collection')
        self._assert_parent_access(visit, day, ideas)
        owner = self._storage_owner(visit, day, ideas)

        uploader = self.request.user
        on_visit = day is None and ideas is None
        belongs_to = uploader if on_visit and uploader.is_authenticated else owner

        gpx_file = serializer.validated_data.get('gpx_file')
        if not gpx_file:
            serializer.save(user=belongs_to)
            return
        prepare_activity_file(serializer.validated_data, gpx_file)
        with media_storage_room(belongs_to, get_uploaded_file_size(serializer.validated_data['gpx_file'])):
            serializer.save(user=belongs_to)

    def perform_update(self, serializer):
        instance = serializer.instance
        new_visit = serializer.validated_data.get('visit')
        new_day = serializer.validated_data.get('day')
        new_collection = serializer.validated_data.get('collection')
        new_gpx_file = serializer.validated_data.get('gpx_file')

        if new_visit and new_visit != instance.visit:
            raise PermissionDenied("Cannot change activity visit after creation. Create a new activity instead.")
        if new_day and new_day != instance.day:
            raise PermissionDenied("Cannot change activity day after creation. Create a new activity instead.")
        if new_collection and new_collection != instance.collection:
            raise PermissionDenied("Cannot change activity collection after creation. Create a new activity instead.")

        parent_collection = activity_collection(instance)
        location = instance.visit.location if instance.visit_id else None
        if parent_collection is not None:
            if not can_edit(self.request, parent_collection):
                raise PermissionDenied("You do not have permission to update this activity.")
        elif location is not None:
            if not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, location):
                raise PermissionDenied("You do not have permission to update this activity.")
            ensure_can_change_visit(self.request, instance.visit)
        else:
            raise PermissionDenied("You do not have permission to update this activity.")

        if not new_gpx_file:
            serializer.save()
            return
        prepare_activity_file(serializer.validated_data, new_gpx_file)
        # The new track replaces the old one, so the old one stops counting.
        old_name = instance.gpx_file.name if instance.gpx_file else None
        size = get_uploaded_file_size(serializer.validated_data['gpx_file'])
        with media_storage_room(instance.user, size, exclude_names=[old_name]):
            serializer.save()
            # The old track is no longer referenced once the new one is saved.
            delete_replaced_file(Activity, 'gpx_file', old_name)

    @extend_schema(
        request={'multipart/form-data': ActivityAnalyzeRequestSerializer},
        responses={
            200: ActivityAnalysisSerializer,
            400: OpenApiResponse(description='Not a track file we can read (`activity.unreadable_track`).'),
        },
    )
    @action(detail=False, methods=['post'], url_path='analyze', parser_classes=[MultiPartParser])
    def analyze(self, request):
        """
        Read an activity file

        Reads a GPX, FIT, TCX, KML or KMZ file and returns every activity field it can fill (distance,
        elevation, times, speeds, sport, start point), where each one came from, and the track as
        GeoJSON for a preview. Nothing is saved: send the file again when creating the activity.
        """
        if not request.user.is_authenticated:
            raise NotAuthenticated()
        upload = validated(ActivityAnalyzeRequestSerializer, request.data)['file']
        track = read_track(upload)
        analysis = analyze_track(track)
        body = {
            'values': analysis.values,
            'sources': analysis.sources,
            'format': analysis.format,
            'point_count': analysis.point_count,
            'has_timestamps': analysis.has_timestamps,
            'has_elevation': analysis.has_elevation,
            'utc_offset_minutes': analysis.utc_offset_minutes,
            'warnings': analysis.warnings,
            'geojson': gpx_bytes_to_geojson(track_to_gpx(track)),
        }
        return Response(ActivityAnalysisSerializer(body).data)

    def perform_destroy(self, instance):
        parent_collection = activity_collection(instance)
        if parent_collection is not None:
            if not can_edit(self.request, parent_collection):
                raise PermissionDenied("You do not have permission to delete this activity.")
        else:
            location = instance.visit.location if instance.visit_id else None
            if location and not IsOwnerOrSharedWithFullAccess().has_object_permission(self.request, self, location):
                raise PermissionDenied("You do not have permission to delete this activity.")
            if location:
                ensure_can_change_visit(self.request, instance.visit)

        # The track goes with the row (adventures.signals): another activity may share the file.
        for image in instance.images.all():
            image.delete()
        instance.delete()

    @extend_schema(
        request=ActivityLogVisitSerializer,
        responses={
            201: OpenApiResponse(inline_serializer('ActivityLogVisitResult', fields={
                'activity': ActivitySerializer(),
                'visit': VisitSerializer(),
                'created': serializers.BooleanField(),
                'item': CollectionItineraryItemSerializer(required=False, help_text='The stop it was logged on.'),
                'trip_visit': TripVisitSerializer(allow_null=True, help_text=TRIP_VISIT_HELP),
            }), description='A visit was created.'),
            200: OpenApiResponse(description='Logged on an existing visit; same body.'),
            400: OpenApiResponse(
                description='`stop_required` (pick a `placement`), `date_required`, `traveler_not_allowed` or '
                '`traveler_required` for the people named, or invalid input.'
            ),
        },
    )
    @action(detail=True, methods=['post'], url_path='log-visit')
    def log_visit(self, request, pk=None):
        """
        Log a day activity as a visit

        Copies a trip-day activity onto the visit of one location stop on that day (creating
        the visit when needed). The day activity stays on the day. The people you name are the
        visit's travelers (you, when you name nobody), as for logging a stop; the copy is yours.
        """
        activity = self.get_object()
        if not can_edit(request, activity_collection(activity)):
            raise PermissionDenied("You do not have permission to log this activity.")
        params = validated(ActivityLogVisitSerializer, request.data)
        placement = None
        if params.get('placement'):
            placement = CollectionItineraryItem.objects.filter(pk=params['placement']).first()
            if placement is None:
                raise DayPlanError('That stop is not on this day.')
        visit, _copy, created = promote_day_activity(
            activity, placement=placement, visit_date=params.get('date'),
            travelers=params.get('traveler_uuids'), actor=request, timezone_name=params.get('timezone'),
        )
        activity.refresh_from_db()
        placement = activity.promoted_activity and CollectionItineraryItem.objects.filter(
            logged_visit=visit, object_id=visit.location_id
        ).select_related('day', 'content_type').order_by('-updated_at').first()
        body = {
            'activity': self.get_serializer(activity).data,
            'visit': VisitSerializer(visit, context=self.get_serializer_context()).data,
            'created': created,
            'trip_visit': travelers.trip_visit_of(
                activity_collection(activity), [visit.location_id], request
            ).get(str(visit.location_id)),
        }
        if placement is not None:
            body['item'] = CollectionItineraryItemSerializer(placement, context=self.get_serializer_context()).data
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)
