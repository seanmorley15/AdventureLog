"""
Whether a visit counts as visited for a person.

A visit counts for someone when it has started and they are among its travelers.

When a visit has started, by its own time zone:

A visit has started when its start date (``visit_local_dates``: an all-day visit, both bounds
UTC midnight, is its UTC date; a timed one is read in the visit's ``timezone``) is on or before
today in that time zone. A visit with no time zone, or one Python cannot load, uses UTC. So a visit logged
for "today" in Auckland counts as soon as it is today in Auckland, and one dated tomorrow in UTC
that is today in Los Angeles counts there.

``has_started`` answers it for one loaded visit; ``started_q`` is the same rule as a ``Q`` for
querysets. The database cannot be trusted to know every time zone name Python knows, so the ``Q``
does not ask it to convert: at any moment the zones fall into a handful of groups (whose date is
behind, equal to or ahead of UTC's, and whose next local midnight is the same instant), and each
group becomes a plain comparison of ``start_date`` with an instant computed here.
"""
from __future__ import annotations

import datetime
import logging

from django.contrib.auth import get_user_model
from django.db.models import DateField, Func, Q
from django.utils import timezone

logger = logging.getLogger(__name__)

_UTC = datetime.timezone.utc


def _tzinfo(name):
    from zoneinfo import ZoneInfo

    try:
        return ZoneInfo(name) if name else _UTC
    except Exception:
        return _UTC


def today_in(tz_name, now=None):
    """Today's date in ``tz_name`` (UTC when unset or unknown)."""
    return (now or timezone.now()).astimezone(_tzinfo(tz_name)).date()


# The zone whose date is furthest ahead (UTC+14). A visit with no time zone is a date, not an
# instant: it is in the future only once no place on Earth has reached that date yet.
_FURTHEST_AHEAD = 'Pacific/Kiritimati'


def starts_in_future(start, end, timezone_name=None, now=None):
    """
    Whether a visit with these dates starts after today: today in its own time zone, or, without
    one, the latest date anywhere. ``end`` only tells whether it is all-day, which depends on both.
    """
    from adventures.services.day_plan.dates import visit_local_dates

    day, _ = visit_local_dates(start, end, timezone_name)
    return day is not None and day > today_in(timezone_name or _FURTHEST_AHEAD, now)


def ensure_not_in_future(start, timezone_name=None, now=None, *, end, visit=None):
    """
    Refuse dates that start in the future (``starts_in_future``) with a 400 ``visit_in_future``. The
    end may be later: a stay under way can have its last day set. ``visit`` is the saved visit being
    changed: one already in the future (saved before this rule) can move to any date.
    """
    from adventures.services.travelers import TravelerError

    if visit is not None and starts_in_future(visit.start_date, visit.end_date, visit.timezone, now):
        return
    if starts_in_future(start, end, timezone_name, now):
        raise TravelerError("A visit can't start in the future.", code='visit_in_future', status=400)


def _known_zone(name):
    """``name`` when it is one of ``TIMEZONES`` (the zones a visit may record), else None."""
    from core.timezones import TIMEZONES

    return name if name and name in TIMEZONES else None


def resolve_visit_zone(item_tz, device_tz, trip_tz, day=None, now=None):
    """
    The time zone a visit marked from the plan records: the stop's own, else the marker's device's,
    else the trip's (each only when it is one of ``TIMEZONES``), else None.

    With the visit's ``day``, the first of those in which that day has already begun wins, so a
    visit marked "today" counts at once for whoever marked it, even when the stop's or the
    device's zone is still on the day before. When it has begun in none of them the plain order
    applies, and ``ensure_not_in_future`` then refuses it.
    """
    zones = [zone for zone in map(_known_zone, (item_tz, device_tz, trip_tz)) if zone]
    if day is not None:
        for zone in zones:
            if day <= today_in(zone, now):
                return zone
    return zones[0] if zones else None


def has_started(visit, now=None):
    """Whether the visit's start date is on or before today in its own time zone."""
    from adventures.services.day_plan.dates import visit_local_dates

    start, _ = visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
    return start is not None and start <= today_in(visit.timezone, now)


def _midnight(day, tz):
    return datetime.datetime.combine(day, datetime.time.min, tzinfo=tz).astimezone(_UTC)


def started_q(now=None, prefix=''):
    """
    ``Q`` over visits (``prefix`` is the path to the visit, e.g. ``'visits__'``) that have started
    by their own time zone, the same rule as ``has_started``.
    """
    from django.db.models import F
    from django.db.models.functions import TruncTime
    from django.db.models.lookups import Exact, GreaterThanOrEqual

    from core.timezones import TIMEZONES

    now = now or timezone.now()
    start = f'{prefix}start_date'
    end = f'{prefix}end_date'
    zone = f'{prefix}timezone'
    utc_today = now.astimezone(_UTC).date()
    day0 = _midnight(utc_today, _UTC)
    day1 = day0 + datetime.timedelta(days=1)

    behind, ahead, thresholds = [], [], {}
    for name in TIMEZONES:
        tz = _tzinfo(name)
        local_today = now.astimezone(tz).date()
        if local_today < utc_today:
            behind.append(name)
        elif local_today > utc_today:
            ahead.append(name)
        # A timed start has begun by its local date once it is before the next local midnight.
        thresholds.setdefault(_midnight(local_today + datetime.timedelta(days=1), tz), []).append(name)

    # An all-day visit (``is_visit_all_day``: a UTC midnight start, and an end that is missing, UTC
    # midnight or 23:59:59 UTC) is its UTC date. Any other visit is timed, read in its zone.
    end_clock = TruncTime(F(end), tzinfo=_UTC)
    all_day_end = (
        Q(**{f'{end}__isnull': True}) | Q(Exact(end_clock, datetime.time.min))
        | Q(GreaterThanOrEqual(end_clock, datetime.time(23, 59, 59)))
    )
    all_day_today = Q(**{start: day0}) & all_day_end
    all_day_tomorrow = Q(**{start: day1}) & all_day_end
    q = Q(**{f'{start}__lt': day0})
    q |= all_day_today & ~Q(**{f'{zone}__in': behind})
    if ahead:
        q |= all_day_tomorrow & Q(**{f'{zone}__in': ahead})

    timed = ~(all_day_today | all_day_tomorrow) & Q(**{f'{start}__gte': day0})
    # Zones whose next midnight is UTC's, and names nobody knows (or none), compare with UTC's.
    others = [name for threshold, names in thresholds.items() if threshold != day1 for name in names]
    groups = Q(**{f'{start}__lt': day1}) & ~Q(**{f'{zone}__in': others})
    for threshold, names in thresholds.items():
        if threshold != day1:
            groups |= Q(**{f'{start}__lt': threshold}) & Q(**{f'{zone}__in': names})
    return q | (timed & groups)


def visit_start_day(ref=None):
    """
    The visit's first local date in SQL, ``visit_local_dates(start, end, timezone)[0]``: an all-day
    visit (``is_visit_all_day``) is its UTC date, a timed one its date in its own zone. A zone that
    is not one of ``TIMEZONES`` the database knows (or none) reads as UTC, so the database is only
    ever asked to convert to zones it has. ``ref`` builds the column references: ``F`` (the
    default) on a Visit queryset, ``OuterRef`` inside a subquery of one.
    """
    from django.db.models import F

    ref = ref or F
    return _VisitStartDay(ref('start_date'), ref('end_date'), ref('timezone'))


_known_zones = None  # ``TIMEZONES`` that are in the database's ``pg_timezone_names``: read once, on first use.


def _database_zones(connection):
    global _known_zones
    if _known_zones is None:
        from core.timezones import TIMEZONES

        connection.ensure_connection()
        # The driver's own cursor: a one-off per process, kept out of Django's query log and counts.
        with connection.connection.cursor() as cursor:
            cursor.execute('SELECT name FROM pg_timezone_names WHERE name = ANY(%s)', [list(TIMEZONES)])
            _known_zones = sorted(name for (name,) in cursor.fetchall())
    return _known_zones


class _VisitStartDay(Func):
    """``visit_start_day``: three columns, the visit's ``start_date``, ``end_date`` and ``timezone``."""

    arity = 3
    output_field = DateField()

    def as_sql(self, compiler, connection, **extra_context):
        (start, start_params), (end, end_params), (zone, zone_params) = (
            compiler.compile(expression) for expression in self.get_source_expressions()
        )
        utc_start = f"({start} AT TIME ZONE 'UTC')"
        utc_end = f"({end} AT TIME ZONE 'UTC')"
        # ``is_visit_all_day``: a UTC midnight start, and an end missing, at UTC midnight or 23:59:59 UTC.
        all_day = (
            f"({utc_start}::time = '00:00:00' AND ({end} IS NULL OR {utc_end}::time = '00:00:00'"
            f" OR {utc_end}::time >= '23:59:59'))"
        )
        sql = (
            f"(CASE WHEN {zone} = ANY(%s) AND NOT {all_day}"
            f" THEN ({start} AT TIME ZONE {zone})::date ELSE {utc_start}::date END)"
        )
        # In the order the placeholders appear above.
        params = [
            *zone_params, _database_zones(connection), *start_params, *end_params, *end_params, *end_params,
            *start_params, *zone_params, *start_params,
        ]
        return sql, params


def counts_for(visit, user, now=None):
    """
    Whether ``visit`` (loaded with ``travelers``) counts as visited for ``user`` (a user or a pk):
    it has started and they travelled.
    """
    user_id = getattr(user, 'pk', user)
    return has_started(visit, now) and any(t.pk == user_id for t in visit.travelers.all())


def counted_q(user, now=None, prefix=''):
    """``Q`` over visits that count as visited for ``user``: ``counts_for`` in the database."""
    from adventures.models import Visit

    user_field = Visit.travelers.field.m2m_reverse_name()
    user_id = getattr(user, 'pk', user)
    visit = f'{prefix}pk' if prefix else 'pk'
    travelled = Visit.travelers.through.objects.filter(**{user_field: user_id}).values('visit_id')
    return started_q(now, prefix) & Q(**{f'{visit}__in': travelled})


def visited_by(user, now=None):
    """
    Subquery for ``Location.annotate(...)``: a visit that counts as visited for this person
    (``counted_q``), the same rule as ``is_location_visited``.
    """
    from django.db.models import Exists, OuterRef

    from adventures.models import Visit

    return Exists(Visit.objects.filter(counted_q(user, now), location_id=OuterRef('pk')))


def where_ive_been_q(user, field='pk'):
    """
    Locations this person owns, or travelled to and reach through a collection they own or belong
    to. ``user`` is a user or a pk. ``field`` is where the queryset has the location's
    id, for rows other than locations. A subquery, so each place comes once and no DISTINCT is needed.
    """
    from adventures.models import Location, Visit
    from core.queries import in_any

    travelled = Visit.objects.filter(travelers=user)
    return in_any(
        Location.objects.filter(user=user).values('pk'),
        travelled.filter(location__collections__user=user).values('location_id'),
        travelled.filter(location__collections__shared_with=user).values('location_id'),
        field=field,
    )


def explaining_visits_q(user):
    """
    ``Q`` over visits that explain a visited region or city for ``user`` (a user or a pk): they
    count for them (``counted_q``) and are at a location they can still open (``where_ive_been_q``),
    so the visit the app points them to is one they can see.
    """
    from adventures.models import Location

    return counted_q(user) & Q(location__in=Location.objects.filter(where_ive_been_q(user)).values('pk'))


def explained_places(user):
    """``(region_ids, city_ids)`` the user's visits explain (``explaining_visits_q``)."""
    from adventures.models import Visit

    places = (
        Visit.objects.filter(explaining_visits_q(user))
        .values_list('location__region_id', 'location__city__region_id', 'location__city_id').distinct()
    )
    region_ids, city_ids = set(), set()
    for region_id, city_region_id, city_id in places:
        # The city's region is another one when a data update moved the city: both were visited.
        region_ids.update((region_id, city_region_id))
        city_ids.add(city_id)
    return region_ids - {None}, city_ids - {None}


def visits_explaining(user, region_id=None, city_id=None):
    """
    The user's visits that make a region or city visited, oldest first, as the World Travel unmark
    refusal shows them (Q22): ``[{"location", "date", "url"}]``. ``date`` is the visit's first day
    in its own time zone; ``url`` the location's page.
    """
    from adventures.models import Visit
    from adventures.services.day_plan.dates import visit_local_dates

    if not (region_id or city_id):
        return []
    place = (
        Q(location__region_id=region_id) | Q(location__city__region_id=region_id) if region_id
        else Q(location__city_id=city_id)
    )
    visits = (
        Visit.objects.filter(explaining_visits_q(user), place).select_related('location')
        .order_by('start_date', 'created_at')
    )
    found = []
    for visit in visits:
        day, _ = visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
        found.append({
            'location': visit.location.name,
            'date': day.isoformat() if day else None,
            'url': f'/locations/{visit.location_id}',
        })
    return found


def sync_auto_visited(user_id, dry_run=False):
    """
    Make the user's ``auto`` visited regions and cities follow their visits (Q6): add one for each
    region and city a visit explains (``explained_places``) and delete the ones nothing explains.
    Regions and cities they marked themselves (``manual``) are never touched. Returns a
    ``worldtravel.services.SyncResult``.
    """
    from worldtravel.services import SyncResult, apply_auto_visited

    if not get_user_model().objects.filter(pk=user_id).exists():
        return SyncResult(added=0, removed=0)
    region_ids, city_ids = explained_places(user_id)
    return apply_auto_visited(user_id, region_ids, city_ids, dry_run=dry_run)


def queue_visited_sync(user_ids):
    """
    Queue ``sync_auto_visited`` for each of ``user_ids`` after something may have stopped a visit
    explaining a region or city (a visit or location deleted, a traveler off a visit, a visit's dates
    or a location's region or city changed). Queued in the causing transaction; a person with a
    sync still waiting shares it. A queue that cannot be written to never fails the change: the
    nightly sync catches up.

    Sharing has a gap: when a job is already waiting, this request queues nothing, and if the
    worker starts that job before this request commits, the job reads the state from before this
    change. What this change took away then stays marked until the nightly sync.
    """
    from django.db import transaction
    from procrastinate.exceptions import AlreadyEnqueued

    from adventures.tasks import sync_auto_visited_task

    for user_id in sorted({pk for pk in user_ids if pk is not None}):
        lock = f'visited-sync:{user_id}'
        try:
            with transaction.atomic():
                sync_auto_visited_task.configure(queueing_lock=lock, lock=lock).defer(user_id=user_id)
        except AlreadyEnqueued:
            pass
        except Exception:
            logger.exception('Could not queue the visited sync for user %s', user_id)


def location_traveler_ids(location_id):
    """Everyone on any visit to the location."""
    from adventures.models import Visit

    user_field = Visit.travelers.field.m2m_reverse_name()
    return set(
        Visit.travelers.through.objects.filter(visit__location_id=location_id).values_list(user_field, flat=True)
    )


def mark_regions_for_travelers(location):
    """
    Mark the location's region and city as visited (``auto``) for everyone a visit there explains
    (``explaining_visits_q``). Only adds; ``sync_auto_visited`` takes away what no visit explains.
    """
    from adventures.models import Location, Visit
    from worldtravel.models import VisitSource
    from worldtravel.services import mark_cities_visited, mark_regions_visited

    if not (location.region_id or location.city_id):
        return
    user_field = Visit.travelers.field.m2m_reverse_name()
    user_ids = set(
        Visit.travelers.through.objects.filter(
            visit__in=Visit.objects.filter(started_q(), location_id=location.pk).values('pk')
        ).values_list(user_field, flat=True)
    )
    for user_id in sorted(user_ids):
        if not Location.objects.filter(where_ive_been_q(user_id), pk=location.pk).exists():
            continue
        if location.region_id:
            mark_regions_visited(user_id, [location.region_id], source=VisitSource.AUTO)
        if location.city_id:
            mark_cities_visited(user_id, [location.city_id], source=VisitSource.AUTO)
