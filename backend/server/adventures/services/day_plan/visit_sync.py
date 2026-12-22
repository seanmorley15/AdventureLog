"""
A visited stop always sits on the day of its visit.

When a stop that was marked visited moves to another day (it is moved, its day is reordered, or the
trip's dates shift), its visit moves by the same number of days, keeping its clock time. Only a
visit that sat on the stop's old day follows: a visit whose date was picked separately stays put. A
move that would put a visit after today is refused (``visit_in_future``) and the caller's
transaction undoes the whole change, unless the visit was already after today (saved before visits
had to be in the past): that one just moves with its stop.

The other way round, changing a trip visit's dates moves its stop to the matching day
(``move_stop_to_visit``).
"""
from __future__ import annotations

from .changes import record_move
from .dates import shift_visit_dates, visit_local_dates
from .errors import DayPlanError
from .registry import item_kind


def follow_stop(item, old_date, new_date):
    """
    Move ``item``'s visit by the days the stop moved (``old_date`` to ``new_date``) when it sat on the
    old day. Returns the moved visit, or None. The move is reported to the active ``collect_moves``.
    """
    if not item.logged_visit_id or old_date is None or new_date is None or old_date == new_date:
        return None
    if item_kind(item) != 'location':
        return None
    visit = item.logged_visit
    if _start_day(visit) != old_date:
        return None
    days = (new_date - old_date).days
    start, end = shift_visit_dates(visit.start_date, visit.end_date, days, visit.timezone)
    _refuse_future(visit, start, end, old_date)
    visit.start_date, visit.end_date = start, end
    visit.save(update_fields=['start_date', 'end_date', 'updated_at'])
    record_move('visit', visit, old_date)
    return visit


def _start_day(visit):
    """The local date a visit starts on, by the one visit rule."""
    return visit_local_dates(visit.start_date, visit.end_date, visit.timezone)[0]


def _refuse_future(visit, start, end, old_date):
    from adventures.services.travelers import TravelerError
    from adventures.services.visited import ensure_not_in_future

    def in_future(moment, moment_end):
        try:
            ensure_not_in_future(moment, visit.timezone, end=moment_end)
        except TravelerError:
            return True
        return False

    if in_future(visit.start_date, visit.end_date):
        return
    if in_future(start, end):
        raise DayPlanError(
            f"{visit.location.name} was already visited on {old_date.strftime('%b %-d')}. "
            "It can't move to a day that hasn't happened yet.",
            code='visit_in_future',
        )


def move_stop_to_visit(visit):
    """
    Put the stop that marked ``visit`` on the day of the visit's start, keeping its span length.
    Only in a dated trip, and only for a stop on a day (Ideas and Trip context stay where they are).
    Returns the moved stop, or None.
    """
    from adventures.models import CollectionItineraryItem

    from .placement import move_placement
    from .registry import get_day_by_index, day_count

    trip = visit.collection
    if trip is None or trip.start_date is None:
        return None
    item = (
        CollectionItineraryItem.objects.filter(collection=trip, logged_visit=visit, day__isnull=False)
        .select_related('day', 'content_type')
        .first()
    )
    start = _start_day(visit)
    if item is None or start is None:
        return None
    index = (start - trip.start_date).days + 1
    if index == item.day.index or not 1 <= index <= day_count(trip):
        return None
    return move_placement(trip, item, day=get_day_by_index(trip, index))


def unlogged_stop_on(trip, location_id, day):
    """
    The stop of ``location_id`` in the dated ``trip`` that starts on ``day`` and has no visit yet,
    or None. A visit made for that day from the trip (``POST /api/visits/`` with ``collection``)
    marks it visited, as Mark visited on the stop would; a stop in Ideas or on another day is left
    alone.
    """
    from adventures.models import CollectionItineraryItem

    if trip is None or day is None or trip.start_date is None:
        return None
    stops = (
        CollectionItineraryItem.objects.filter(
            collection=trip, content_type__model='location', object_id=location_id,
            logged_visit__isnull=True, day__isnull=False,
        )
        .select_related('day', 'collection')
        .order_by('day__index', 'order')
    )
    return next((stop for stop in stops if projected_date_of(stop) == day), None)


def link_stop(stop, visit):
    """Record ``visit`` as ``stop``'s, unless another visit got there first. Returns whether it did."""
    from django.utils import timezone

    from adventures.models import CollectionItineraryItem

    if stop is None or _start_day(visit) != projected_date_of(stop):
        return False
    return bool(
        CollectionItineraryItem.objects.filter(pk=stop.pk, logged_visit__isnull=True)
        .update(logged_visit=visit, updated_at=timezone.now())
    )


def place_stop_for_visit(trip, location_id, visit):
    """
    Give a trip location with no stop on the plan a stop on the day of ``visit``, marked visited by
    it (Q16: marking it visited for Day N puts it on Day N). Only in a dated ``trip`` and for one of
    its days; an undated trip, another day, or a location already on the plan (Ideas included) is
    left as it is. Returns the new stop, or None.
    """
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction

    from adventures.models import CollectionItineraryItem, Location

    from .ordering import lock
    from .placement import place_object
    from .registry import day_count, get_day_by_index

    if trip is None or trip.start_date is None:
        return None
    with transaction.atomic():
        # The trip's lock comes before the check, as every plan change takes it: a second mark of the
        # same location waits here and then finds the first one's stop.
        trip = lock(trip)
        if CollectionItineraryItem.objects.filter(
            collection=trip, content_type__model='location', object_id=location_id,
        ).exists():
            return None
        start = _start_day(visit)
        index = (start - trip.start_date).days + 1 if start else 0
        if not 1 <= index <= day_count(trip):
            return None
        stop, _ = place_object(
            trip, ContentType.objects.get_for_model(Location), location_id, day=get_day_by_index(trip, index),
        )
        stop.logged_visit = visit
        stop.save(update_fields=['logged_visit', 'updated_at'])
        return stop


def undo_mark(visit, user, return_to_ideas=None):
    """
    Undo Mark visited (Q8): ``user`` marked ``visit`` (``created_by``) within
    ``MARK_VISITED_UNDO_SECONDS``, else 403 ``permission_denied``. All at once, under the trip's lock:
    the stops of the trip the mark placed (``place_stop_for_visit``: they log the visit and are no
    older than it) are removed, the stop ``return_to_ideas`` (an id; one the mark moved out of Ideas,
    Q16) goes back to Ideas, and the visit is deleted. ``return_to_ideas`` must be a stop of the
    visit's trip that logs it, else 400 ``invalid``. Its e-mails wait out the window, so none is sent.

    Returns ``(removed_ids, moved)``: the ids of the stops removed, and the stop moved back (or None).
    """
    from django.db import transaction

    from adventures.models import CollectionItineraryItem
    from adventures.services import travelers

    from .ordering import compact_bucket, lock
    from .placement import move_placement

    if not (travelers.marked_by(visit, travelers.account_of(user)) and travelers.in_undo_window(visit)):
        raise travelers.TravelerError(
            'Only whoever marked a visit can undo it, within a minute of marking it.',
            code='permission_denied', status=403,
        )
    with transaction.atomic():
        trip = lock(visit.collection) if visit.collection_id else None
        stops = CollectionItineraryItem.objects.none()
        if trip is not None:
            stops = CollectionItineraryItem.objects.filter(collection=trip, logged_visit=visit).select_related(
                'day', 'content_type', 'collection', 'logged_visit'
            )
        moved = None
        if return_to_ideas is not None:
            moved = next((stop for stop in stops if str(stop.pk) == str(return_to_ideas)), None)
            if moved is None:
                raise DayPlanError('Choose a stop of this trip that this visit marked.', code='invalid')
        placed = [
            stop for stop in stops
            if stop.created_at >= visit.created_at and (moved is None or stop.pk != moved.pk)
        ]
        removed = [str(stop.pk) for stop in placed]
        for stop in placed:
            stop.delete()
            compact_bucket(trip, stop.day_id, stop.is_global)
        if moved is not None and moved.day_id is not None:
            moved = move_placement(trip, moved, day=None)
        visit.delete()
    if moved is not None:
        moved.refresh_from_db()
    return removed, moved


def projected_date_of(stop):
    """The date ``stop`` starts on in its dated trip, or None."""
    from .dates import projected_date
    from .spans import span_bounds

    start_index, _ = span_bounds(stop)
    return projected_date(stop.collection.start_date, start_index)
