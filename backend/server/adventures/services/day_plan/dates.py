"""Date and timezone arithmetic for a day-based trip. No database access."""

from __future__ import annotations

import datetime
from typing import Iterable

from .errors import DayPlanError


def _tzinfo(name):
    from zoneinfo import ZoneInfo

    try:
        return ZoneInfo(name) if name else datetime.timezone.utc
    except Exception:
        return datetime.timezone.utc

def _is_utc_bound(value):
    utc_value = value.astimezone(datetime.timezone.utc)
    return utc_value.time() in (datetime.time.min, datetime.time.max)

def is_all_day(value, tz_name=None):
    """
    The one all-day rule for a booking. A date-only value: UTC midnight (or legacy 23:59:59) with no time zone. A booking with a zone
    keeps its clock even at 00:00 UTC (7 PM in New York), as the frontend's ``isAllDayEntry`` reads it.
    """
    return not tz_name and _is_utc_bound(value)

def local_date(value, tz_name=None):
    """Calendar date of a stored datetime in ``tz_name``. UTC midnight with no zone is a date-only value."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        if is_all_day(value, tz_name):
            return value.astimezone(datetime.timezone.utc).date()
        return value.astimezone(_tzinfo(tz_name)).date()
    return value

def all_day(day):
    return datetime.datetime.combine(day, datetime.time.min, tzinfo=datetime.timezone.utc)

def move_to_date(existing, new_day, tz_name=None, fallback_time=None, zone_default=None):
    """
    Put ``new_day`` on a datetime, keeping the clock time it already had.

    A missing value is filled on ``new_day`` in ``tz_name``: at ``fallback_time`` (the placement's
    time), else at ``zone_default`` (a lodging's hotel hours), else at local midnight. Only without
    a zone is it the all-day UTC midnight; a UTC midnight with a zone would read as the evening
    before west of UTC.
    """
    if existing is not None:
        if existing.tzinfo is None:
            existing = existing.replace(tzinfo=datetime.timezone.utc)
        if is_all_day(existing, tz_name):
            return all_day(new_day)
        tz = _tzinfo(tz_name)
        local_time = existing.astimezone(tz).time()
        return datetime.datetime.combine(new_day, local_time, tzinfo=tz).astimezone(datetime.timezone.utc)
    if fallback_time is not None or tz_name:
        tz = _tzinfo(tz_name)
        if fallback_time is not None:
            clock = fallback_time
        else:
            clock = zone_default if zone_default is not None else datetime.time.min
        return datetime.datetime.combine(new_day, clock, tzinfo=tz).astimezone(datetime.timezone.utc)
    return all_day(new_day)

def shift_datetime(value, days, tz_name=None):
    """
    Move a stored datetime by ``days`` civil days, keeping its local clock face.

    The local wall time in ``tz_name`` is kept across DST changes; an ambiguous
    fall-back hour takes the first offset. UTC midnight with no zone stays a date-only value.
    """
    if value is None or not days:
        return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    if is_all_day(value, tz_name):
        return value + datetime.timedelta(days=days)
    tz = _tzinfo(tz_name)
    local = value.astimezone(tz).replace(tzinfo=None) + datetime.timedelta(days=days)
    return local.replace(tzinfo=tz, fold=0).astimezone(datetime.timezone.utc)

def _as_utc(value):
    if value.tzinfo is None:
        value = value.replace(tzinfo=datetime.timezone.utc)
    return value.astimezone(datetime.timezone.utc)

def is_visit_all_day(start, end=None):
    """
    The one all-day rule for a visit, the frontend's ``isVisitAllDay``: its start is exactly UTC
    midnight and its end is missing, UTC midnight, or the legacy 23:59:59 UTC end of day. The
    visit's zone plays no part (Mark visited records the marker's zone on a date). A visit that only
    starts at 00:00Z (4 PM in Los Angeles, 9 AM in Tokyo) and ends at another time is timed.
    """
    if not isinstance(start, datetime.datetime) or _as_utc(start).time() != datetime.time.min:
        return False
    if end is None:
        return True
    if not isinstance(end, datetime.datetime):
        return False
    end = _as_utc(end)
    return end.time() == datetime.time.min or (end.hour, end.minute, end.second) == (23, 59, 59)

def visit_zone(start, end, tz_name):
    """The zone both bounds of a visit are read in: none for an all-day visit (its UTC dates), else its own."""
    return None if is_visit_all_day(start, end) else tz_name

def visit_local_dates(start, end, tz_name=None):
    """
    The first and last calendar dates of a visit, both read by ``is_visit_all_day``: an all-day
    visit is its UTC dates, a timed one is read in its zone. The last is the first when it has no end.
    """
    zone = visit_zone(start, end, tz_name)
    first = local_date(start, zone)
    return first, (local_date(end, zone) if end is not None else first)

def shift_visit_dates(start, end, days, tz_name=None):
    """``shift_datetime`` for both bounds of a visit: an all-day visit moves as dates, a timed one keeps its clock."""
    zone = visit_zone(start, end, tz_name)
    return shift_datetime(start, days, zone), shift_datetime(end, days, zone)

def projected_date(anchor, index):
    if anchor is None or index is None:
        return None
    try:
        return anchor + datetime.timedelta(days=index - 1)
    except OverflowError:
        raise DayPlanError('The trip would end after the year 9999.')

def inclusive_span(start, end):
    if not start or not end:
        return None
    return (end - start).days + 1

def contiguous_runs(indexes: Iterable[int]):
    values = sorted(set(indexes))
    runs = []
    for value in values:
        if runs and value == runs[-1][1] + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return [(start, end) for start, end in runs]

def _date_range(start, end):
    current = start
    while current <= end:
        yield current
        current += datetime.timedelta(days=1)
