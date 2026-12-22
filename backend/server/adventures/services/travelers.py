"""
Who travelled on a visit.

Every visit lists at least one traveler: a new visit without any gets the
location's owner, and the last traveler leaving deletes the visit.

Refusals are ``TravelerError``s with a stable ``code`` (see API.md); this module does not import DRF.
"""
import logging

from adventures.services import notifications
from adventures.services.visited import mark_regions_for_travelers, visited_by, where_ive_been_q  # noqa: F401
from core.errors import ServiceError

logger = logging.getLogger(__name__)


class TravelerError(ServiceError):
    """A traveler change that cannot be made. ``code`` says why, ``status`` is the HTTP status."""


# Someone who may not be named, and a uuid that names nobody, get the same answer, so a uuid's
# existence cannot be learned from it.
NOT_ALLOWED = 'Travelers must be the owner or members of the location.'
NOT_IN_TRIP = 'Everyone must be the owner or a member of this collection.'


def not_allowed(message=NOT_ALLOWED):
    return TravelerError(message, code='traveler_not_allowed')


def users_for_uuids(uuids, message=NOT_ALLOWED):
    """The users ``uuids`` name, ignoring repeats. A uuid that names nobody is ``traveler_not_allowed``."""
    from django.contrib.auth import get_user_model

    wanted = set(uuids)
    users = list(get_user_model().objects.filter(uuid__in=wanted))
    if len(users) != len(wanted):
        raise not_allowed(message)
    return users


def _locked(visit, missing_ok=False):
    """
    The visit row, locked until the surrounding transaction ends, so two people leaving or joining at
    once see each other. Re-read, so a stale instance does not decide. Only the visit row is locked
    (``of=('self',)``), never its location: saving a location locks it first and then its visits, so
    locking both here would invert that order. Gone already: ``not_found``, or None with ``missing_ok``.
    """
    from adventures.models import Visit

    locked = (
        Visit.objects.select_for_update(of=('self',)).select_related('location').filter(pk=visit.pk).first()
    )
    if locked is None and not missing_ok:
        raise TravelerError('This visit no longer exists.', code='not_found', status=404)
    return locked


def ensure_default_traveler(visit):
    """Add the location owner as a traveler when the visit has none."""
    if not visit.travelers.exists():
        visit.travelers.add(visit.location.user_id)


def tell_owner_of_guest_visit(visit, actor, collection=None):
    """
    A guest link (an ``actor`` with no account) that names nobody leaves a new visit with its owner
    default. The location owner is told they were put on it, as if the link had named them. A
    signed-in actor names themselves, so nothing is sent for them.
    """
    if actor is None or getattr(getattr(actor, 'user', actor), 'is_authenticated', False):
        return
    notifications.travelers_added(visit, [visit.location.user], actor, collection)


def perspective_user(request, location):
    """
    The person whose visited status to show for a location.

    The requester when they own the location, belong to a collection holding
    it, or travelled on one of its visits. Everyone else sees the owner's.
    """
    user = getattr(request, 'user', None)
    if user is None or not getattr(user, 'is_authenticated', False):
        return location.user
    if user.pk == location.user_id:
        return user
    # Read from the loaded collections and their members, so a list of rows does not query per row.
    if any(
        collection.user_id == user.pk or any(m.pk == user.pk for m in collection.shared_with.all())
        for collection in location.collections.all()
    ):
        return user
    if any(t.pk == user.pk for visit in location.visits.all() for t in visit.travelers.all()):
        return user
    return location.user


def account_of(requester):
    """The account behind a request or a user, or None (signed out, or a guest link)."""
    user = getattr(requester, 'user', requester)
    return user if user is not None and getattr(user, 'is_authenticated', False) else None



def marked_by(visit, user):
    """Whether ``user`` (an account, or None) marked ``visit`` (``Visit.created_by``)."""
    return user is not None and visit.created_by_id is not None and visit.created_by_id == user.pk


def in_undo_window(visit):
    """Whether ``visit`` was marked recently enough for its marker to undo it (``MARK_VISITED_UNDO_SECONDS``)."""
    from datetime import timedelta

    from django.utils import timezone

    if visit.created_at is None:
        return False
    return timezone.now() - visit.created_at <= timedelta(seconds=notifications.MARK_VISITED_UNDO_SECONDS)


def candidates(location, requester=None, collection=None):
    """
    People who can be named as travelers on a visit to ``location``, as ``requester`` sees it.

    The location's owner always. With ``collection`` (logging from a trip): that trip's owner and
    members. Otherwise the owner and members of the collections holding the location that the
    requester owns or belongs to, the location's owner included: a trip they left that still holds
    their place is not theirs to name people from. Without a ``requester`` (internal callers), every
    collection holding it. So nobody is offered, or can name, someone they share no trip with.
    """
    from django.contrib.auth import get_user_model
    from django.db.models import Q

    from adventures.models import Collection

    people = Q(pk=location.user_id)
    if collection is not None:
        people |= Q(pk=collection.user_id) | Q(shared_with=collection)
    else:
        holding = Collection.objects.filter(locations=location)
        if requester is not None:
            user = account_of(requester)
            if user is None:
                holding = holding.none()
            else:
                holding = holding.filter(Q(user=user) | Q(shared_with=user))
        holding = holding.values('pk')
        people |= Q(shared_with__in=holding) | Q(collection__in=holding)
    return get_user_model().objects.filter(people).distinct().order_by('username')


def visible_travelers(request, visit):
    """
    The travelers on ``visit`` this request may see, or None when it may see none at all.

    None for anyone signed out and for a guest link (judged by the account, never the link), and
    for someone who neither owns the location, belongs to a collection holding it, nor travelled
    on the visit. Everyone else, the location's owner included, sees the owner, themself, and
    the people they share a collection holding the location with; the rest are left out, so a
    name never reaches someone who shares no trip with that person (an owner who left a trip
    their place is still in no longer sees that trip's people).

    Reads the loaded ``travelers`` and ``location.collections`` (with ``shared_with``), so a list
    of rows does not query per row.
    """
    user = account_of(request)
    if user is None:
        return None
    location = visit.location
    people = list(visit.travelers.all())
    mine = [
        collection for collection in location.collections.all()
        if collection.user_id == user.pk or any(m.pk == user.pk for m in collection.shared_with.all())
    ]
    if user.pk != location.user_id and not mine and not any(t.pk == user.pk for t in people):
        return None
    seen = {location.user_id, user.pk}
    for collection in mine:
        seen.add(collection.user_id)
        seen.update(m.pk for m in collection.shared_with.all())
    return [t for t in people if t.pk in seen]


def can_see_travelers(request, visit):
    """Whether this request may see any of the visit's travelers (see ``visible_travelers``)."""
    return visible_travelers(request, visit) is not None


def set_travelers(visit, users, actor, fresh=False, collection=None):
    """
    Make ``users`` the visit's travelers.

    Everyone newly added who is not ``actor`` is told (see ``services/notifications``). ``fresh``
    says the visit was just created, so the owner default it starts with does not count as
    someone already there.

    Everyone added must be a candidate for ``actor`` (``candidates``; within ``collection`` when
    logging from a trip), or ``traveler_not_allowed``. Travelers who are not candidates for them
    (they left the trip, or are on another trip ``actor`` is not on) stay on the visit untouched:
    only they can remove themselves.
    Anyone may add people, but only the location owner and whoever marked the visit (``created_by``)
    take someone else off (they are told, ``visit_traveler_removed``); everyone else may only take
    themselves off, and dropping another traveler is a 403 ``traveler_removal_not_allowed``. The
    owner default on a ``fresh`` visit is not anyone's to keep.
    A visit always keeps at least one traveler: a result with nobody is ``traveler_required``.
    """
    wanted = {user.pk: user for user in users}
    existing = {user.pk: user for user in visit.travelers.all()}
    allowed = set(candidates(visit.location, actor, collection).values_list('pk', flat=True))
    if any(pk not in allowed and pk not in existing for pk in wanted):
        raise not_allowed()
    keep = {pk: user for pk, user in existing.items() if pk not in allowed}
    final = [*wanted.values(), *keep.values()]
    if not final:
        raise TravelerError('A visit needs at least one traveler.', code='traveler_required')
    me = account_of(actor)
    removed = [] if fresh else [user for pk, user in existing.items() if pk in allowed and pk not in wanted]
    owner = me is not None and me.pk == visit.location.user_id
    if not (owner or marked_by(visit, me)) and any(me is None or user.pk != me.pk for user in removed):
        raise TravelerError(
            'Only the location owner or whoever marked the visit can take someone else off it; you can take '
            'yourself off.',
            code='traveler_removal_not_allowed', status=403,
        )
    already = set() if fresh else set(existing)
    added = [u for pk, u in wanted.items() if pk not in already]
    visit.travelers.set(final)
    mark_regions_for_travelers(visit.location)
    notifications.travelers_added(visit, added, actor, collection)
    notifications.travelers_removed(visit, [u for u in removed if me is None or u.pk != me.pk], actor, collection)


def add_travelers(visit, users, actor=None, collection=None):
    """
    Add ``users`` to the visit's travelers, keeping the ones already there. Each must be a candidate
    for ``actor`` (within ``collection`` when given).
    Those who were not there and are not ``actor`` are told; without an ``actor`` nobody is.
    Locks the visit first; one deleted meanwhile is ``not_found``.
    """
    from django.db import transaction

    wanted = {user.pk: user for user in users}
    allowed = set(candidates(visit.location, actor, collection).values_list('pk', flat=True))
    if any(pk not in allowed for pk in wanted):
        raise not_allowed()
    if wanted:
        with transaction.atomic():
            _add_locked(_locked(visit), wanted, actor, collection)


def _add_locked(visit, wanted, actor=None, collection=None):
    """``add_travelers`` (``wanted``: pk to user, already allowed) on a visit row this transaction has locked."""
    if wanted:
        already = set(visit.travelers.filter(pk__in=wanted).values_list('pk', flat=True))
        added = [u for pk, u in wanted.items() if pk not in already]
        visit.travelers.add(*wanted.values())
        mark_regions_for_travelers(visit.location)
        notifications.travelers_added(visit, added, actor, collection)


def join(visit, user):
    """
    Add the user as a traveler. Only people who reach the location (its owner, or the owner or a
    member of a collection holding it) may join (403 ``permission_denied``).
    """
    from django.db import transaction

    if not candidates(visit.location, user).filter(pk=user.pk).exists():
        raise TravelerError('You cannot join this visit.', code='permission_denied', status=403)
    with transaction.atomic():
        visit = _locked(visit)
        visit.travelers.add(user)
        mark_regions_for_travelers(visit.location)


def leave(visit, user):
    """
    Remove the user as a traveler. Deletes the visit and returns True when nobody is left.
    Someone who was not a traveler changes nothing.
    """
    from django.db import transaction

    with transaction.atomic():
        return _leave_locked(_locked(visit), user)


def _leave_locked(visit, user):
    """``leave`` on a visit row this transaction has already locked."""
    if not visit.travelers.filter(pk=user.pk).exists():
        return False
    visit.travelers.remove(user)
    if visit.travelers.exists():
        return False
    visit.delete()
    return True


def remove_or_delete(visit, user, for_everyone=False):
    """
    Delete a visit on behalf of ``user``. Returns ``'deleted'`` or ``'detached'``.

    - A traveler is taken off the visit, and the visit goes with them when they were the last
      traveler (``'deleted'``), else it stays for the others (``'detached'``). Activities and
      photos stay with a visit that is only detached from.
    - ``for_everyone``: the location's owner deletes it for everyone. Anyone else gets a 403
      ``permission_denied`` (whoever marked it undoes it with ``day_plan.undo_mark`` instead).
    - The location's owner who is not on it deletes a visit nobody travelled on; one that others
      travelled on is a 409 ``visit_has_travelers`` (use ``for_everyone``).
    - Anyone else who is not on it gets a 403 ``not_a_traveler``: a visit others travelled on is
      theirs to keep.
    """
    from django.db import transaction

    with transaction.atomic():
        return _remove_or_delete_locked(_locked(visit), user, for_everyone)


def _remove_or_delete_locked(visit, user, for_everyone=False):
    """``remove_or_delete`` on a visit row this transaction has already locked."""
    is_owner = user.pk == visit.location.user_id
    if for_everyone:
        if not is_owner:
            raise TravelerError(
                'Only the location owner can delete a visit for everyone.', code='permission_denied', status=403
            )
        visit.delete()
        return 'deleted'
    if visit.travelers.filter(pk=user.pk).exists():
        return 'deleted' if _leave_locked(visit, user) else 'detached'
    if is_owner and not visit.travelers.exists():
        # A visit nobody travelled on (left over from before this rule) is the owner's to clear.
        visit.delete()
        return 'deleted'
    if is_owner:
        raise TravelerError(
            'Other people travelled on this visit. Delete it for everyone (for_everyone=1) to remove it.',
            code='visit_has_travelers', status=409,
        )
    raise TravelerError(
        'Only the location owner or someone who travelled can remove this visit.',
        code='not_a_traveler', status=403,
    )


def detach_if_traveler(visit, user):
    """
    ``remove_or_delete`` for someone who may not be on the visit, where that is no reason to refuse
    (removing a stop, saving a location's visit list, and the internal paths that take someone off
    visits they read earlier: copies, leaving, account deletion). A visit they are not on (any more)
    is left as it is (``'kept'``), and one already deleted counts as done (``'deleted'``). The
    location's owner still clears a visit nobody travelled on. Locks the row once.
    """
    from django.db import transaction

    with transaction.atomic():
        visit = _locked(visit, missing_ok=True)
        if visit is None:
            return 'deleted'
        on_it = visit.travelers.filter(pk=user.pk).exists()
        if on_it or (user.pk == visit.location.user_id and not visit.travelers.exists()):
            return _remove_or_delete_locked(visit, user)
        return 'kept'


def trip_visits_q(collection):
    """
    ``Q`` over the visits that belong to a trip, to locations still in it: the ones marked visited
    from it (``Visit.collection``), plus, when the trip has dates, older visits with no trip that
    started on those days (inclusive, by the visit's local date, ``visited.visit_start_day``). A
    visit another trip marked stays that trip's, and an undated trip owns only what was marked from
    it. The plan changing (a stop removed or moved) changes none of this; taking the location out
    of the trip does. ``visit_access.visible_visits_q`` applies the same date rule.
    """
    from django.db.models import Q
    from django.db.models.lookups import GreaterThanOrEqual, LessThanOrEqual

    from adventures.services.visited import visit_start_day

    belongs = Q(collection=collection)
    if collection.start_date and collection.end_date:
        day = visit_start_day()
        belongs |= (
            Q(collection__isnull=True)
            & Q(GreaterThanOrEqual(day, collection.start_date))
            & Q(LessThanOrEqual(day, collection.end_date))
        )
    return Q(location__collections=collection) & belongs


def trip_visits(collection):
    """The visits that belong to a trip (``trip_visits_q``)."""
    from adventures.models import Visit

    return Visit.objects.filter(trip_visits_q(collection)).distinct()


def _person_name(user):
    return (user.get_full_name() or '').strip() or user.username


def trip_visit_states(collection, locations, request):
    """
    Per location of the trip (loaded with ``visits__travelers`` and ``collections__shared_with``),
    ``{'you': bool, 'others': [{'uuid', 'name'}], 'dates': ['YYYY-MM-DD'], 'visit_ids': [...]}``:
    whether a visit of the trip (``trip_visits_q``) counts for the requester (``counts_for``), the
    other people it counts for whom they may see (``visible_travelers``), and the first local date
    and the id of every visit of the trip that counts for anyone (it has started and someone was on
    it). One query, whatever the number of locations.
    """
    from adventures.models import Visit
    from adventures.services.day_plan.dates import visit_local_dates
    from adventures.services.visited import counts_for, has_started

    locations = list(locations)
    ids = set(
        Visit.objects.filter(trip_visits_q(collection), location_id__in=[loc.pk for loc in locations])
        .values_list('pk', flat=True)
    )
    user = account_of(request)
    states = {}
    for location in locations:
        you, others, dates, visit_ids = False, {}, set(), []
        for visit in location.visits.all():
            if visit.pk not in ids or not has_started(visit):
                continue
            people = list(visit.travelers.all())
            if not people:
                continue
            dates.add(visit_local_dates(visit.start_date, visit.end_date, visit.timezone)[0].isoformat())
            visit_ids.append(str(visit.pk))
            you = you or (user is not None and counts_for(visit, user))
            for person in visible_travelers(request, visit) or []:
                if user is None or person.pk != user.pk:
                    others[person.pk] = {'uuid': str(person.uuid), 'name': _person_name(person)}
        states[location.pk] = {
            'you': you,
            'others': sorted(others.values(), key=lambda p: (p['name'].lower(), p['uuid'])),
            'dates': sorted(dates),
            'visit_ids': sorted(visit_ids),
        }
    return states


def trip_visit_of(collection, location_ids, request):
    """
    ``trip_visit_states`` for a few locations of ``collection``, read fresh after a change to their
    visits, keyed by the location id as a string; ``{}`` unless ``collection`` is a trip.
    """
    from adventures.models import Location

    if collection is None or collection.type != 'trip':
        return {}
    locations = Location.objects.filter(pk__in=location_ids).prefetch_related(
        'visits__travelers', 'collections__shared_with'
    )
    return {str(pk): state for pk, state in trip_visit_states(collection, locations, request).items()}


def _trip_gains(collection, users, visit_ids=None):
    """
    The visits of the trip (``trip_visits``, or only those of them in ``visit_ids``) that would gain
    someone in ``users``, the ``{'visits': n, 'locations': n}`` count of them, and every visit of the
    trip. Each of ``users`` must be the owner or a member of the trip, or ``traveler_not_allowed``
    is raised; an id in ``visit_ids`` that is not one of the trip's visits is ``visit_not_in_trip``.
    """
    wanted = {user.pk for user in users}
    allowed = {collection.user_id, *collection.shared_with.values_list('pk', flat=True)}
    if any(pk not in allowed for pk in wanted):
        raise not_allowed(NOT_IN_TRIP)

    every = list(
        trip_visits(collection).select_related('location').prefetch_related('travelers')
        .order_by('start_date', 'location__name', 'pk')
    )
    visits = every
    if visit_ids is not None:
        chosen = set(visit_ids)
        if not chosen <= {v.pk for v in every}:
            raise TravelerError('Choose visits of this trip.', code='visit_not_in_trip')
        visits = [v for v in every if v.pk in chosen]
    gaining = [v for v in visits if not wanted <= {t.pk for t in v.travelers.all()}]
    return gaining, {'visits': len(gaining), 'locations': len({v.location_id for v in gaining})}, every


def add_to_trip_preview(collection, users, visit_ids=None):
    """
    What ``add_to_trip`` would do, changing nothing: ``{'visits': n, 'locations': n, 'candidates': [...]}``.
    ``candidates`` is every visit of the trip, ``{id, location_id, location_name, start_date,
    end_date, already_on}`` (dates in the visit's own time zone; ``already_on``: everyone in
    ``users`` is on it), whatever ``visit_ids`` chooses, so a client can offer them as a checklist.
    """
    from adventures.services.day_plan.dates import visit_local_dates

    _, counts, every = _trip_gains(collection, users, visit_ids)
    wanted = {user.pk for user in users}

    def candidate(visit):
        first, last = (
            value.isoformat() if value else None
            for value in visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
        )
        return {
            'id': str(visit.pk),
            'location_id': str(visit.location_id),
            'location_name': visit.location.name,
            'start_date': first,
            'end_date': last,
            'already_on': wanted <= {t.pk for t in visit.travelers.all()},
        }

    counts['candidates'] = [candidate(visit) for visit in every]
    return counts


def add_to_trip(collection, users, actor=None, visit_ids=None):
    """
    Add ``users`` to the trip's visits (see ``trip_visits``), or only to those of them in
    ``visit_ids``. Each person must be the owner or a member of the trip, or ``traveler_not_allowed``
    is raised, and each id one of the trip's visits, or ``visit_not_in_trip``; either way nothing
    changes.

    Returns ``{'visits': n, 'locations': n}``: the visits that gained someone and their distinct
    locations. A visit that already has all of them counts for nothing. A ``CollectionActivity``
    is recorded when anything changed. It holds counts only (``people``, ``visits``,
    ``locations``), never names: editor guest links read the feed.
    """
    from django.db import transaction

    from adventures.models import Visit

    gaining, result, _ = _trip_gains(collection, users, visit_ids)
    if not gaining:
        return result
    wanted = {user.pk: user for user in users}
    with transaction.atomic(), notifications.batch(actor, collection):
        # Lock them all first, in pk order, so two of these at once cannot deadlock; a visit deleted
        # since it was read is skipped, and one that already has everyone counts for nothing.
        locked = list(
            Visit.objects.select_for_update(of=('self',)).filter(pk__in=[v.pk for v in gaining])
            .select_related('location').prefetch_related('travelers').order_by('pk')
        )
        locked = [v for v in locked if not set(wanted) <= {t.pk for t in v.travelers.all()}]
        result = {'visits': len(locked), 'locations': len({v.location_id for v in locked})}
        if not locked:
            return result
        for visit in locked:
            _add_locked(visit, wanted, actor, collection)
        if actor is not None:
            from adventures.models import CollectionActivity
            from adventures.services.activity_log import record_activity

            record_activity(
                collection, actor, CollectionActivity.Verb.TRAVELERS_ADDED,
                people=len(wanted), **result,
            )
    return result


def _own_visit_copy(visit, location, user, take_uploads=False):
    """
    A copy of ``visit`` at ``location`` with ``user`` as its only traveler: its dates, timezone, notes,
    rating and cost, and what ``user`` added to it (``copy_visit_uploads``; with ``take_uploads`` that
    is then removed from ``visit``, ``remove_own_uploads``). ``visit`` keeps its travelers.
    """
    from adventures.models import Visit
    from adventures.services.locations import copy as copying

    own = Visit.objects.create(
        location=location, start_date=visit.start_date, end_date=visit.end_date,
        timezone=visit.timezone, notes=visit.notes, rating=visit.rating, cost=visit.cost,
    )
    own.travelers.set([user])
    copying.copy_visit_uploads(visit, own, user)
    if take_uploads:
        copying.remove_own_uploads(visit, user)
    return own


def take_my_visits(original, user, collection=None, take_uploads=False):
    """
    Give ``user`` their own copy of a location they travelled to but don't own.

    The copy keeps the original's name and gets a copy of each visit they travelled on (dates,
    timezone, notes, rating and cost), with them as its only traveler; one they had yet to confirm still waits. They are then removed from the original
    visits (see ``detach_if_traveler``), so nothing is counted twice. The photos, attachments and
    activities they added to those visits are copied too (``copy_visit_uploads``), sharing the
    stored files, so deleting either side never removes the other's; other people's stay behind.
    The originals are left as they are, unless ``take_uploads``: then what they added is removed
    from the original visits once copied (``remove_own_uploads``), so it is only in their copy.
    With ``collection`` the copy goes in that collection, as ``copy_location`` does. The copy
    remembers ``original`` (``copied_from``), so it can be merged back when they rejoin
    (``services/rejoin.py``). All or nothing. The owner of the location gets
    ``location_already_yours``: it is already theirs. Someone on none of its visits gets
    ``no_visits_to_take``.
    """
    from django.db import transaction

    from adventures.models import Visit
    from adventures.services.locations import copy as copying

    if original.user_id == user.pk:
        raise TravelerError('This location is already yours.', code='location_already_yours')
    with transaction.atomic():
        # Lock their visits (pk order, the visit rows only) and read them again once locked, so two
        # copies taken at once cannot both find them: the second sees them already taken off.
        list(
            Visit.objects.select_for_update(of=('self',)).filter(location=original, travelers=user)
            .order_by('pk').values_list('pk', flat=True)
        )
        mine = list(original.visits.filter(travelers=user).order_by('start_date', 'created_at'))
        if not mine:
            raise TravelerError('You are not a traveler on any visit to this location.', code='no_visits_to_take')
        copy = copying.copy_location(original, user, collection=collection, name=original.name, copied_from=original)
        for visit in mine:
            _own_visit_copy(visit, copy, user, take_uploads)
        for visit in mine:
            # Read before the copy was made: someone may have taken them off meanwhile.
            detach_if_traveler(visit, user)
        mark_regions_for_travelers(copy)
    return copy


def places_lost(collections, user):
    """
    Locations in ``collections`` that ``user`` travelled to and would no longer reach without all
    of them: not their own, and in no other collection they own or belong to. The same rule as
    ``lost_access_users``, from the person's side.
    """
    from django.db.models import Exists, OuterRef, Q

    from adventures.models import Collection, Location

    ids = [c.pk for c in collections]
    reachable = (
        Collection.objects.filter(locations=OuterRef('pk')).exclude(pk__in=ids)
        .filter(Q(user=user) | Q(shared_with=user))
    )
    return (
        Location.objects.filter(collections__in=ids, visits__travelers=user)
        .exclude(user=user).exclude(Exists(reachable)).distinct()
    )


def member_locations(collection, user):
    """
    Locations in the collection that ``user`` doesn't own, travelled to and reaches through no other
    collection: what leaving takes from them (``lost_access_users`` with the collection ignored).
    """
    return places_lost([collection], user)


def someone_else_on(user):
    """An ``Exists`` over the visit (``OuterRef('pk')``) having a traveler who is not ``user``."""
    from django.db.models import Exists, OuterRef

    from adventures.models import Visit

    user_field = Visit.travelers.field.m2m_reverse_name()
    return Exists(Visit.travelers.through.objects.filter(visit=OuterRef('pk')).exclude(**{user_field: user.pk}))


def handed_over_visits(collection, user):
    """
    The visits that go with the collection's copies when ``user`` stops being a member of it
    (``hand_over_locations``): visits at the locations ``user`` owns in it that belong to it
    (``Visit.collection``), or that have no trip and nobody on them but the collection's owner, its
    members and ``user``. A visit another trip marked, or one with no trip that someone from outside
    it was on, stays with the original, as does every visit when the location is in no such list.
    """
    from django.db.models import Exists, OuterRef, Q

    from adventures.models import Visit

    user_field = Visit.travelers.field.m2m_reverse_name()
    people = [collection.user_id, user.pk, *collection.shared_with.values_list('pk', flat=True)]
    outsider = Visit.travelers.through.objects.filter(visit=OuterRef('pk')).exclude(**{f'{user_field}__in': people})
    return Visit.objects.filter(location__user=user, location__collections=collection).filter(
        Q(collection=collection) | (Q(collection__isnull=True) & ~Exists(outsider))
    )


def _delete_others_uploads(visit, user):
    """
    Delete what anyone but ``user`` added to ``visit``: photos, attachments and activities (their
    photos go with them), and other people's photos of ``user``'s activities. Row by row, so each
    stored file goes only when no row still uses it (``adventures.signals``).
    """
    from django.contrib.contenttypes.models import ContentType

    from adventures.models import Activity, ContentAttachment, ContentImage, Visit

    activity_type = ContentType.objects.get_for_model(Activity)
    visit_type = ContentType.objects.get_for_model(Visit)
    ContentImage.objects.filter(
        content_type=activity_type, object_id__in=Activity.objects.filter(visit=visit, user=user).values('pk')
    ).exclude(user=user).delete()
    Activity.objects.filter(visit=visit).exclude(user=user).delete()
    ContentImage.objects.filter(content_type=visit_type, object_id=visit.pk).exclude(user=user).delete()
    ContentAttachment.objects.filter(content_type=visit_type, object_id=visit.pk).exclude(user=user).delete()


def hand_over_locations(collection, user, take_uploads=False):
    """
    Q33: when ``user`` stops being a member of ``collection`` (leaving, removed, or already gone, see
    ``fix_former_member_locations``), the collection gets its own copy of each location ``user`` owns
    in it, owned by its owner (``copy_location``), so nothing in it belongs to someone outside it.
    ``user`` keeps each original untouched, only unlinked from this collection.

    The copy takes the original's place here: this collection's day-plan entries point at it, and of
    the ``handed_over_visits``, those others were on move to it. One ``user`` shared with others is
    split: the others keep it, on the copy, and ``user`` gets their own on the original
    (``_own_visit_copy``, with ``take_uploads`` as ``take_my_visits`` has it). One only ``user`` was on
    stays on the original, no longer this collection's, and what others added to it is deleted (the
    leave and remove previews count it). A cover chosen from the original's photos becomes the
    copy's, and the location's attachments and trails that others added move to the copy (the
    leaver's stay on the original). Anyone left on the original's other visits who reached it only
    through this collection, or on a moved visit without reaching the copy, gets their own copy
    (``release_lost_access``), as unlinking does. Locks the visits at those
    locations first (``_lock_visits``). Returns how many locations were copied.
    """
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction

    from adventures.models import Collection, CollectionItineraryItem, ContentAttachment, Location, Trail, Visit
    from adventures.services.locations import copy as copying

    with transaction.atomic():
        originals = list(Location.objects.filter(collections=collection, user=user).order_by('name', 'pk'))
        if not originals:
            return 0
        _lock_visits(Visit.objects.filter(location__in=originals).values('pk'))
        location_type = ContentType.objects.get_for_model(Location)
        for original in originals:
            visits = list(
                handed_over_visits(collection, user).filter(location=original).prefetch_related('travelers')
                .order_by('pk')
            )
            copy = copying.copy_location(original, collection.user, collection=collection, name=original.name)
            moving, staying = [], []
            for visit in visits:
                on = {t.pk for t in visit.travelers.all()}
                if not on - {user.pk}:
                    staying.append(visit)
                    continue
                if user.pk in on:
                    _own_visit_copy(visit, original, user, take_uploads)
                    detach_if_traveler(visit, user)
                moving.append(visit.pk)
            # ``update`` skips ``resync_when_a_visit_moves``: safe, as the copy has the original's region
            # and city, and ``mark_regions_for_travelers(copy)`` runs below.
            Visit.objects.filter(pk__in=moving).update(location=copy)
            # Location-level files and trails other people added stay theirs, on the copy; the leaver's
            # stay on the original.
            ContentAttachment.objects.filter(content_type=location_type, object_id=original.pk).exclude(
                user=user
            ).update(object_id=copy.pk)
            Trail.objects.filter(location=original).exclude(user=user).update(location=copy)
            for visit in staying:
                _delete_others_uploads(visit, user)
            staying = [visit.pk for visit in staying]
            Visit.objects.filter(pk__in=staying, collection=collection).update(collection=None)

            items = CollectionItineraryItem.objects.filter(collection=collection)
            items.filter(logged_visit__in=staying).update(logged_visit=None)
            items.filter(content_type=location_type, object_id=original.pk).update(object_id=copy.pk)
            cover = original.images.filter(primary_for_collections=collection).exclude(image='').first()
            twin = copy.images.filter(image=cover.image.name).first() if cover and cover.image else None
            if twin is not None:
                Collection.objects.filter(pk=collection.pk).update(primary_image=twin)
            # Anyone left on the original's other visits who reached it only through here gets their
            # own copy, as unlinking does.
            release_lost_access(original, ignoring=[collection])
            # Someone on a moved visit who reaches the copy through no collection (the leaver named
            # them from another trip of theirs) gets their own copy too.
            release_lost_access(copy)
            original.collections.remove(collection)
            mark_regions_for_travelers(copy)
        return len(originals)


def fix_former_member_locations():
    """
    The one-time fix for collections that already hold a location owned by someone who is neither
    their owner nor a member (they left before ``hand_over_locations``): the same move, as if they
    were leaving now, without taking their uploads out. Safe to repeat: once moved, nothing is found.
    Each collection is locked first, as leaving does, and skipped if the person is back in it; each
    goes in its own transaction, and one that fails is logged without holding up the rest. Returns
    how many locations were copied.
    """
    from django.contrib.auth import get_user_model
    from django.db import transaction
    from django.db.models import Exists, F, OuterRef

    from adventures.models import Collection, Location

    links = Location.collections.through.objects
    members = Collection.shared_with.through.objects.filter(
        collection=OuterRef('collection'), **{Collection.shared_with.field.m2m_reverse_name(): OuterRef('location__user')}
    )
    pairs = list(
        links.exclude(collection__user=F('location__user')).exclude(Exists(members))
        .values_list('collection', 'location__user').distinct().order_by('collection', 'location__user')
    )
    copied = 0
    for collection_id, user_id in pairs:
        try:
            with transaction.atomic():
                collection = (
                    Collection.objects.select_for_update(no_key=True, of=('self',)).filter(pk=collection_id).first()
                )
                if collection is None or collection.shared_with.filter(pk=user_id).exists():
                    continue
                copied += hand_over_locations(collection, get_user_model().objects.get(pk=user_id))
        except Exception:
            logger.exception('Could not hand over the locations of user %s in collection %s', user_id, collection_id)
    return copied


def _lock_visits(visits):
    """
    Lock the visit rows ``visits`` (a queryset of pks) names, only those rows, in one statement in
    pk order, and return their pks. Everything that locks several visits takes them all this way
    before writing anything (``add_to_trip`` too), so two of them at once can never each hold a
    visit the other is waiting for. Call it inside a transaction.
    """
    from adventures.models import Visit

    return list(
        Visit.objects.select_for_update(of=('self',)).filter(pk__in=visits).order_by('pk')
        .values_list('pk', flat=True)
    )


def still_member_of(collections, user):
    """
    Lock ``collections`` (pk order) and return the ones ``user`` still belongs to once locked, so two
    leaves or removals of the same person at once see each other. ``FOR NO KEY UPDATE``: the leaves
    still wait for each other, but a row that only points at the collection (an activity, a
    notification) can still be inserted meanwhile, so a writer holding visit locks that a leave waits
    on is never blocked by it in turn. Call it inside a transaction.
    """
    from adventures.models import Collection

    locked = list(
        Collection.objects.select_for_update(no_key=True, of=('self',)).filter(pk__in=[c.pk for c in collections])
        .order_by('pk').values_list('pk', flat=True)
    )
    return list(Collection.objects.filter(pk__in=locked, shared_with=user))


def release_member(collection, user, keep_copies, take_uploads=False):
    """
    Take ``user``'s history out of the collection before they leave it (see ``member_locations``).

    With ``keep_copies`` each of those locations is copied to their account with their visits
    (``take_my_visits``, with ``take_uploads`` moving what they added there out of the originals);
    otherwise they are only removed from its visits. Either way they end
    up on none of the location's visits, whichever trip a visit was part of. A visit left with
    nobody is deleted. Places they still reach through another collection are untouched. Places
    they own stay theirs, and the collection keeps a copy of each (``hand_over_locations``). Regions and cities only those visits marked for them are taken away by the
    re-sync this queues (``visited.queue_visited_sync``); a copy keeps them, and ones they marked
    themselves stay. All or nothing. Returns the number of locations copied.
    """
    return release_member_all([collection], user, keep_copies, take_uploads)


def release_member_all(collections, user, keep_copies, take_uploads=False):
    """
    ``release_member`` for leaving all of ``collections`` at once, each place judged against all of them.

    The collections are locked first (pk order) and only the ones ``user`` still belongs to once
    locked count, so of two leaves (or a leave and a removal) at once the second copies nothing.
    Then every visit it will change is locked at once, in pk order (``_lock_visits``): theirs at
    those places, and every visit at the places they own in those collections.
    """
    from django.db import transaction
    from django.db.models import Q

    from adventures.models import Location, Visit

    copied = 0
    with transaction.atomic():
        still = still_member_of(collections, user)
        if not still:
            return 0
        places = list(places_lost(still, user).order_by('name', 'pk'))
        own = Location.objects.filter(collections__in=still, user=user).values('pk')
        _lock_visits(Visit.objects.filter(Q(location__in=places, travelers=user) | Q(location__in=own)).values('pk'))
        for collection in still:
            hand_over_locations(collection, user, take_uploads)
        for location in places:
            if keep_copies:
                take_my_visits(location, user, take_uploads=take_uploads)
                copied += 1
            else:
                for visit in list(Visit.objects.filter(location=location, travelers=user)):
                    detach_if_traveler(visit, user)
    return copied


def lost_access_users(location, ignoring=()):
    """
    People on ``location``'s visits who don't own it and, leaving out the collections in
    ``ignoring``, neither own nor belong to any collection that holds it.
    """
    from django.contrib.auth import get_user_model
    from django.db.models import Exists, OuterRef, Q

    from adventures.models import Collection

    reachable = Collection.objects.filter(locations=location).exclude(pk__in=[c.pk for c in ignoring]).filter(
        Q(user=OuterRef('pk')) | Q(shared_with=OuterRef('pk'))
    )
    return (
        get_user_model().objects.filter(visits_traveled__location=location)
        .exclude(pk=location.user_id)
        .exclude(Exists(reachable))
        .distinct()
    )


def release_lost_access(location, ignoring=()):
    """
    Treat everyone who can no longer reach ``location`` as removed from its trip: they come off
    its visits and get their own copy with their visits (``take_my_visits``). Call it when the
    place is about to leave, or has left, the collections in ``ignoring``. Safe to repeat: once
    released nobody is left on the visits. Returns how many people were released.
    """
    return carry_out(lost_access_plan([location], ignoring))


def lost_access_plan(locations, ignoring=(), exclude=None):
    """
    ``[(location, [users])]``: who ``lost_access_users`` finds at each of ``locations``, leaving out
    places where it is nobody. ``exclude`` is a user who is going too (a deleted account): never planned.
    """
    plan = []
    for location in locations:
        found = lost_access_users(location, ignoring)
        if exclude is not None:
            found = found.exclude(pk=exclude.pk)
        users = list(found.order_by('pk'))
        if users:
            plan.append((location, users))
    return plan


def collections_release_plan(collections, exclude=None):
    """
    ``lost_access_plan`` for the places of ``collections`` that are about to go with all of
    them at once, so a place held by two of them is judged once, against the collections that
    remain. Only places that someone other than the owner travelled to are looked at.
    """
    from django.db.models import Exists, OuterRef

    from adventures.models import Location, Visit

    collections = list(collections)
    through = Visit.travelers.through
    user_field = Visit.travelers.field.m2m_reverse_name()
    others = through.objects.filter(visit__location=OuterRef('pk')).exclude(
        **{user_field: OuterRef('user_id')}
    )
    places = Location.objects.filter(collections__in=collections).filter(Exists(others)).distinct()
    return lost_access_plan(places, ignoring=collections, exclude=exclude)


def release_collections_travelers(collections, exclude=None):
    """
    Before ``collections`` are all deleted, give the lost-access travelers of their places
    their copies (``release_lost_access`` with every one of them ignored at once, so a place
    held by two of them is judged once, against the collections that remain). Only places
    that someone other than the owner travelled to are looked at. Returns how many people
    were released.
    """
    return carry_out(collections_release_plan(collections, exclude))


def place_release_plan(locations, exclude=None):
    """
    ``lost_access_plan`` for places about to be deleted: everyone on their visits but the owner
    (and ``exclude``), whichever collections still hold them, since none will.
    """
    from adventures.models import Collection

    locations = list(locations)
    holding = list(Collection.objects.filter(locations__in=[loc.pk for loc in locations]).distinct())
    return lost_access_plan(locations, ignoring=holding, exclude=exclude)


def carry_out(plan):
    """
    Give everyone in a ``lost_access_plan`` their copy (``take_my_visits``). Returns how many people that was.

    Every visit it takes someone off is locked first, all at once in pk order (``_lock_visits``), and
    who is still on them is read again after that: someone who has come off them meanwhile (they left
    the trip at the same moment) has nothing left to take and is skipped, not refused.
    """
    from django.db import transaction
    from django.db.models import Q

    from adventures.models import Visit

    if not plan:
        return 0
    user_field = Visit.travelers.field.m2m_reverse_name()
    released = 0
    with transaction.atomic():
        on = Q()
        for location, users in plan:
            on |= Q(location=location, travelers__in=users)
        _lock_visits(Visit.objects.filter(on).values('pk'))
        for location, users in plan:
            still = set(
                Visit.travelers.through.objects.filter(
                    visit__location=location, **{f'{user_field}__in': [u.pk for u in users]}
                ).values_list(user_field, flat=True)
            )
            for user in users:
                if user.pk in still:
                    take_my_visits(location, user)
                    released += 1
    return released


def release_place_travelers(location, exclude=None):
    """
    Before ``location`` is deleted, give everyone else who travelled there their own copy with
    their visits (``take_my_visits``), so deleting a place never takes another person's history.
    ``exclude`` is the person deleting it (the one who added it, see ``creator_may_delete``): it is
    their choice, so they get no copy back. Returns how many people were released.
    """
    return carry_out(place_release_plan([location], exclude=exclude))


def _places_with_other_travelers(user):
    """``user``'s places that someone else travelled to."""
    from django.db.models import Exists, OuterRef

    from adventures.models import Location, Visit

    through = Visit.travelers.through
    others = through.objects.filter(visit__location=OuterRef('pk')).exclude(
        **{Visit.travelers.field.m2m_reverse_name(): user.pk}
    )
    return Location.objects.filter(user=user).filter(Exists(others)).order_by('name', 'pk')


def account_release_plan(user):
    """
    ``lost_access_plan`` for deleting ``user``'s account (or clearing their data): people who lose
    other people's places when ``user``'s collections go, and everyone else on ``user``'s own places,
    which all go. ``user`` is never planned.
    """
    from adventures.models import Collection

    from_collections = [
        (location, users)
        for location, users in collections_release_plan(Collection.objects.filter(user=user), exclude=user)
        if location.user_id != user.pk
    ]
    return from_collections + place_release_plan(_places_with_other_travelers(user), exclude=user)


def release_collection_travelers(collection):
    """``release_collections_travelers`` for one collection about to be deleted."""
    return release_collections_travelers([collection])
