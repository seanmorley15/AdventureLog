"""Date and timezone arithmetic for a day-based trip. No database access."""

from __future__ import annotations

import datetime
from typing import Iterable



def _tzinfo(name):
    from zoneinfo import ZoneInfo

    try:
        return ZoneInfo(name) if name else datetime.timezone.utc
    except Exception:
        return datetime.timezone.utc

def _is_utc_bound(value):
    utc_value = value.astimezone(datetime.timezone.utc)
    return utc_value.time() in (datetime.time.min, datetime.time.max)

def _is_all_day(value, tz_name=None):
    """
    A date-only value: UTC midnight (or legacy 23:59:59) with no time zone. A booking with a zone
    keeps its clock even at 00:00 UTC (7 PM in New York), as the frontend's ``isAllDayEntry`` reads it.
    """
    return not tz_name and _is_utc_bound(value)

# The one all-day rule for a booking, for callers outside the day plan (serializers).
is_all_day = _is_all_day

def local_date(value, tz_name=None):
    """Calendar date of a stored datetime in ``tz_name``. UTC midnight with no zone is a date-only value."""
    if value is None:
        return None
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        if _is_all_day(value, tz_name):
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
        if _is_all_day(existing, tz_name):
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
    if _is_all_day(value, tz_name):
        return value + datetime.timedelta(days=days)
    tz = _tzinfo(tz_name)
    local = value.astimezone(tz).replace(tzinfo=None) + datetime.timedelta(days=days)
    return local.replace(tzinfo=tz, fold=0).astimezone(datetime.timezone.utc)

def _visit_zone(value, tz_name):
    """The zone a visit's datetime is read in: none when it is a date (UTC midnight), else ``tz_name``."""
    if isinstance(value, datetime.datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=datetime.timezone.utc)
        if _is_utc_bound(value):
            return None
    return tz_name

def visit_local_date(value, tz_name=None):
    """
    Calendar date of a visit's start or end. Visits keep their own all-day rule: UTC midnight is a
    date, whatever the visit's time zone (the frontend's ``isVisitAllDay``). A timed visit is read
    in its zone.
    """
    return local_date(value, _visit_zone(value, tz_name))

def shift_visit_datetime(value, days, tz_name=None):
    """``shift_datetime`` for a visit: an all-day visit moves as a date, a timed one keeps its clock."""
    return shift_datetime(value, days, _visit_zone(value, tz_name))

def projected_date(anchor, index):
    if anchor is None or index is None:
        return None
    return anchor + datetime.timedelta(days=index - 1)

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
