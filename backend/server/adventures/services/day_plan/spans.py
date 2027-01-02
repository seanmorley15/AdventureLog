"""Multi-day spans and projecting a day plan's dates onto the records placed on it."""

from __future__ import annotations

import datetime


from .changes import record_move, start_date
from .errors import DayPlanError
from .constants import LODGING_CHECK_IN_TIME, LODGING_CHECK_OUT_TIME, SPAN_TYPES
from .dates import local_date, move_to_date, projected_date, shift_datetime
from .registry import day_count, indexed_days, item_kind
from .visit_sync import follow_stop


def sync_projection(collection, days=None):
    """Mirror projected dates onto days, items, and the derived end_date."""
    from adventures.models import CollectionItineraryDay, CollectionItineraryItem

    days = days if days is not None else indexed_days(collection)
    anchor = collection.start_date
    changed_days = []
    for day in days:
        new_date = projected_date(anchor, day.index)
        if day.date != new_date:
            day.date = new_date
            changed_days.append(day)
    if changed_days:
        CollectionItineraryDay.objects.bulk_update(changed_days, ['date'])

    date_by_day = {day.pk: day.date for day in days}
    items = list(
        CollectionItineraryItem.objects.filter(collection=collection, day__isnull=False)
        .select_related('content_type', 'logged_visit__location')
    )
    changed_items = []
    for item in items:
        new_date = date_by_day.get(item.day_id)
        if item.date != new_date:
            # A visited stop's visit moves with its day (reordered days, a shifted trip).
            follow_stop(item, item.date, new_date)
            item.date = new_date
            changed_items.append(item)
    if changed_items:
        CollectionItineraryItem.objects.bulk_update(changed_items, ['date'])

    end_date = projected_date(anchor, len(days)) if days else collection.end_date
    if anchor is None:
        end_date = None
    if collection.end_date != end_date:
        collection.end_date = end_date
        collection.save(update_fields=['end_date', 'updated_at'])

def span_bounds(item, day_index=None):
    start = day_index if day_index is not None else (item.day.index if item.day_id else None)
    if start is None:
        return None, None
    end = item.span_end_index if item.span_end_index and item.span_end_index > start else start
    return start, end

def booking_extra_days(item):
    """
    The days a dated lodging or transport covers after its start day: its own length.

    Lodging covers its nights (check-out day minus check-in day, minus one), read in its zone;
    transport covers departure day (``start_timezone``) to arrival day (``end_timezone``), as the
    frontend's ``spanEndFromRecord`` does. None for other kinds or a booking missing a date, which
    then takes its length from the plan span.
    """
    item_type = item_kind(item)
    obj = item.item if item_type in SPAN_TYPES else None
    if obj is None:
        return None
    if item_type == 'lodging':
        if obj.check_in is None or obj.check_out is None:
            return None
        nights = (local_date(obj.check_out, obj.timezone) - local_date(obj.check_in, obj.timezone)).days
        return max(nights - 1, 0)
    if obj.date is None or obj.end_date is None:
        return None
    arrival = local_date(obj.end_date, obj.end_timezone or obj.start_timezone)
    return max((arrival - local_date(obj.date, obj.start_timezone)).days, 0)

def has_fixed_length(item):
    """
    A transport with both dates: the plan never changes its arrival (P2-h), so its span is always
    its own departure-to-arrival days, whatever end a caller picks and whether or not the trip's
    days have dates.
    """
    return item_kind(item) == 'transportation' and booking_extra_days(item) is not None

def clip_span(start_index, end_index, count):
    """A plan span end clipped to the trip's last day; None when it covers only its start day."""
    if start_index is None or not end_index:
        return None
    end_index = min(end_index, count)
    return end_index if end_index > start_index else None

def span_from_dates(item, day_index, count):
    """
    The plan span a dated lodging or transport takes on ``day_index``: its own length, clipped to
    the trip. None for a single day or a booking without both dates.
    """
    extra = booking_extra_days(item)
    if day_index is None or not extra:
        return None
    return clip_span(day_index, day_index + extra, count)

def write_object_dates(item, anchor, explicit_end=None):
    """
    Write lodging or transport dates from a day placement.

    A booking with both dates keeps its own length: both ends move by the civil days its
    start moves to the start day, each clock kept in its own zone. Its plan span only shows
    that length (``span_from_dates``), clipped to the trip.

    ``explicit_end`` is a span end the user chose (a day index, possibly past the trip's last
    day): check-out is the morning after it, which may shorten or lengthen the stay, and a
    transport missing its arrival arrives on it. A transport with both dates never gets one
    (``has_fixed_length``). A booking missing a date takes its end from the plan span the same way.
    Lodging check-in is the start day; transport departs on it in ``start_timezone``. Without an
    anchor nothing is written. Returns the saved object, or None.
    """
    item_type = item_kind(item)
    if item_type not in SPAN_TYPES or anchor is None or not item.day_id:
        return None
    obj = item.item
    if obj is None:
        return None
    start_index, end_index = span_bounds(item)
    start_day = projected_date(anchor, start_index)
    keep_length = explicit_end is None and booking_extra_days(item) is not None
    if explicit_end is not None:
        end_index = max(int(explicit_end), start_index)
    end_day = projected_date(anchor, end_index)

    if item_type == 'lodging':
        check_in = move_to_date(obj.check_in, start_day, obj.timezone, item.start_time, LODGING_CHECK_IN_TIME)
        if keep_length:
            shift = (start_day - local_date(obj.check_in, obj.timezone)).days
            check_out = shift_datetime(obj.check_out, shift, obj.timezone)
        else:
            check_out = move_to_date(
                obj.check_out, end_day + datetime.timedelta(days=1), obj.timezone, item.end_time,
                LODGING_CHECK_OUT_TIME,
            )
        if obj.check_in == check_in and obj.check_out == check_out:
            return obj
        obj.check_in, obj.check_out = check_in, check_out
        obj.save(update_fields=['check_in', 'check_out', 'updated_at'])
        return obj

    arrival_zone = obj.end_timezone or obj.start_timezone
    departure = move_to_date(obj.date, start_day, obj.start_timezone, item.start_time)
    arrival = obj.end_date
    if keep_length:
        shift = (start_day - local_date(obj.date, obj.start_timezone)).days
        arrival = shift_datetime(obj.end_date, shift, arrival_zone)
    else:
        if obj.end_date is not None or end_index != start_index or item.end_time is not None:
            arrival = move_to_date(obj.end_date, end_day, arrival_zone, item.end_time)
    if arrival is not None and arrival < departure:
        arrival = departure
    if obj.date == departure and obj.end_date == arrival:
        return obj
    obj.date, obj.end_date = departure, arrival
    obj.save(update_fields=['date', 'end_date', 'updated_at'])
    return obj

def shift_object_dates(item, days):
    """
    Shift lodging or transport clocks by ``days`` civil days in their own zones.

    Lodging moves in its timezone; transport departure in ``start_timezone`` and
    arrival in ``end_timezone``. Rows with no dates yet are filled from the day.
    """
    obj = item.item
    item_type = item_kind(item)
    if obj is None or item_type not in SPAN_TYPES or not days:
        return None
    if item_type == 'lodging':
        if obj.check_in is None and obj.check_out is None:
            return write_object_dates(item, item.collection.start_date)
        obj.check_in = shift_datetime(obj.check_in, days, obj.timezone)
        obj.check_out = shift_datetime(obj.check_out, days, obj.timezone)
        obj.save(update_fields=['check_in', 'check_out', 'updated_at'])
        return obj
    if obj.date is None and obj.end_date is None:
        return write_object_dates(item, item.collection.start_date)
    obj.date = shift_datetime(obj.date, days, obj.start_timezone)
    obj.end_date = shift_datetime(obj.end_date, days, obj.end_timezone or obj.start_timezone)
    obj.save(update_fields=['date', 'end_date', 'updated_at'])
    return obj

def shift_spans(collection, days):
    from adventures.models import CollectionItineraryItem

    updated = []
    items = CollectionItineraryItem.objects.filter(
        collection=collection, day__isnull=False
    ).select_related('day', 'content_type', 'collection')
    for item in items:
        kind = item_kind(item)
        before = start_date(kind, item.item) if kind in SPAN_TYPES else None
        obj = shift_object_dates(item, days)
        if obj is not None:
            record_move(kind, obj, before)
            updated.append(obj)
    return updated

def span_snapshot(collection):
    from adventures.models import CollectionItineraryItem

    snapshot = {}
    for item in CollectionItineraryItem.objects.filter(collection=collection, day__isnull=False).select_related('day', 'content_type'):
        if item_kind(item) in SPAN_TYPES:
            snapshot[item.pk] = span_bounds(item)
    return snapshot

def rewrite_changed_spans(collection, before, force=False):
    """
    After the days change: re-derive each dated booking's plan span from its own length (it
    grows back when the trip is extended, and is clipped when it is shortened; a trip with no
    start date keeps the spans as they are), then rewrite the lodging and transport dates whose
    projected days changed. Bookings keep their length. Each
    booking that moved is reported to the active ``collect_moves`` collector.
    """
    from adventures.models import CollectionItineraryItem

    count = day_count(collection)
    items = CollectionItineraryItem.objects.filter(collection=collection, day__isnull=False).select_related('day', 'content_type')
    rewrite = []
    respanned = []
    for item in items:
        if item_kind(item) not in SPAN_TYPES:
            continue
        # Without a start date the days have no dates, so the span the user chose is kept; a
        # fully dated transport has no chosen span, so it still follows its dates.
        dated = collection.start_date is not None or has_fixed_length(item)
        if dated and booking_extra_days(item) is not None:
            derived = span_from_dates(item, item.day.index, count)
            if derived != item.span_end_index:
                item.span_end_index = derived
                respanned.append(item)
        if force or before.get(item.pk) != span_bounds(item):
            rewrite.append(item)
    if respanned:
        CollectionItineraryItem.objects.bulk_update(respanned, ['span_end_index'])
    if collection.start_date is None:
        return []
    updated = []
    for item in rewrite:
        kind = item_kind(item)
        before = start_date(kind, item.item)
        obj = write_object_dates(item, collection.start_date)
        if obj is not None:
            record_move(kind, obj, before)
            updated.append(obj)
    return updated

def validate_span(item_type, day_index, span_end_index):
    """
    The span end a caller asked for: a day on or after the start, or None for the start day only.
    An end past the trip's last day is allowed; callers clip the plan span (``clip_span``) and a
    booking keeps the full length in its dates.
    """
    if span_end_index is None:
        return None
    try:
        span_end_index = int(span_end_index)
    except (TypeError, ValueError):
        raise DayPlanError('span_end_index must be a day number.')
    if item_type not in SPAN_TYPES and item_type != 'location':
        raise DayPlanError('Only lodging, transport, and locations can span days.')
    if day_index is None:
        raise DayPlanError('Only placements on a day can span days.')
    if span_end_index < day_index:
        raise DayPlanError('The span must end on or after its start day.')
    return span_end_index if span_end_index > day_index else None
