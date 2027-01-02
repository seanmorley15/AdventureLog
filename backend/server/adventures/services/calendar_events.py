from __future__ import annotations

from datetime import date, datetime, timedelta, timezone as dt_timezone
from typing import Iterable

from django.conf import settings
from django.db.models import Prefetch, Q, prefetch_related_objects
from icalendar import Calendar, Event, vCalAddress, vText
from django.utils import timezone

from adventures.models import (
    Activity,
    Checklist,
    Collection,
    CollectionItineraryItem,
    Location,
    Lodging,
    Note,
    Transportation,
    Visit,
)
from adventures.access.audience import member_collections_q
from core.parsing import parse_iso_date
from core.queries import in_any
from adventures.services.travelers import where_ive_been_q
from adventures.services.day_plan import (
    is_visit_all_day, local_date, projected_date, span_bounds, visit_local_dates,
)
from adventures.services.day_plan.dates import _tzinfo, is_all_day

CALENDAR_EVENT_COLORS = {
    'visit': '#3b82f6',
    'transportation': '#f97316',
    'lodging': '#8b5cf6',
    'collection': '#10b981',
    'note': '#6366f1',
    'checklist': '#14b8a6',
    'stop': '#0ea5e9',
    'activity': '#ef4444',
}

ALL_EVENT_TYPES = tuple(CALENDAR_EVENT_COLORS.keys())

# Keyed by Transportation.type; 'other' uses the road fallback.
TRANSPORT_ICONS = {
    'car': '🚗',
    'motorcycle': '🏍️',
    'plane': '✈️',
    'train': '🚆',
    'bus': '🚌',
    'boat': '🚢',
    'bike': '🚲',
    'walking': '🚶',
}


def _parse_types_param(value: str | None) -> set[str]:
    if not value:
        return set(ALL_EVENT_TYPES)
    requested = {item.strip().lower() for item in value.split(',') if item.strip()}
    return requested & set(ALL_EVENT_TYPES) or set(ALL_EVENT_TYPES)


def _member_collections(user):
    return Collection.objects.filter(member_collections_q(user))


def _calendar_collections(user, collection=None):
    """
    Collections whose events reach this user's calendar.

    Archived collections are left out, and so are trips with no anchor: their
    days have no calendar date yet. That holds for the owner too. Asked for one
    collection, only that one, archived or not.
    """
    collections = _member_collections(user)
    if collection is not None:
        collections = collections.filter(pk=collection.pk)
    else:
        collections = collections.exclude(is_archived=True)
    return collections.exclude(type=Collection.Type.TRIP, start_date__isnull=True)


def _is_day_plan_q():
    """A trip planned by days. A folder keeps saved days hidden, so it is not one."""
    return Q(type=Collection.Type.TRIP, itinerary_days__index__isnull=False)


def _near_range_q(start: str, end: str, range_start: date | None, range_end: date | None, *, dates=False) -> Q:
    """
    Rows whose ``start`` to ``end`` can touch the range, so the rest are never loaded. It has two
    days' slack for time zones and is only a first pass: ``_event_overlaps_range`` still decides.
    ``dates``: the columns are dates, not instants.
    """
    def bound(day):
        return day if dates else datetime.combine(day, datetime.min.time(), tzinfo=dt_timezone.utc)

    q = Q()
    if range_end is not None:
        latest = bound(range_end + timedelta(days=3))
        q &= Q(**{f'{start}__lt': latest}) | Q(**{f'{start}__isnull': True, f'{end}__lt': latest})
    if range_start is not None:
        earliest = bound(range_start - timedelta(days=2))
        q &= Q(**{f'{start}__gte': earliest}) | Q(**{f'{end}__gte': earliest})
    return q


def _child_queryset(model, user, collection=None):
    """
    Lodging, transport, notes, and checklists the user sees outside a day plan.

    Children of a day-based trip are emitted from their placements instead, and
    children of hidden collections are dropped. For one collection, only its own.
    """
    visible = _calendar_collections(user, collection).exclude(_is_day_plan_q()).values('id')
    shown = [model.objects.filter(collection__in=visible).values('pk')]
    if collection is None:
        shown.append(model.objects.filter(user=user.id, collection__isnull=True).values('pk'))
    return model.objects.filter(in_any(*shown)).select_related('collection')


def _to_iso(value: datetime | date | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            # A floating time (``_plan_clock`` with no zone): the same clock for everyone, no offset.
            return value.isoformat()
        return value.isoformat().replace('+00:00', 'Z')
    return value.isoformat()


def _event_overlaps_range(
    start: datetime | date | None,
    end: datetime | date | None,
    range_start: date | None,
    range_end: date | None,
    start_tz: str | None = None,
    end_tz: str | None = None,
) -> bool:
    """
    Whether an event touches the range, by its local dates: each bound is read in its own zone,
    so a 7 PM New York booking is still on its own evening. A visit passes its dates
    (``visit_local_dates``).
    """
    if start is None:
        return False
    if range_start is None and range_end is None:
        return True

    event_start = local_date(start, start_tz)
    event_end = event_start if end is None else local_date(end, end_tz or start_tz)

    if range_start and event_end < range_start:
        return False
    if range_end and event_start > range_end:
        return False
    return True


def _build_event(
    *,
    event_id: str,
    event_type: str,
    title: str,
    start: datetime | date,
    end: datetime | date | None,
    all_day: bool,
    timezone_name: str | None,
    icon: str,
    category: str,
    location_label: str = '',
    description: str = '',
    url: str = '',
    resource_id: str = '',
    collection_id: str | None = None,
    collection_name: str | None = None,
    end_timezone_name: str | None = None,
) -> dict:
    return {
        'id': event_id,
        'type': event_type,
        'title': title,
        'start': _to_iso(start),
        'end': _to_iso(end or start),
        'all_day': all_day,
        'timezone': timezone_name,
        'end_timezone': end_timezone_name or timezone_name,
        'color': CALENDAR_EVENT_COLORS.get(event_type, '#64748b'),
        'icon': icon,
        'category': category,
        'location_label': location_label or '',
        'description': description or '',
        'url': url or '',
        'resource_id': resource_id or '',
        'collection_id': collection_id,
        'collection_name': collection_name,
    }


def _visit_events(
    user,
    range_start: date | None,
    range_end: date | None,
    collection=None,
) -> list[dict]:
    events: list[dict] = []
    # A person sees the visits they travelled on, for places they own or share through a collection.
    locations = Location.objects.filter(where_ive_been_q(user))
    if collection is not None:
        # One collection's calendar: the visits to its places, as the collection calendar shows them.
        locations = locations.filter(collections__in=_calendar_collections(user, collection).values('pk'))
    visits = Visit.objects.filter(
        _near_range_q('start_date', 'end_date', range_start, range_end),
        travelers=user, start_date__isnull=False,
    )
    locations = (
        locations
        .filter(pk__in=visits.values('location_id'))
        .select_related('category')
        .prefetch_related(
            Prefetch(
                'visits',
                queryset=visits.only(
                    'id', 'location_id', 'start_date', 'end_date', 'timezone', 'notes'
                ),
            ),
            # Only trips this person owns or belongs to: another trip holding the place is not theirs to name.
            Prefetch('collections', queryset=Collection.objects.filter(pk__in=_member_collections(user).values('pk'))),
        )
    )

    for location in locations:
        # .first() would bypass the prefetch and query once per place; pick by pk in memory.
        shown_in = collection or min(location.collections.all(), key=lambda c: c.pk, default=None)
        collection_id = str(shown_in.id) if shown_in else None
        collection_name = shown_in.name if shown_in else None
        category_name = location.category.name if location.category else 'Adventure'
        category_icon = location.category.icon if location.category else '📍'

        for visit in location.visits.all():
            if not visit.start_date:
                continue
            # The one visit rule reads both bounds together: a date only when both are UTC midnight.
            if not _event_overlaps_range(
                *visit_local_dates(visit.start_date, visit.end_date, visit.timezone), range_start, range_end,
            ):
                continue

            all_day = is_visit_all_day(visit.start_date, visit.end_date)
            events.append(
                _build_event(
                    event_id=f'visit-{visit.id}',
                    event_type='visit',
                    title=location.name,
                    start=visit.start_date,
                    end=visit.end_date or visit.start_date,
                    all_day=all_day,
                    timezone_name=visit.timezone,
                    icon=category_icon,
                    category=category_name,
                    location_label=location.location or '',
                    description=visit.notes or location.description or '',
                    url=f'/locations/{location.id}',
                    resource_id=str(location.id),
                    collection_id=collection_id,
                    collection_name=collection_name,
                )
            )
    return events


def _transportation_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    events: list[dict] = []
    transportations = _child_queryset(Transportation, user, collection).filter(
        _near_range_q('date', 'end_date', range_start, range_end)
    )

    for item in transportations:
        if not item.date:
            continue
        if not _event_overlaps_range(
            item.date, item.end_date or item.date, range_start, range_end,
            start_tz=item.start_timezone or item.end_timezone,
            end_tz=item.end_timezone or item.start_timezone,
        ):
            continue

        route = ' → '.join(filter(None, [item.from_location, item.to_location]))
        icon = TRANSPORT_ICONS.get((item.type or '').lower(), '🛣️')
        collection_id = str(item.collection_id) if item.collection_id else None

        events.append(
            _build_event(
                event_id=f'transportation-{item.id}',
                event_type='transportation',
                title=item.name or item.type or 'Transportation',
                start=item.date,
                end=item.end_date or item.date,
                # All-day journeys are saved without a time zone; a timed one at 00:00 UTC keeps its zone.
                all_day=is_all_day(item.date, item.start_timezone),
                timezone_name=item.start_timezone or item.end_timezone,
                end_timezone_name=item.end_timezone or item.start_timezone,
                icon=icon,
                category=item.type or 'Transportation',
                location_label=route,
                description=item.description or '',
                url=f'/transportations/{item.id}',
                resource_id=str(item.id),
                collection_id=collection_id,
                collection_name=item.collection.name if item.collection else None,
            )
        )
    return events


def _lodging_calendar_end(check_in: datetime | None, check_out: datetime | None) -> datetime | date | None:
    if not check_out:
        return check_in
    if not check_in:
        return check_out

    check_in_date = check_in.date() if isinstance(check_in, datetime) else check_in
    check_out_date = check_out.date() if isinstance(check_out, datetime) else check_out
    if check_out_date <= check_in_date:
        return check_out
    return check_out_date - timedelta(days=1)


def _lodging_span(stay, first_day=None, last_day=None):
    """
    (start, end, all_day) of a stay on the calendar. A date-only stay covers its nights; a timed
    one (a time zone, or a time other than UTC midnight) runs from check-in to check-out.
    ``first_day``/``last_day`` stand in for a stay with no dates on a day plan.
    """
    start = stay.check_in or stay.check_out
    if start is None:
        return first_day, last_day or first_day, True
    if is_all_day(start, stay.timezone):
        return start, _lodging_calendar_end(stay.check_in, stay.check_out) or last_day or start, True
    end = stay.check_out or start
    return start, max(end, start), False


def _lodging_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    events: list[dict] = []
    stays = _child_queryset(Lodging, user, collection).filter(
        _near_range_q('check_in', 'check_out', range_start, range_end)
    )

    for stay in stays:
        start, end, all_day = _lodging_span(stay)
        if not start:
            continue
        if not _event_overlaps_range(start, end, range_start, range_end, start_tz=stay.timezone):
            continue

        collection_id = str(stay.collection_id) if stay.collection_id else None
        events.append(
            _build_event(
                event_id=f'lodging-{stay.id}',
                event_type='lodging',
                title=stay.name,
                start=start,
                end=end,
                all_day=all_day,
                timezone_name=stay.timezone,
                icon='🏨',
                category=stay.type or 'Lodging',
                location_label=stay.location or '',
                description=stay.description or '',
                url=f'/lodging/{stay.id}',
                resource_id=str(stay.id),
                collection_id=collection_id,
                collection_name=stay.collection.name if stay.collection else None,
            )
        )
    return events


def _collection_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    events: list[dict] = []
    collections = _calendar_collections(user, collection)

    for trip in collections:
        if not trip.start_date:
            continue
        end = trip.end_date or trip.start_date
        if not _event_overlaps_range(trip.start_date, end, range_start, range_end):
            continue

        events.append(
            _build_event(
                event_id=f'collection-{trip.id}',
                event_type='collection',
                title=trip.name,
                start=trip.start_date,
                end=end,
                all_day=True,
                timezone_name=None,
                icon='🗺️',
                category='Trip',
                location_label='',
                description=trip.description or '',
                url=f'/collections/{trip.id}',
                resource_id=str(trip.id),
                collection_id=str(trip.id),
                collection_name=trip.name,
            )
        )
    return events


def _note_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    events: list[dict] = []
    notes = _child_queryset(Note, user, collection).filter(date__isnull=False)

    for note in notes:
        if not _event_overlaps_range(note.date, note.date, range_start, range_end):
            continue

        collection_id = str(note.collection_id) if note.collection_id else None
        url = f'/collections/{collection_id}?view=notes' if collection_id else ''
        events.append(
            _build_event(
                event_id=f'note-{note.id}',
                event_type='note',
                title=note.name,
                start=note.date,
                end=note.date,
                all_day=True,
                timezone_name=None,
                icon='📝',
                category='Note',
                description=note.content or '',
                url=url,
                resource_id=str(note.id),
                collection_id=collection_id,
                collection_name=note.collection.name if note.collection else None,
            )
        )
    return events


def _checklist_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    events: list[dict] = []
    checklists = _child_queryset(Checklist, user, collection).filter(date__isnull=False)

    for checklist in checklists:
        if not _event_overlaps_range(checklist.date, checklist.date, range_start, range_end):
            continue

        collection_id = str(checklist.collection_id) if checklist.collection_id else None
        url = f'/collections/{collection_id}?view=checklists' if collection_id else ''
        events.append(
            _build_event(
                event_id=f'checklist-{checklist.id}',
                event_type='checklist',
                title=checklist.name,
                start=checklist.date,
                end=checklist.date,
                all_day=True,
                timezone_name=None,
                icon='✅',
                category='Checklist',
                url=url,
                resource_id=str(checklist.id),
                collection_id=collection_id,
                collection_name=checklist.collection.name if checklist.collection else None,
            )
        )
    return events


def _plan_clock(day, clock, tz_name):
    """
    A placement's local time on a projected day: aware in its zone, or naive when neither the stop
    nor the trip has one. A planned time with no zone floats: it is the same clock for everyone,
    not a UTC time (P2-c).
    """
    if not tz_name:
        return datetime.combine(day, clock)
    return datetime.combine(day, clock, tzinfo=_tzinfo(tz_name))


def _owner_visit_spans(user, location_ids) -> dict[str, list[tuple[date, date]]]:
    """By location, the first and last dates of the visits already on this user's calendar: those they travelled on."""
    spans: dict[str, list[tuple[date, date]]] = {}
    visits = Visit.objects.filter(
        travelers=user, location_id__in=location_ids, start_date__isnull=False
    )
    for visit in visits:
        spans.setdefault(str(visit.location_id), []).append(
            visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
        )
    return spans


def _plan_events(user, range_start: date | None, range_end: date | None, collection=None) -> list[dict]:
    """
    One event per non-optional placement on an anchored, unarchived day plan.

    Owner and collaborators get the same plan. Ideas, trip-wide items, and
    optional placements have no date and are left out. A span is one event.
    """
    events: list[dict] = []
    collections = (
        _calendar_collections(user, collection)
        .filter(_is_day_plan_q(), start_date__isnull=False)
        .distinct()
    )
    if range_start is not None or range_end is not None:
        # The trips near the range, and any with a booking there: a flight can be days before its trip.
        # A booking with only one of its dates lasts from or until its day of the trip, so its trip counts.
        collections = collections.filter(
            _near_range_q('start_date', 'end_date', range_start, range_end, dates=True)
            | Q(end_date__isnull=True)
            | Q(pk__in=Lodging.objects.filter(
                _near_range_q('check_in', 'check_out', range_start, range_end)
                | Q(check_in__isnull=True, check_out__isnull=False) | Q(check_in__isnull=False, check_out__isnull=True),
                collection__isnull=False).values('collection_id'))
            | Q(pk__in=Transportation.objects.filter(
                _near_range_q('date', 'end_date', range_start, range_end) | Q(date__isnull=True, end_date__isnull=False),
                collection__isnull=False).values('collection_id'))
        )
    collections = list(collections)
    if not collections:
        return events
    by_id = {c.id: c for c in collections}

    items = list(
        CollectionItineraryItem.objects.filter(
            collection_id__in=by_id.keys(),
            day__isnull=False,
            day__index__isnull=False,
            is_global=False,
            is_optional=False,
        )
        .select_related('day', 'content_type')
        .prefetch_related('item')
        .order_by('day__index', 'order')
    )
    # Each stop reads its place's category: load them for every place at once.
    prefetch_related_objects(
        [i.item for i in items if i.content_type.model == 'location' and i.item is not None],
        'category',
    )
    location_ids = [i.object_id for i in items if i.content_type.model == 'location']
    visit_spans = _owner_visit_spans(user, location_ids) if location_ids else {}

    for item in items:
        trip = by_id[item.collection_id]
        model = item.content_type.model
        obj = item.item
        if obj is None:
            continue
        start_index, end_index = span_bounds(item)
        first_day = projected_date(trip.start_date, start_index)
        last_day = projected_date(trip.start_date, end_index)
        tz_name = item.timezone or trip.timezone
        common = {
            'collection_id': str(trip.id),
            'collection_name': trip.name,
        }

        if model == 'lodging':
            start, end, all_day = _lodging_span(obj, first_day, last_day)
            if not _event_overlaps_range(start, end, range_start, range_end, start_tz=obj.timezone):
                continue
            events.append(_build_event(
                event_id=f'lodging-{obj.id}', event_type='lodging', title=obj.name,
                start=start, end=end, all_day=all_day, timezone_name=obj.timezone, icon='🏨',
                category=obj.type or 'Lodging', location_label=obj.location or '',
                description=obj.description or '', url=f'/lodging/{obj.id}',
                resource_id=str(obj.id), **common,
            ))
            continue

        if model == 'transportation':
            start = obj.date or first_day
            end = obj.end_date or (obj.date if obj.date else last_day)
            if not _event_overlaps_range(
                start, end, range_start, range_end,
                start_tz=obj.start_timezone or obj.end_timezone,
                end_tz=obj.end_timezone or obj.start_timezone,
            ):
                continue
            all_day = not isinstance(start, datetime) or is_all_day(start, obj.start_timezone)
            route = ' → '.join(filter(None, [obj.from_location, obj.to_location]))
            events.append(_build_event(
                event_id=f'transportation-{obj.id}', event_type='transportation',
                title=obj.name or obj.type or 'Transportation', start=start, end=end,
                all_day=all_day, timezone_name=obj.start_timezone or obj.end_timezone,
                end_timezone_name=obj.end_timezone or obj.start_timezone,
                icon=TRANSPORT_ICONS.get((obj.type or '').lower(), '🛣️'),
                category=obj.type or 'Transportation', location_label=route,
                description=obj.description or '', url=f'/transportations/{obj.id}',
                resource_id=str(obj.id), **common,
            ))
            continue

        if model == 'location' and any(
            start <= first_day <= end for start, end in visit_spans.get(str(obj.id), ())
        ):
            # The owner's visit on this place and date is already an event.
            continue

        if not _event_overlaps_range(first_day, last_day, range_start, range_end):
            continue
        start, end, all_day = first_day, last_day, True
        if item.start_time:
            start = _plan_clock(first_day, item.start_time, tz_name)
            end = _plan_clock(last_day, item.end_time, tz_name) if item.end_time else start
            if end < start:
                end = start
            all_day = False

        if model == 'location':
            category = obj.category
            events.append(_build_event(
                event_id=f'stop-{item.id}', event_type='stop', title=obj.name,
                start=start, end=end, all_day=all_day, timezone_name=tz_name if not all_day else None,
                icon=category.icon if category else '📍',
                category=category.name if category else 'Stop',
                location_label=obj.location or '', description=obj.description or '',
                url=f'/collections/{trip.id}', resource_id=str(obj.id), **common,
            ))
        elif model == 'note':
            events.append(_build_event(
                event_id=f'note-{obj.id}', event_type='note', title=obj.name,
                start=start, end=end, all_day=all_day, timezone_name=None, icon='📝',
                category='Note', description=obj.content or '',
                url=f'/collections/{trip.id}', resource_id=str(obj.id), **common,
            ))
        elif model == 'checklist':
            events.append(_build_event(
                event_id=f'checklist-{obj.id}', event_type='checklist', title=obj.name,
                start=start, end=end, all_day=all_day, timezone_name=None, icon='✅',
                category='Checklist', url=f'/collections/{trip.id}',
                resource_id=str(obj.id), **common,
            ))

    activities = Activity.objects.filter(
        day__collection_id__in=by_id.keys(), day__index__isnull=False
    ).select_related('day')
    for activity in activities:
        trip = by_id[activity.day.collection_id]
        day = projected_date(trip.start_date, activity.day.index)
        if not _event_overlaps_range(day, day, range_start, range_end):
            continue
        events.append(_build_event(
            event_id=f'activity-{activity.id}', event_type='activity', title=activity.name,
            start=day, end=day, all_day=True, timezone_name=None, icon='🥾',
            category=activity.sport_type or 'Activity', url=f'/collections/{trip.id}',
            resource_id=str(activity.id), collection_id=str(trip.id),
            collection_name=trip.name,
        ))
    return events


_EVENT_BUILDERS = {
    'visit': _visit_events,
    'transportation': _transportation_events,
    'lodging': _lodging_events,
    'collection': _collection_events,
    'note': _note_events,
    'checklist': _checklist_events,
}


def get_calendar_events_for_user(
    user,
    *,
    start: str | None = None,
    end: str | None = None,
    types: str | None = None,
    collection=None,
) -> list[dict]:
    """The user's calendar, or with ``collection`` only that collection's events (archived or not)."""
    range_start = parse_iso_date(start)
    range_end = parse_iso_date(end)
    selected_types = _parse_types_param(types)

    events: list[dict] = []
    for event_type, builder in _EVENT_BUILDERS.items():
        if event_type in selected_types:
            events.extend(builder(user, range_start, range_end, collection=collection))
    events.extend(
        event for event in _plan_events(user, range_start, range_end, collection=collection)
        if event['type'] in selected_types
    )

    events.sort(key=lambda item: item.get('start') or '')
    return events


def iter_calendar_events_for_ics(user, collection=None) -> Iterable[dict]:
    return get_calendar_events_for_user(user, collection=collection)


def _parse_event_datetime(value: str | None):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return None


def _absolute_url(path: str) -> str:
    """An event's app page as a full link: calendar apps cannot resolve a path."""
    if not path or path.startswith(('http://', 'https://')):
        return path
    return settings.FRONTEND_URL.rstrip('/') + '/' + path.lstrip('/')


def _in_zone(value: datetime, tz_name: str | None) -> datetime:
    """
    A timed event's instant on its record's own clock, so the file carries the zone (TZID). A
    floating time (naive: a planned time with no zone) stays naive, so it is written with no TZID
    and no Z and every calendar shows the same clock.
    """
    if value.tzinfo is None:
        return value
    return value.astimezone(_tzinfo(tz_name))


def build_ics_calendar(user, collection=None) -> bytes:
    """
    The user's calendar events, or one collection's, as an iCalendar (RFC 5545) file.

    A timed event is written in its record's zone (an arrival in its landing zone); an all-day
    one (only a UTC midnight with no zone, or a visit's date) as its dates.
    """
    name = f'{user.first_name} {user.last_name}'.strip() or user.username
    cal = Calendar()
    cal.add('prodid', '-//AdventureLog Calendar//adventurelog.app//')
    cal.add('version', '2.0')
    cal.add('calscale', 'GREGORIAN')
    cal.add('method', 'PUBLISH')
    cal.add('x-wr-calname', collection.name if collection is not None else 'AdventureLog')

    for item in iter_calendar_events_for_ics(user, collection):
        start_dt = _parse_event_datetime(item.get('start'))
        if not start_dt:
            continue
        end_dt = _parse_event_datetime(item.get('end')) or start_dt

        event = Event()
        event.add('uid', f"{item['id']}@adventurelog")
        event.add('summary', f"{item.get('icon', '')} {item.get('title', 'Event')}".strip())
        event.add('dtstamp', datetime.now())
        event.add('transp', 'TRANSPARENT')
        event.add('class', 'PRIVATE')
        event.add('created', datetime.now())
        event.add('last-modified', datetime.now())
        if item.get('description'):
            event.add('description', item['description'])
        if item.get('location_label'):
            event.add('location', item['location_label'])
        if item.get('url'):
            event.add('url', _absolute_url(item['url']))
        categories = [item.get('category', 'Adventure')]
        if item.get('collection_name'):
            categories.append(item['collection_name'])
        event.add('categories', categories)

        if item.get('all_day'):
            event.add('dtstart', start_dt.date())
            event.add('dtend', end_dt.date() + timedelta(days=1))
        else:
            start_local = _in_zone(start_dt, item.get('timezone'))
            end_local = _in_zone(max(end_dt, start_dt), item.get('end_timezone') or item.get('timezone'))
            event.add('dtstart', start_local)
            event.add('dtend', end_local)

        organizer = vCalAddress(f'MAILTO:{user.email}')
        organizer.params['cn'] = vText(name)
        event.add('organizer', organizer)
        cal.add_component(event)

    # A VTIMEZONE for every TZID the events use.
    cal.add_missing_timezones()
    return cal.to_ical()

