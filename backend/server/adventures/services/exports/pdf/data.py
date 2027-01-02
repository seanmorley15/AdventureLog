"""Loading a collection for the PDF, and grouping its records by day."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple
from django.db.models import Prefetch
from django.utils import timezone
from adventures.models import Checklist, ChecklistItem, Collection, CollectionItineraryItem, Location, Lodging

from .text import format_date, money_parts, plain_text


def get_collection_for_pdf(collection_id) -> Collection:
    """Load a collection with relations needed for PDF export."""
    return (
        Collection.objects.filter(pk=collection_id)
        .select_related('primary_image', 'user')
        .prefetch_related(
            Prefetch(
                'locations',
                queryset=Location.objects.select_related(
                    'category', 'country', 'region', 'city'
                ).prefetch_related(
                    'visits__travelers', 'visits__images', 'images', 'trails', 'collections__shared_with'
                ),
            ),
            'transportation_set',
            'note_set',
            Prefetch(
                'lodging_set',
                queryset=Lodging.objects.prefetch_related('images'),
            ),
            'shared_with',
            Prefetch(
                'checklist_set',
                queryset=Checklist.objects.prefetch_related(
                    Prefetch('checklistitem_set', queryset=ChecklistItem.objects.order_by('name'))
                ),
            ),
            Prefetch(
                'itinerary_items',
                queryset=CollectionItineraryItem.objects.select_related('content_type').order_by(
                    'date', 'order'
                ),
            ),
            'itinerary_days',
        )
        .get()
    )


def trip_day_count(start: Optional[date], end: Optional[date]) -> Optional[int]:
    if not start or not end:
        return None
    return (end - start).days + 1


def _build_lookups(collection: Collection) -> Dict[str, Dict[str, Any]]:
    return {
        'location': {str(loc.id): loc for loc in collection.locations.all()},
        'transportation': {str(t.id): t for t in collection.transportation_set.all()},
        'lodging': {str(l.id): l for l in collection.lodging_set.all()},
        'note': {str(n.id): n for n in collection.note_set.all()},
        'checklist': {str(c.id): c for c in collection.checklist_set.all()},
    }


def resolve_item(
    itinerary_item: CollectionItineraryItem, lookups: Dict[str, Dict[str, Any]]
) -> Tuple[Optional[str], Optional[Any]]:
    model = itinerary_item.content_type.model
    obj = lookups.get(model, {}).get(str(itinerary_item.object_id))
    return model, obj


def _overnight_lodging_for_date(collection: Collection, day: date, scheduled_lodging_ids: set) -> List[Lodging]:
    from adventures.services.day_plan.dates import local_date

    result = []
    target = day
    for lodging in collection.lodging_set.all():
        if str(lodging.id) not in scheduled_lodging_ids:
            continue
        if not lodging.check_in or not lodging.check_out:
            continue
        check_in = local_date(lodging.check_in, lodging.timezone)
        check_out = local_date(lodging.check_out, lodging.timezone)
        if check_in <= target < check_out:
            result.append(lodging)
    return result


def _iter_trip_dates(start: date, end: date):
    from adventures.services.day_plan.dates import inclusive_span
    from adventures.services.day_plan.errors import check_day_count

    check_day_count(inclusive_span(start, end))
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def placed_item_keys(collection: Collection) -> set:
    keys = set()
    for item in collection.itinerary_items.all():
        keys.add((item.content_type.model, str(item.object_id)))
    return keys


def is_day_plan(collection: Collection) -> bool:
    return collection.type == Collection.Type.TRIP and any(
        d.index is not None for d in collection.itinerary_days.all()
    )


def _group_indexed_days(collection: Collection) -> Tuple[List[Dict[str, Any]], List[CollectionItineraryItem], Dict[str, Dict[str, Any]]]:
    """A day plan: one section per day index. The date shows only when anchored."""
    lookups = _build_lookups(collection)
    days = sorted((d for d in collection.itinerary_days.all() if d.index is not None), key=lambda d: d.index)

    by_day: Dict[Any, List[CollectionItineraryItem]] = {}
    global_items: List[CollectionItineraryItem] = []
    spans: List[CollectionItineraryItem] = []
    index_by_day = {d.pk: d.index for d in days}
    for item in collection.itinerary_items.all():
        if item.is_global:
            global_items.append(item)
        elif item.day_id in index_by_day:
            by_day.setdefault(item.day_id, []).append(item)
            if item.span_end_index and item.span_end_index > index_by_day[item.day_id]:
                spans.append(item)

    groups: List[Dict[str, Any]] = []
    for day in days:
        resolved = []
        for it in sorted(by_day.get(day.pk, []), key=lambda x: x.order):
            model, obj = resolve_item(it, lookups)
            if obj is not None:
                resolved.append({'order': it.order, 'type': model, 'object': obj, 'item': it})

        # Later days of a longer item: a stay goes in the day's header, anything else is a "continues" line.
        overnight, continuing = [], []
        for it in spans:
            start = index_by_day[it.day_id]
            if start < day.index <= it.span_end_index:
                model, obj = resolve_item(it, lookups)
                if obj is None:
                    continue
                if model == 'lodging':
                    overnight.append(obj)
                else:
                    continuing.append({
                        'type': model, 'object': obj,
                        'n': day.index - start + 1, 'of': it.span_end_index - start + 1,
                    })

        anchored_date = _projected_date(collection.start_date, day.index)
        label = f'Day {day.index}'
        if anchored_date:
            label = f'{label} · {format_date(anchored_date)}'
        groups.append(
            {
                'day': day,
                'date': anchored_date,
                'display_date': label,
                'day_name': day.name or None,
                'day_description': plain_text(day.description) if day.description else None,
                'items': resolved,
                'overnight_lodging': overnight,
                'continuing': continuing,
            }
        )
    return groups, global_items, lookups


def _projected_date(anchor: Optional[date], index: int) -> Optional[date]:
    return anchor + timedelta(days=index - 1) if anchor else None


def group_itinerary_days(collection: Collection) -> Tuple[List[Dict[str, Any]], List[CollectionItineraryItem], Dict[str, Dict[str, Any]]]:
    """Mirror the web planner: one section per day."""
    if is_day_plan(collection):
        return _group_indexed_days(collection)
    lookups = _build_lookups(collection)
    day_meta = {d.date: d for d in collection.itinerary_days.all()}

    dated_items: Dict[date, List[CollectionItineraryItem]] = {}
    global_items: List[CollectionItineraryItem] = []
    scheduled_lodging_ids = set()

    for item in collection.itinerary_items.all():
        model = item.content_type.model
        if model == 'lodging':
            scheduled_lodging_ids.add(str(item.object_id))
        if item.is_global:
            global_items.append(item)
        elif item.date:
            dated_items.setdefault(item.date, []).append(item)

    for items in dated_items.values():
        items.sort(key=lambda x: x.order)

    start = collection.start_date
    end = collection.end_date
    if not start or not end:
        if dated_items:
            dates = sorted(dated_items.keys())
            start = dates[0]
            end = dates[-1]
        else:
            return [], [], lookups

    days: List[Dict[str, Any]] = []
    for day in _iter_trip_dates(start, end):
        resolved = []
        for it in dated_items.get(day, []):
            model, obj = resolve_item(it, lookups)
            if obj is not None:
                resolved.append({'order': it.order, 'type': model, 'object': obj, 'item': it})

        overnight = _overnight_lodging_for_date(collection, day, scheduled_lodging_ids)
        meta = day_meta.get(day)
        days.append(
            {
                'day': meta,
                'date': day,
                'display_date': format_date(day),
                'day_name': meta.name if meta and meta.name else None,
                'day_description': plain_text(meta.description) if meta and meta.description else None,
                'items': resolved,
                'overnight_lodging': overnight,
                'continuing': [],  # Only a day plan's items can span days.
            }
        )
    return days, global_items, lookups


def travelled_on(visit, viewer) -> bool:
    """Whether ``viewer`` may see this visit: every visit with no viewer, else the ones they travelled on."""
    return viewer is None or any(t.pk == viewer.pk for t in visit.travelers.all())


def add_day_logs(collection: Collection, day_groups: List[Dict[str, Any]], viewer=None) -> None:
    """
    What happened on each day of a finished trip, as each group's ``log``. The trip's visits
    (``trip_visits``) that ``viewer`` travelled on (all of them without a viewer, as ``place_text``
    lists them) go on their local start day; one dated before the first day or after the last goes
    on that day, and a visit of several days is in ``continuing`` on its later ones. Then the day's
    own activities and trails, and the photos of its visits and of the day itself.
    """
    from adventures.services.day_plan.dates import visit_local_dates
    from adventures.services.day_plan.files import day_file_activities, day_file_images, day_file_trails
    from adventures.services.travelers import trip_visits

    from .media import printable

    for group in day_groups:
        group['log'] = {'visits': [], 'continuing': [], 'activities': [], 'trails': [], 'photos': []}
    dated = [group for group in day_groups if group['date']]
    if not dated:
        return
    by_date = {group['date']: group for group in dated}
    first, last = dated[0]['date'], dated[-1]['date']
    ids = set(trip_visits(collection).values_list('pk', flat=True))
    visits = [
        visit for location in collection.locations.all() for visit in location.visits.all()
        if visit.pk in ids and travelled_on(visit, viewer)
    ]
    for visit in sorted(visits, key=lambda v: v.start_date or v.created_at):
        start, end = visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
        if start:
            shown_on = min(max(start, first), last)
            log = by_date[shown_on]['log']
            log['visits'].append(visit)
            log['photos'].extend(photo for photo in visit.images.all() if printable(photo))
            for day, group in by_date.items():
                if end and shown_on < day <= end:
                    group['log']['continuing'].append({
                        'type': 'location', 'object': visit.location,
                        'n': (day - start).days + 1, 'of': (end - start).days + 1,
                    })

    by_day = {str(group['day'].pk): group['log'] for group in day_groups if group['day'] is not None}
    for kind, rows in (('activities', day_file_activities(collection)), ('trails', day_file_trails(collection))):
        for row in rows:
            if str(row.day_id) in by_day:
                by_day[str(row.day_id)][kind].append(row)
    # Only photos of the day itself count; those of its activities and trails stay with them.
    for photo in day_file_images(collection).select_related('content_type'):
        log = by_day.get(str(photo.object_id))
        if log is not None and photo.content_type.model == 'collectionitineraryday' and printable(photo):
            log['photos'].append(photo)


def _replace_prefetched(obj, name, items) -> None:
    cache = getattr(obj, '_prefetched_objects_cache', {})
    if name in cache:
        cache[name]._result_cache = list(items)


def apply_story_groups(collection: Collection, viewer=None) -> None:
    """
    Redact the loaded records in memory for a public reader. Nothing is saved.

    Uses the same groups as the story payload: costs, reservations, lodging
    address, coordinates, note text, and checklist text, all off until the
    owner turns them on. Private notes and checklist items stay hidden, and so
    do categories, tags, a place's trails and booking ratings, which no group shows. A
    place's photos are the web story's: its own, then this trip's visits'
    (``gallery``), whatever the groups; a stay shows its photos too. Its visit
    notes are the web story's for ``viewer`` (``story.story_visit_notes``).
    """
    from adventures.services.gallery import gallery_photos, story_visit_ids
    from adventures.services.story import story_visit_notes

    def on(name):
        return collection.story_group(name)

    trip_visit_ids = story_visit_ids(collection)
    visit_notes = story_visit_notes(collection, viewer)
    for location in collection.locations.all():
        _replace_prefetched(location, 'images', gallery_photos(location, trip_visit_ids))
        location._story_hide_visits = True
        location._story_visit_notes = visit_notes.get(location.pk, [])
        location.category = None
        location.tags = None
        _replace_prefetched(location, 'trails', [])
        if not location.is_public and not on('place_details'):
            location._story_hide_rating = True
            location.description = None
            location.link = None
            location.rating = None
        if not on('coordinates'):
            location.location = None
            location.coordinates = None
            location.city = None
            location.region = None
            location.country = None
        if not on('costs'):
            location.price = None
    for transport in collection.transportation_set.all():
        transport.rating = None
        if not on('coordinates'):
            transport.origin = None
            transport.destination = None
        if not on('reservations'):
            transport.flight_number = None
            transport.link = None
        if not on('costs'):
            transport.price = None
        if not on('note_text'):
            transport.description = None
    for lodging in collection.lodging_set.all():
        lodging.rating = None
        if not on('reservations'):
            lodging.reservation_number = None
            lodging.link = None
        if not on('costs'):
            lodging.price = None
        if not on('note_text'):
            lodging.description = None
        if not on('lodging_address'):
            lodging.location = None
            lodging.coordinates = None
    notes = [note for note in collection.note_set.all() if not note.is_private]
    for note in notes:
        if not on('note_text'):
            note.content = None
            note.links = None
    _replace_prefetched(collection, 'note_set', notes)
    for checklist in collection.checklist_set.all():
        items = [] if not on('checklist_text') else [
            item for item in checklist.checklistitem_set.all() if not item.is_private
        ]
        _replace_prefetched(checklist, 'checklistitem_set', items)


def keep_trip_visits(collection: Collection) -> None:
    """
    For a guest link: narrow the loaded places to the collection's own visits (``trip_visits``), so no
    other visit's date or rating is printed, whoever went. A place's rating is those visits' average.
    """
    from adventures.services.gallery import story_visit_ids
    from adventures.services.visit_ratings import summarize

    trip_visit_ids = story_visit_ids(collection)
    for location in collection.locations.all():
        visits = [visit for visit in location.visits.all() if visit.pk in trip_visit_ids]
        _replace_prefetched(location, 'visits', visits)
        location._shown_rating = summarize(location, [v.rating for v in visits if v.rating is not None])['average']


def _names(users) -> List[str]:
    names = []
    for user in users:
        name = (user.get_full_name() or '').strip() or user.username
        if name and name not in names:
            names.append(name)
    return names


def travelers(collection: Collection) -> List[str]:
    """The owner first, then everyone the collection is shared with."""
    return _names([collection.user, *collection.shared_with.all()])


def trip_travelers(collection: Collection) -> List[str]:
    """
    Who travelled on the trip's visits (``trip_visits``), owner first: only the owner and members,
    so nobody outside the trip is named. Empty when no visit has been logged.
    """
    from adventures.services.travelers import trip_visits

    mates = [collection.user, *collection.shared_with.all()]
    on_visits = set(
        trip_visits(collection).filter(travelers__isnull=False).values_list('travelers', flat=True)
    )
    return _names([user for user in mates if user.pk in on_visits])


def visit_info(location: Location, user=None) -> Tuple[bool, Optional[date]]:
    """
    Whether the person (the place's owner by default) has visited the place, and the date of its
    latest visit, from the loaded visits. With a person given, only visits they travelled on count.
    """
    if getattr(location, '_story_hide_visits', False):
        return False, None
    from adventures.services.day_plan.dates import visit_local_dates
    from adventures.services.visited import counts_for, has_started

    visited = location.is_visited_status(user)
    now = timezone.now()
    dates = [
        visit_local_dates(v.start_date, v.end_date, v.timezone)[0] for v in location.visits.all()
        if (has_started(v, now) if user is None else counts_for(v, user, now))
    ]
    return visited, max(dates) if dates else None


COST_LABELS = OrderedDict([('lodging', 'Stays'), ('transportation', 'Transport'), ('location', 'Places')])


def _trip_visit_costs(collection: Collection, locations, viewer) -> Dict[Any, List[Any]]:
    """
    Per location id, what this trip's visits there (``trip_visit_states``) that ``viewer`` may see
    cost, one total per currency (the ``cost_visible`` rule; every visit with no viewer), as web
    Trip Costs reads them.
    """
    from adventures.services.travelers import trip_visit_states
    from adventures.services.visit_access import visible_visit_ids

    states = trip_visit_states(collection, locations, viewer)
    visible = None if viewer is None else visible_visit_ids(viewer, [location.pk for location in locations])
    costs: Dict[Any, List[Any]] = {}
    for location in locations:
        counted = set(states[location.pk]['visit_ids'])
        totals: Dict[str, Any] = {}
        for visit in location.visits.all():
            if str(visit.pk) in counted and (visible is None or visit.pk in visible) and visit.cost is not None:
                currency = str(visit.cost.currency)
                totals[currency] = totals[currency] + visit.cost if currency in totals else visit.cost
        costs[location.pk] = list(totals.values())
    return costs


def cost_summary(collection: Collection, viewer=None, story: bool = False) -> List[Dict[str, Any]]:
    """
    What the trip costs: one entry per currency with its total and the share of each kind of
    item. A place counts what this trip's visits there cost, in each currency, else its price
    (decision Q26), the same sums as web Trip Costs for ``viewer``. A story carries no visits, so
    its places count their price. Empty when nothing has a price.
    """
    buckets: Dict[str, Dict[str, Any]] = {}

    def add(kind: str, price, currency=None) -> None:
        amount, currency = money_parts(price, currency)
        if amount is None:
            return
        bucket = buckets.setdefault(currency, {'currency': currency, 'total': Decimal(0), 'lines': {}})
        line = bucket['lines'].setdefault(kind, {'key': kind, 'label': COST_LABELS[kind], 'total': Decimal(0), 'count': 0})
        bucket['total'] += amount
        line['total'] += amount
        line['count'] += 1

    for lodging in collection.lodging_set.all():
        add('lodging', lodging.price, lodging.price_currency)
    for transport in collection.transportation_set.all():
        add('transportation', transport.price, transport.price_currency)
    locations = list(collection.locations.all())
    spent = {} if story else _trip_visit_costs(collection, locations, viewer)
    for location in locations:
        for cost in spent.get(location.pk) or [location.price]:
            add('location', cost)

    result = []
    for bucket in sorted(buckets.values(), key=lambda b: b['currency']):
        bucket['lines'] = [bucket['lines'][k] for k in COST_LABELS if k in bucket['lines']]
        result.append(bucket)
    return result
