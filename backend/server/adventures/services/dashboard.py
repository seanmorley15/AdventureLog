from datetime import timedelta

from django.db.models import Count, Q

from adventures.access.audience import member_collections_q
from adventures.models import Collection, CollectionInvite, Location, Visit
from adventures.serializers import LocationSerializer, UltraSlimCollectionSerializer
from adventures.services.calendar_events import get_calendar_events_for_user
from adventures.services.visited import counted_q, today_in
from adventures.services.travelers import where_ive_been_q
from adventures.services.user_stats import UserStatsService
from adventures.utils.collection_type import collection_lifecycle_status, collection_today
from adventures.utils.query_optimization import optimize_locations

MAX_RECENT_LOCATIONS = 3
MAX_UPCOMING_TRIPS = 3
MAX_UPCOMING_EVENTS = 10
RECENT_TRIP_DAYS = 14


def _collection_list_queryset(user):
    """Unarchived collections the person owns or is a member of."""
    return (
        Collection.objects.filter(member_collections_q(user), is_archived=False)
        .select_related('user', 'primary_image')
        .annotate(
            day_count_annotated=Count('itinerary_days', filter=Q(itinerary_days__index__isnull=False), distinct=True),
            location_count_annotated=Count('locations', distinct=True),
        )
        .prefetch_related('shared_with', 'members')
    )


def _serialize_collections(collections, request):
    serializer = UltraSlimCollectionSerializer(
        collections,
        many=True,
        context={'request': request},
    )
    return serializer.data


def _recent_trip(collections, today):
    """The trip that ended last, for its first two weeks at home."""
    ended = collections.filter(
        start_date__isnull=False,
        end_date__gte=today - timedelta(days=RECENT_TRIP_DAYS + 1),
        end_date__lte=today + timedelta(days=1),
    ).order_by('-end_date')
    return next(
        (
            c for c in ended
            if 1 <= (collection_today(c) - c.end_date).days <= RECENT_TRIP_DAYS
        ),
        None,
    )


def _todays_events(user, trip):
    """What the trip has planned for its own today, without the trip itself."""
    today = collection_today(trip).isoformat()
    events = get_calendar_events_for_user(user, start=today, end=today, collection=trip)
    return [event for event in events if event['type'] != 'collection']


def build_dashboard_data(user, request_user, *, events_days=30, request=None):
    stats_service = UserStatsService()
    stats = stats_service.build_user_stats(user, request_user, include_categories=False)

    # Each trip's "today" is its own zone's, which can be a day either side of UTC's.
    today = today_in(None)
    end_date = today + timedelta(days=events_days + 1)

    # Picked by id first: with every relation joined in, Postgres reads whole tables to find these few.
    recent_ids = list(
        Location.objects.filter(where_ive_been_q(user), pk__in=Visit.objects.filter(counted_q(user)).values('location_id'))
        .order_by('-updated_at').values_list('pk', flat=True)[:MAX_RECENT_LOCATIONS]
    )
    recent_locations_qs = optimize_locations(Location.objects.filter(pk__in=recent_ids)).order_by('-updated_at')
    recent_locations = LocationSerializer(
        recent_locations_qs,
        many=True,
        context={'request': request},
    ).data

    collections_qs = _collection_list_queryset(user)

    # Narrow by date with a day of slack each way, then decide by the trip's own zone.
    candidates = list(
        collections_qs.filter(
            Q(end_date__isnull=True) | Q(end_date__gte=today - timedelta(days=1)),
            start_date__isnull=False,
        ).order_by('start_date')
    )
    # A trip with a start but no end date still counts as upcoming before it starts.
    upcoming_trip_objs = [
        c for c in candidates
        if collection_lifecycle_status(c) == 'upcoming'
        or (c.end_date is None and c.start_date > collection_today(c))
    ][:MAX_UPCOMING_TRIPS]
    upcoming_trips = _serialize_collections(upcoming_trip_objs, request)

    active_trip_obj = next(
        (c for c in candidates if collection_lifecycle_status(c) == 'in_progress'), None
    )
    active_trip = (
        _serialize_collections([active_trip_obj], request)[0] if active_trip_obj else None
    )
    today_events = _todays_events(user, active_trip_obj) if active_trip_obj else []

    recent_trip_obj = _recent_trip(collections_qs, today)
    recent_trip = (
        _serialize_collections([recent_trip_obj], request)[0] if recent_trip_obj else None
    )

    # Yesterday (UTC) can still be today for the viewer. What began earlier is not upcoming, and
    # would take the few places there are.
    yesterday = (today - timedelta(days=1)).isoformat()
    upcoming_events = [
        event for event in get_calendar_events_for_user(user, start=yesterday, end=end_date.isoformat())
        if event['start'][:10] >= yesterday
    ][:MAX_UPCOMING_EVENTS]

    invite_count = CollectionInvite.objects.filter(invited_user=user).count()

    return {
        'stats': stats,
        'recent_locations': recent_locations,
        'upcoming_trips': upcoming_trips,
        'active_trip': active_trip,
        'today_events': today_events,
        'recent_trip': recent_trip,
        'upcoming_events': upcoming_events,
        'invite_count': invite_count,
    }
