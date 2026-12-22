"""Logging a placed record as a visit."""

from __future__ import annotations

import datetime

from django.db import transaction
from django.utils import timezone

from .errors import DayPlanError
from .dates import all_day, projected_date, visit_local_dates
from .registry import item_kind
from .spans import span_bounds
from .visit_sync import stop_visit_dates


def _visit_on_dates(location_id, start, end, collection, actor=None):
    """
    An existing visit whose dates overlap this stop. The earliest start wins. Only a visit of this
    trip or of no trip is taken; a visit another trip marked is that trip's. With an
    ``actor``, only a visit they may see (``visit_access``: theirs, one of a trip they are on, or any
    at their own place) is taken, never one that exists only in the owner's other trips.
    """
    from django.db.models import Q

    from adventures.models import Visit
    from adventures.services.visit_access import visible_visits_q

    visits = Visit.objects.filter(Q(collection=collection) | Q(collection__isnull=True), location_id=location_id)
    if actor is not None:
        visits = visits.filter(visible_visits_q(actor))
    match = None
    match_start = None
    for visit in visits:
        visit_start, visit_end = visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
        if visit_start is None or visit_end is None:
            continue
        if visit_start <= end and visit_end >= start and (match_start is None or visit_start < match_start):
            match = visit
            match_start = visit_start
    return match


def _place_idea_on_visit_day(item, visit_day):
    """
    Put an Ideas stop just marked visited on the trip's day for ``visit_day`` (Q16). An undated
    trip, or a date that is none of the trip's days, leaves it in Ideas.
    """
    from .placement import move_placement
    from .registry import trip_day_on

    day = None if item.day_id is not None or item.is_global else trip_day_on(item.collection, visit_day)
    if day is not None:
        move_placement(item.collection, item, day=day)

def _add_details(visit, details):
    """Give ``visit`` the rating, note and cost the marker entered, where it has none: never replace one."""
    blank = [field for field in details if getattr(visit, field) in (None, '')]
    for field in blank:
        setattr(visit, field, details[field])
    if blank:
        # A cost is stored in two columns.
        visit.save(update_fields=[*blank, *(['cost_currency'] if 'cost' in blank else []), 'updated_at'])


def log_visited(item, visit_date=None, travelers=None, actor=None, timezone_name=None, details=None):
    """
    Create one visit for a location placement, or return one that already covers it.

    A visit of this trip, or of no trip, already on these dates is linked instead of copied (and then
    belongs to this trip); one another trip marked stays that trip's. The visit records the trip. Uses the
    projected date; ``visit_date`` is required when the trip has no anchor or the
    placement is in Ideas. Both visit bounds are always set. An Ideas placement in a dated trip
    moves to the day of ``visit_date``.

    The people who travelled are exactly ``travelers`` when a list is given (the actor may
    leave themselves off), else just ``actor``. A new visit lists exactly them; a visit that
    already existed gains them ("I was there too"). ``actor`` is a request (so a guest link is
    named by its label in notifications) or a user. A guest link has no account, so it is never
    a traveler: with nobody named a new visit keeps its default, the owner, who is told.

    ``timezone_name`` is the marker's device zone. A new visit records the zone
    ``resolve_visit_zone`` picks (the stop's, the device's or the trip's, the first in which the day
    has begun), so "today" on the marker's device is accepted and counts at once; a day that has
    begun in none of them is refused.

    ``details`` is the ``rating``, ``notes`` and ``cost`` (``Money``) the marker entered: a new visit gets them, and a visit
    already there gets each only where it has none (``_add_details``).
    """
    from adventures.models import Visit

    details = {field: value for field, value in (details or {}).items() if value not in (None, '')}
    from adventures.services import travelers as traveler_rules

    named = [getattr(actor, 'user', actor)] if travelers is None else travelers
    people = list({user.pk: user for user in named if user is not None and user.is_authenticated}.values())

    if item_kind(item) != 'location':
        raise DayPlanError('Only location stops can be logged as visited.')
    if item.logged_visit_id:
        traveler_rules.add_travelers(item.logged_visit, people, actor, item.collection)
        _add_details(item.logged_visit, details)
        return item.logged_visit, False

    with transaction.atomic():
        anchor = item.collection.start_date
        start_index, end_index = span_bounds(item)
        start_day = projected_date(anchor, start_index) if start_index else None
        end_day = projected_date(anchor, end_index) if end_index else None
        if visit_date is not None:
            span_days = (end_index - start_index) if start_index else 0
            start_day = visit_date
            end_day = visit_date + datetime.timedelta(days=span_days)
        if start_day is None:
            raise DayPlanError('Choose the date you visited.', code='date_required')

        # A trip visit records a day that has happened, within its trip's dates (whoever marks it),
        # whether it is new or an older visit this trip takes over.
        from adventures.models import Location
        from adventures.services.visit_access import ensure_visit_in_trip_dates
        from adventures.services.visited import ensure_not_in_future, resolve_visit_zone

        timezone_name = resolve_visit_zone(item.timezone, timezone_name, item.collection.timezone, start_day)
        ensure_not_in_future(all_day(start_day), timezone_name, end=all_day(end_day or start_day))
        trip = item.collection
        if actor is not None or (trip.start_date and trip.end_date):
            ensure_visit_in_trip_dates(
                actor, Location.objects.get(pk=item.object_id), all_day(start_day), all_day(end_day or start_day),
                collection=trip,
            )

        existing = _visit_on_dates(item.object_id, start_day, end_day or start_day, item.collection, actor)
        if existing is not None:
            if existing.collection_id is None:
                # An older visit with no trip, marked from this one, now belongs to it.
                existing.collection = item.collection
                existing.save(update_fields=['collection', 'updated_at'])
            item.logged_visit = existing
            item.save(update_fields=['logged_visit', 'updated_at'])
            _place_idea_on_visit_day(item, start_day)
            traveler_rules.add_travelers(existing, people, actor, item.collection)
            _add_details(existing, details)
            return existing, False

        # A stop with times that have come records them (in the stop's zone); else the visit is all-day.
        start, end, stop_zone = stop_visit_dates(item, start_day, end_day)
        if stop_zone and start <= timezone.now():
            timezone_name = stop_zone
        else:
            start, end = all_day(start_day), all_day(end_day or start_day)
        visit = Visit.objects.create(
            location_id=item.object_id,
            start_date=start,
            end_date=end,
            timezone=timezone_name,
            collection=item.collection,
            created_by=traveler_rules.account_of(actor),
            **details,
        )
        if people:
            # Replaces the owner default: someone logging alone is the only traveler.
            traveler_rules.set_travelers(visit, people, actor, fresh=True, collection=item.collection)
        else:
            traveler_rules.tell_owner_of_guest_visit(visit, actor, item.collection)
        item.logged_visit = visit
        item.save(update_fields=['logged_visit', 'updated_at'])
        _place_idea_on_visit_day(item, start_day)
        return visit, True

def log_day(collection, day, visit_date=None, travelers=None, actor=None, timezone_name=None):
    """
    Log every non-optional location stop on ``day`` that has no logged visit.

    Day activities are copied onto the visit when the day has one location stop.
    The day activity stays on the day. Every stop gets the same travelers: the list given, or just the actor.
    ``timezone_name`` is the marker's device zone, as ``log_visited`` takes it.
    """
    from adventures.models import CollectionItineraryItem
    from .files import promote_ready_activities

    items = CollectionItineraryItem.objects.filter(
        collection=collection,
        day=day,
        is_optional=False,
        logged_visit__isnull=True,
        content_type__model='location',
    ).select_related('day', 'content_type', 'collection').order_by('order')
    pending_activities = False
    from adventures.models import Activity
    if Activity.objects.filter(day=day, promoted_activity__isnull=True).exists():
        pending_activities = True
    if not items and not pending_activities:
        return []
    if collection.start_date is None and visit_date is None and (items or pending_activities):
        raise DayPlanError('Choose the date you visited.', code='date_required')
    from adventures.services import notifications

    logged = []
    # One notification per person for the whole day, not one per stop.
    with transaction.atomic(), notifications.batch(actor, collection):
        for item in items:
            visit, _ = log_visited(item, visit_date, travelers, actor, timezone_name)
            logged.append(item)
        promote_ready_activities(day, visit_date, travelers, actor, timezone_name)
    return logged


def mark_stops(collection, item_ids, travelers=None, actor=None, timezone_name=None):
    """
    The wrap-up review's Mark visited: each stop of ``item_ids`` marked visited on its own day
    (``log_visited``), all with the same travelers, and each person told once for the lot, as
    ``log_day`` does. Each stop is marked or not on its own. One result per id, in order:
    ``{'item', 'result': 'marked', 'visit'}``; ``skipped`` with ``code`` ``already_logged`` or
    ``no_day`` (in Ideas or trip-wide); or ``failed`` with the refusal's ``code`` and ``detail``
    (``not_found`` for a stop not in this trip).
    """
    from adventures.models import CollectionItineraryItem
    from adventures.services import notifications
    from core.errors import ServiceError

    stops = {
        str(stop.pk): stop
        for stop in CollectionItineraryItem.objects.filter(collection=collection, pk__in=item_ids)
        .select_related('day', 'content_type', 'collection')
    }
    results = []
    with transaction.atomic(), notifications.batch(actor, collection):
        for item_id in map(str, item_ids):
            stop = stops.get(item_id)
            if stop is None:
                results.append({'item': item_id, 'result': 'failed', 'code': 'not_found',
                                'detail': 'This stop is not in the trip.'})
            elif stop.logged_visit_id or stop.day_id is None:
                results.append({'item': item_id, 'result': 'skipped',
                                'code': 'already_logged' if stop.logged_visit_id else 'no_day'})
            else:
                try:
                    with transaction.atomic():
                        visit, _ = log_visited(stop, None, travelers, actor, timezone_name)
                except ServiceError as error:
                    results.append({'item': item_id, 'result': 'failed', 'code': error.code, 'detail': error.message})
                else:
                    results.append({'item': item_id, 'result': 'marked', 'visit': visit})
    return results
