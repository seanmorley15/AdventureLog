"""
Which visits a person sees, and which they may change.

A visit to a place you reach (you own it, or own or belong to a collection holding it) is shown to
you when:

- you travelled on it,
- it belongs to a trip you own or belong to (``travelers.trip_visits_q``): it was marked visited
  from that trip, or it has no trip and started on the trip's dates, or
- you own the place (the owner sees every visit to it).

Every other visit is left out entirely, never redacted: it is not listed, a direct read is a 404,
and its notes, photos, files and activities stay out of reach. A guest link counts its own
collection as its trip.

A public place also shows everyone who reads it the visits its owner went on (``public_visits_q``),
on top of what the rules above show them; nobody sees more than that because the place is public.
So a member of one trip holding it, or a guest link to it, does not see someone else's visit from
another trip there. A published story shows no visits, so its readers get none of their files
either (``access.file_permissions``), except the photos of the trip's own visits, which its places
show, and a visit photo chosen as the collection's cover.

An editor who is not the place owner may change a visit (dates, notes, travelers, photos, files,
activities) only when they can see at least one of its travelers (``can_change_visit``); otherwise
it is a 403 ``visit_not_editable``.

Someone who reaches a place only through trips adds or moves its visits within the dates of a trip
they can edit that holds it (``ensure_visit_in_trip_dates``); otherwise it is a 400
``visit_outside_trip``. A trip without dates sets no limit. The place owner may log any date,
except that a visit marked from a dated trip stays within that trip's dates, for everyone, and that
someone else is only added within the dates of a trip shared with them
(``ensure_travelers_share_trip_dates``).
"""
from django.db.models import Exists, F, OuterRef, Q

from adventures.services.travelers import TravelerError, _person_name, account_of
from adventures.services.visited import visit_start_day
from core.queries import in_any


def _trips(requester):
    """The collections ``requester`` (a user or a request, which may carry a guest link) owns or belongs to."""
    from adventures.access.audience import member_collections_q
    from adventures.models import Collection

    return Collection.objects.filter(member_collections_q(requester)).values('pk')


def _own_places(user):
    """
    The ids of the locations ``user`` owns. The rules here ask for them this way instead of through
    ``location__user``: that join makes Postgres read every location on the server.
    """
    from adventures.models import Location

    return Location.objects.filter(user=user).values('pk')


def reachable_q(requester):
    """``Q`` over visits to places ``requester`` owns or reaches through a collection. Subqueries, so no DISTINCT."""
    from adventures.models import Location

    holding = Location.collections.through.objects.filter(
        collection__in=_trips(requester)
    ).values('location_id')
    user = account_of(requester)
    return in_any(*([_own_places(user)] if user is not None else []), holding, field='location_id')


def visible_visits_q(requester):
    """
    ``Q`` over visits ``requester`` may see, wherever the place is (combine it with ``reachable_q``):
    their own travel, visits of their trips, and every visit to a place they own. Subqueries only.
    """
    from adventures.models import Collection, Visit

    trips = _trips(requester)
    # Same rule as ``travelers.trip_visits_q``: marked from one of their trips, or an older visit with
    # no trip that started (on its local date) within the dates of one of their trips holding the place.
    started_on = visit_start_day(OuterRef)
    on_trip_dates = Collection.objects.filter(
        pk__in=trips,
        locations=OuterRef('location_id'),
        start_date__isnull=False,
        end_date__isnull=False,
        start_date__lte=started_on,
        end_date__gte=started_on,
    )
    q = Q(collection__in=trips) | (Q(collection__isnull=True) & Exists(on_trip_dates))
    user = account_of(requester)
    if user is not None:
        user_field = Visit.travelers.field.m2m_reverse_name()
        travelled = Visit.travelers.through.objects.filter(**{user_field: user.pk}).values('visit_id')
        q |= Q(location_id__in=_own_places(user)) | Q(pk__in=travelled)
    return q


def readable_visits_q(requester):
    """
    Visits ``requester`` reads through ``/api/visits/`` and the media and activity endpoints. Public
    places are not in it: their visits are read only inside the place (``public_visits_q``).
    """
    return reachable_q(requester) & visible_visits_q(requester)


def public_visits_q(requester):
    """
    ``Q`` over the visits ``requester`` sees at public places on top of ``visible_visits_q``: the
    ones its owner went on (a visit with no travelers is the owner's) and, signed in, the ones they
    went on themself, whether or not they reach the place. Nothing when public things are hidden
    from them (``can_read_published``). Subqueries only.
    """
    from adventures.models import Location, Visit
    from core.visibility import can_read_published

    user = account_of(requester)
    if not can_read_published(user):
        return Q(pk__in=[])
    through = Visit.travelers.through
    visit_field = Visit.travelers.field.m2m_column_name()
    user_field = Visit.travelers.field.m2m_reverse_name()
    owner_went = Exists(
        through.objects.filter(**{visit_field: OuterRef('pk'), user_field: F('visit__location__user_id')})
    )
    nobody = ~Exists(through.objects.filter(**{visit_field: OuterRef('pk')}))
    q = Q(owner_went) | Q(nobody)
    if user is not None:
        q |= Q(pk__in=through.objects.filter(**{user_field: user.pk}).values(visit_field))
    return Exists(Location.objects.filter(pk=OuterRef('location_id'), is_public=True)) & q


def shown_visits_q(requester):
    """``Q`` over the visits ``requester`` sees at a place they read: ``visible_visits_q`` and ``public_visits_q``."""
    return visible_visits_q(requester) | public_visits_q(requester)


def readable_activities_q(requester):
    """
    ``Q`` over activities ``requester`` may read: those on a visit they read (``readable_visits_q``,
    or at a public place ``public_visits_q``), and day and Ideas activities of a collection they
    own, belong to or hold a guest link to. Subqueries, so no DISTINCT.
    """
    from adventures.models import Visit

    trips = _trips(requester)
    readable = readable_visits_q(requester) | public_visits_q(requester)
    on_visit = Q(visit__in=Visit.objects.filter(readable).values('pk'))
    on_plan = Q(visit__isnull=True) & (Q(day__collection__in=trips) | Q(collection__in=trips))
    return on_visit | on_plan


def visit_visible(requester, visit):
    """Whether ``requester`` may see this visit (``visible_visits_q``). The owner and travelers cost no query."""
    from adventures.models import Visit

    user = account_of(requester)
    if user is not None:
        if user.pk == visit.location.user_id or any(t.pk == user.pk for t in visit.travelers.all()):
            return True
    return Visit.objects.filter(visible_visits_q(requester), pk=visit.pk).exists()


def _guest_trip_id(requester):
    """
    The collection a request's guest link opens, or None. Read once per request: lists of visits
    ask for every row.
    """
    if not hasattr(requester, 'META'):
        return None
    cached = getattr(requester, '_visit_guest_trip_id', False)
    if cached is not False:
        return cached
    from adventures.access.audience import guest_link_for, guest_token_from_request

    token = guest_token_from_request(requester)
    link = guest_link_for(token) if token else None
    trip_id = link.collection_id if link is not None else None
    try:
        requester._visit_guest_trip_id = trip_id
    except AttributeError:
        pass
    return trip_id


def visit_trip_for(requester, visit):
    """
    The trip ``visit`` was marked visited from (``Visit.collection``), when ``requester`` may know it:
    the trip still holds the location, and they own it, belong to it, or hold a guest link to it.
    Otherwise None, so the trip is neither named nor linked to anyone else (a reader of a public
    location, its owner after leaving the trip). Reads the location's loaded
    ``collections__shared_with``, so a list costs no queries per visit.
    """
    if not visit.collection_id:
        return None
    trip = next((c for c in visit.location.collections.all() if c.pk == visit.collection_id), None)
    if trip is None:
        return None
    return trip if _knows(requester, trip, account_of(requester)) else None


def known_collection_ids(requester, location):
    """
    The ids of the collections holding ``location`` that ``requester`` may know about: the ones they
    own or belong to, the one their guest link opens, and public ones. An unlisted trip opens by its
    id, so no one else is told it holds the place. Reads the loaded ``collections__shared_with``.
    """
    user = account_of(requester)
    return [c.pk for c in location.collections.all() if c.is_public or _knows(requester, c, user)]


def _knows(requester, collection, user):
    """Whether ``user`` (``requester``'s account) owns or belongs to ``collection``, or the request's guest link opens it."""
    if user is not None and (collection.user_id == user.pk or any(m.pk == user.pk for m in collection.shared_with.all())):
        return True
    return _guest_trip_id(requester) == collection.pk


def visit_shown_publicly(requester, visit):
    """Whether ``visit``'s place is public and shows it to ``requester`` (``public_visits_q``)."""
    from adventures.models import Visit

    if not visit.location.is_public:
        return False
    return Visit.objects.filter(public_visits_q(requester), pk=visit.pk).exists()


def shown_visit_ids(requester, location_ids):
    """The ids of the visits to ``location_ids`` that ``requester`` sees there (``shown_visits_q``), in one query."""
    from adventures.models import Visit

    return set(
        Visit.objects.filter(shown_visits_q(requester), location_id__in=list(location_ids))
        .values_list('pk', flat=True)
    )


def visible_visit_ids(requester, location_ids):
    """The ids of the visits to ``location_ids`` that ``requester`` may see, in one query."""
    from adventures.models import Visit

    return set(
        Visit.objects.filter(visible_visits_q(requester), location_id__in=list(location_ids))
        .values_list('pk', flat=True)
    )


def can_change_visit(requester, visit):
    """
    Whether ``requester`` may change the visit: the place owner always; anyone else only when at
    least one of its travelers is someone they can see (themself, the place owner, or the owner or a
    member of a collection holding the place that they own or belong to; a guest link's collection
    for a guest link).
    """
    from adventures.models import Collection

    user = account_of(requester)
    if user is not None and user.pk == visit.location.user_id:
        return True
    people = {t.pk for t in visit.travelers.all()}
    if user is not None and user.pk in people:
        return True
    seen = {visit.location.user_id}
    for collection in Collection.objects.filter(pk__in=_trips(requester), locations=visit.location_id).prefetch_related(
        'shared_with'
    ):
        seen.add(collection.user_id)
        seen.update(m.pk for m in collection.shared_with.all())
    return bool(people & seen)


def ensure_can_change_visit(requester, visit):
    """``can_change_visit``, or a 403 ``visit_not_editable``."""
    if not can_change_visit(requester, visit):
        raise TravelerError(
            'You cannot change a visit none of whose travelers you share a trip with.',
            code='visit_not_editable', status=403,
        )


def trip_date_ranges(requester, location):
    """
    The ``(start, end)`` date ranges a visit to ``location`` by ``requester`` must fall in, or None
    when any date will do: they own the place, or a trip they can edit that holds it has no dates.
    """
    from adventures.access.audience import can_edit
    from adventures.models import Collection

    user = account_of(requester)
    if user is not None and user.pk == location.user_id:
        return None
    editable = [c for c in Collection.objects.filter(locations=location.pk) if can_edit(requester, c)]
    if not editable or any(c.start_date is None or c.end_date is None for c in editable):
        # With no trip to edit they cannot write at all; that is answered elsewhere.
        return None
    return [(c.start_date, c.end_date) for c in editable]


def ensure_can_move_trip_visit(requester, visit):
    """
    A 403 ``visit_not_editable`` when ``visit`` belongs to a trip ``requester`` cannot edit: moving a
    trip's visit moves its stop, which is the trip's to change.
    """
    from adventures.access.audience import can_edit

    trip = visit.collection
    if trip is not None and not can_edit(requester, trip):
        raise TravelerError(
            f'Only people who can edit {trip.name} can change the dates of its visits.',
            code='visit_not_editable', status=403,
        )


def ensure_visit_in_trip_dates(requester, location, start, end, timezone=None, collection=None):
    """
    A 400 ``visit_outside_trip`` unless the visit's dates fit in one trip (``trip_date_ranges``). A
    visit that belongs to a dated trip (``collection``) must fit that trip, whoever changes it, the
    place owner included: a visit from another time is a separate visit outside the trip.
    """
    from adventures.services.day_plan.dates import visit_local_dates

    if start is None:
        return
    in_trip = collection is not None and collection.start_date and collection.end_date
    if in_trip:
        ranges = [(collection.start_date, collection.end_date)]
    else:
        ranges = trip_date_ranges(requester, location)
    if ranges is None:
        return
    first, last = visit_local_dates(start, end, timezone)
    if any(trip_start <= first and last <= trip_end for trip_start, trip_end in ranges):
        return
    if in_trip:
        message = f"A visit on {collection.name} stays within the trip's dates."
    else:
        message = (
            "A visit to someone else's location must fall within the dates of your trip. "
            'Ask the owner to log other visits.'
        )
    raise TravelerError(message, code='visit_outside_trip', status=400)


def ensure_travelers_share_trip_dates(actor, visit, people):
    """
    A 400 ``visit_outside_trip`` unless, for each of ``people`` other than ``actor``, the visit's
    dates fit in one collection holding the place that both of them are on. A collection without
    dates sets no limit. Someone they share none with is left alone: whether they may be named is
    ``travelers.candidates``' to say, and one who left the trip stays on the visits they were on.
    """
    from adventures.models import Collection
    from adventures.services.day_plan.dates import visit_local_dates

    me = account_of(actor)
    others = [person for person in people if me is not None and person.pk != me.pk]
    if not others or visit.start_date is None:
        return
    first, last = visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
    trips = [
        (trip, {trip.user_id, *(member.pk for member in trip.shared_with.all())})
        for trip in Collection.objects.filter(locations=visit.location_id).order_by('start_date')
        .prefetch_related('shared_with')
    ]
    for person in others:
        shared = [trip for trip, members in trips if {me.pk, person.pk} <= members]
        if not shared or any(
            trip.start_date is None or trip.end_date is None or (trip.start_date <= first and last <= trip.end_date)
            for trip in shared
        ):
            continue
        dates = '; '.join(f'{trip.start_date:%b %-d, %Y} – {trip.end_date:%b %-d, %Y}' for trip in shared)
        raise TravelerError(
            f'{_person_name(person)} can only be on visits within the dates of a trip you share: {dates}.',
            code='visit_outside_trip', status=400,
        )
