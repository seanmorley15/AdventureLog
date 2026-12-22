"""
The notification inbox: things that happened to a person that they did not do themselves.

The visit kinds. ``visit_traveler_added``: someone put you on a visit. It is written by the
rules in ``services/travelers.py`` with an explicit ``actor``; no actor means no notification, so
copies made when someone leaves, joining yourself, the owner default, restores and imports stay silent.
The one exception is a guest link (no account) logging a visit that names nobody: the owner default
then puts the location owner on it, and they are told. ``visit_traveler_removed``: the location owner
took you off visits (``travelers_removed``, batched like additions, no e-mail). The visit kinds store
``visit_ids``, every visit they are about (``notification_review``).

The collection kinds (``_collection_notice``), in the app only, each keeping the collection's name:
the owner removed you (``collection_member_removed``, with how many locations were copied to your
account), invited you (``collection_invite``) or deleted a collection you were in
(``collection_deleted``); and, for the owner, someone accepted or declined an invitation
(``invite_accepted``, ``invite_declined``) or left (``member_left``).

Wrap a request that adds people to many visits in ``batch()`` and each person gets one notification
with a count instead of one per visit. Each person gets at most one e-mail from the same actor about
the same trip (outside a trip, the same place) within ``REPEAT_SECONDS`` (an hour), so adding and
removing someone, or adding them to visit after visit, cannot flood their inbox, while an unrelated
trip is still e-mailed. A guest link is the same actor whichever page it writes from. The in-app notification is still written: a
single-visit one went when they were removed (``clear_visit_notifications``), so there is only ever
one of those per visit; summary ones are not removed, so repeating Log day or add-travelers adds
another. Writing never breaks the change it describes, and the e-mail (only when the server has SMTP)
is queued in the same transaction, after the notification, so a queue error loses the e-mail and not
the notification. The e-mail waits ``MARK_VISITED_UNDO_SECONDS``, so undoing a mark cancels it, and is
sent only to someone still on one of its visits. The hourly limit is applied then, when it is sent
(``first_in_the_hour``): an undone mark's e-mail never counts, and a later one still goes. That memory
lives in the cache, so a server without a shared cache only forgets sooner.
"""
from __future__ import annotations

import contextlib
import contextvars
import logging

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from adventures.services.discussion import smtp_configured

logger = logging.getLogger(__name__)

_batch = contextvars.ContextVar('notification_batch', default=None)

# How long after e-mailing someone about an actor's additions that actor's next ones send no e-mail.
REPEAT_SECONDS = 60 * 60

# How long whoever marked a visit may undo it (delete it for everyone), and so how long the e-mail
# to the people they put on it waits: Undo within it leaves no e-mail behind (Q8).
MARK_VISITED_UNDO_SECONDS = 60


class _Batch:
    def __init__(self, actor, collection):
        self.actor = actor
        self.collection = collection
        self.added = {}  # user pk -> (user, {visit pk: visit})
        self.removed = {}  # the same, for people someone else took off visits


@contextlib.contextmanager
def batch(actor, collection=None):
    """
    Collect everyone added to visits inside the block and notify each person once, when it ends
    without an error. Nested blocks join the outer one.
    """
    if _batch.get() is not None:
        yield
        return
    current = _Batch(actor, collection)
    token = _batch.set(current)
    try:
        yield
    finally:
        _batch.reset(token)
    _flush(current)


def travelers_added(visit, users, actor, collection=None):
    """
    Tell ``users`` they were added to ``visit`` by ``actor`` (a user, a request, or None).
    Skips the actor and anyone not a person. Inside ``batch()`` it only collects.
    """
    try:
        if actor is None or not users:
            return
        current = _batch.get()
        if current is not None:
            for user in users:
                current.added.setdefault(user.pk, (user, {}))[1][visit.pk] = visit
            return
        single = _Batch(actor, collection)
        for user in users:
            single.added[user.pk] = (user, {visit.pk: visit})
        _flush(single)
    except Exception:  # pragma: no cover - telling people must never break the change
        logger.exception('Could not notify travelers added to visit %s', getattr(visit, 'pk', None))


def travelers_removed(visit, users, actor, collection=None):
    """
    Tell ``users`` that ``actor`` (not themselves) took them off ``visit``: in the app only, no
    e-mail. Inside ``batch()`` it only collects, so taking someone off several visits is one notification.
    """
    try:
        if actor is None or not users:
            return
        current = _batch.get()
        if current is not None:
            for user in users:
                current.removed.setdefault(user.pk, (user, {}))[1][visit.pk] = visit
            return
        single = _Batch(actor, collection)
        for user in users:
            single.removed[user.pk] = (user, {visit.pk: visit})
        _flush(single)
    except Exception:  # pragma: no cover - telling people must never break the change
        logger.exception('Could not notify travelers removed from visit %s', getattr(visit, 'pk', None))


def _guest_link(request, collection, visits):
    """
    The guest link behind ``request``: the one acting on ``collection``, or, outside a trip (a visit
    written from the place's own page), on a collection holding one of ``visits``' places.
    """
    from adventures.services.activity_log import guest_actor

    if collection is not None:
        return guest_actor(request, collection)
    for visit in visits:
        for holding in visit.location.collections.all():
            link = guest_actor(request, holding)
            if link is not None:
                return link
    return None


def _flush(current):
    from adventures.services.activity_log import actor_for

    try:
        actor_user, actor_name = actor_for(current.actor)
        actor_key = f'user:{actor_user.pk}' if actor_user is not None else None
        if actor_user is None and hasattr(current.actor, 'META'):
            visits = [v for group in (current.added, current.removed) for _, seen in group.values() for v in seen.values()]
            link = _guest_link(current.actor, current.collection, visits)
            if link is not None:
                actor_name = link.label or 'Guest'
                actor_key = f'link:{link.pk}'
    except Exception:  # pragma: no cover
        logger.exception('Could not name the actor of a notification')
        return
    for user, visits in current.added.values():
        if actor_user is not None and user.pk == actor_user.pk:
            continue
        visits = list(visits.values())
        repeat_key = _pair_key(actor_key, user, _about(current.collection, visits)) if actor_key else None
        _create(user, actor_user, actor_name, visits, current.collection, repeat_key=repeat_key)
    from adventures.models import Notification

    for user, visits in current.removed.values():
        if actor_user is not None and user.pk == actor_user.pk:
            continue
        _create(
            user, actor_user, actor_name, list(visits.values()), current.collection, email=False,
            kind=Notification.Kind.VISIT_TRAVELER_REMOVED,
        )


def _about(collection, visits):
    """What the e-mail is about, for telling repeats apart: the trip, or outside one the places."""
    if collection is not None:
        return f'collection:{collection.pk}'
    return 'place:' + ','.join(sorted({str(v.location_id) for v in visits}))


def _pair_key(actor_key, user, about):
    return f'traveler-added-email:{actor_key}:{user.pk}:{about}'


def first_in_the_hour(repeat_key):
    """
    Whether to send an e-mail now: not when one with the same ``repeat_key`` (``_pair_key``: this actor
    to this person about this trip or place) was sent within ``REPEAT_SECONDS``. Remembers this one.
    No key (no known actor), or a cache error, means send.
    """
    if not repeat_key:
        return True
    try:
        return cache.add(repeat_key, True, REPEAT_SECONDS)
    except Exception:  # pragma: no cover - a cache outage must not silence anyone
        logger.exception('Could not use the notification repeat cache')
        return True


def forget_sent(repeat_key):
    """An e-mail ``first_in_the_hour`` let through could not be sent: its retry is not a repeat."""
    if repeat_key:
        try:
            cache.delete(repeat_key)
        except Exception:  # pragma: no cover
            logger.exception('Could not use the notification repeat cache')


def _create(user, actor_user, actor_name, visits, collection, email=True, kind=None, repeat_key=None):
    from adventures.models import Notification

    try:
        # A savepoint, so a database error here cannot poison the change's own transaction.
        with transaction.atomic():
            note = Notification.objects.create(
                user=user,
                kind=kind or Notification.Kind.VISIT_TRAVELER_ADDED,
                actor_user=actor_user,
                actor_name=actor_name[:150],
                data=_visit_data(visits, collection),
            )
    except Exception:
        logger.exception('Could not notify user %s', getattr(user, 'pk', None))
        return False
    if not email:
        return True
    # Its own savepoint, after the row exists: a queue error loses the e-mail, not the notification.
    try:
        with transaction.atomic():
            _queue_email(note, user, repeat_key)
    except Exception:
        logger.exception('Could not queue the e-mail for notification %s', note.pk)
    return True


def _days(visit):
    """A visit's first and last local dates as ISO strings (``visit_local_dates``)."""
    from adventures.services.day_plan.dates import visit_local_dates

    return tuple(
        day.isoformat() if day else None
        for day in visit_local_dates(visit.start_date, visit.end_date, visit.timezone)
    )


def _visit_data(visits, collection):
    visits = sorted(visits, key=lambda v: (v.start_date is None, v.start_date, str(v.pk)))
    locations = {v.location_id for v in visits}
    spans = [_days(v) for v in visits]
    starts = [first for first, _ in spans if first]
    ends = [last for _, last in spans if last]
    first = visits[0]
    data = {
        'visit_ids': [str(v.pk) for v in visits],
        'count': len(visits),
        'locations': len(locations),
        'start_date': min(starts) if starts else None,
        'end_date': max(ends) if ends else None,
    }
    if collection is not None:
        data['collection_id'] = str(collection.pk)
        data['collection_name'] = collection.name
    if len(visits) == 1:
        data.update({
            'visit_id': str(first.pk),
            'location_id': str(first.location_id),
            'location_name': first.location.name,
        })
    elif len(locations) == 1:
        data.update({'location_id': str(first.location_id), 'location_name': first.location.name})
    return data


def wants_trip_emails(user):
    """Whether ``user`` gets the trip and visit e-mails (``email_trip_notifications``, on by default)."""
    return bool(user.email) and getattr(user, 'email_trip_notifications', True)


def _frontend_base():
    return getattr(settings, 'FRONTEND_URL', '').rstrip('/') or getattr(settings, 'PUBLIC_URL', '').rstrip('/')


def opt_out_footer():
    """The last lines of every trip e-mail: where to turn them off."""
    base = _frontend_base()
    return ['', 'You can turn these emails off in Settings' + (f': {base}/settings' if base else '.')]


def _queue_email(note, user, repeat_key=None):
    """
    One e-mail job per notification, only when the server has SMTP, the person has an address and
    has not turned these e-mails off (``wants_trip_emails``). The job applies the hourly limit
    (``first_in_the_hour`` with ``repeat_key``) when it sends.
    """
    if not smtp_configured() or not wants_trip_emails(user):
        return
    from adventures.tasks import send_traveler_added_email_task

    # Held back while the visit can still be undone; the task checks again then (see ``tasks``).
    send_traveler_added_email_task.configure(schedule_in={'seconds': MARK_VISITED_UNDO_SECONDS}).defer(
        notification_id=str(note.pk), page_url=page_url_for(note), repeat_key=repeat_key
    )


def page_url_for(note):
    """Where the e-mail sends them: the place for one visit, otherwise the trip."""
    base = _frontend_base()
    data = note.data
    if data.get('visit_id') and data.get('location_id'):
        return f'{base}/locations/{data["location_id"]}'
    if data.get('collection_id'):
        return f'{base}/collections/{data["collection_id"]}'
    return base


def _when(data):
    start, end = data.get('start_date'), data.get('end_date')
    if start and end and start != end:
        return f'{start} to {end}'
    return start or ''


def send_traveler_added_email(note, page_url=None, fail_silently=True):
    """E-mail the person a notification is for. A mail error is raised with ``fail_silently=False``, for a job to retry."""
    data = note.data
    who = note.actor_name or 'Someone'
    count = data.get('count', 1)
    when = _when(data)
    kind = 'visit'
    if count > 1:
        trip = data.get('collection_name')
        target = f'{count} {kind}s' + (f' on {trip}' if trip else '')
        subject = f'You were added to {target}'
        first = f'{who} added you to {target}.'
    else:
        place = data.get('location_name') or 'a place'
        target = f'a {kind} at {place}'
        subject = f'You were added to {target}'
        first = f'{who} added you to {target}' + (f' ({when}).' if when else '.')
    # A name with a line break would make the subject a bad header.
    subject = ' '.join(subject.split())
    lines = [first]
    if count > 1 and when:
        lines.append(f'Dates: {when}.')
    lines += ['']
    if page_url:
        lines += [page_url, '']
    if count > 1:
        # The link is the trip, which lists the places, not the visits: each is left from its own page.
        lines.append('If you were not there, open each location and choose "I wasn\'t there".')
    else:
        lines.append('If you were not there, you can remove yourself from the visit on that page.')
    lines += opt_out_footer()
    return send_mail(
        subject=f'{getattr(settings, "INVITATIONS_EMAIL_SUBJECT_PREFIX", "")}{subject}',
        message='\n'.join(lines),
        from_email=None,
        recipient_list=[note.user.email],
        fail_silently=fail_silently,
    )


def _collection_notice(user, kind, actor, collection, **extra):
    """
    One in-app notice to ``user`` about ``collection``, by ``actor`` (a user or a request). It keeps
    the collection's name, so it still reads right once ``user`` is out of it or it is deleted. No
    e-mail. Never raises: it must not break the change it describes.
    """
    from adventures.models import Notification
    from adventures.services.activity_log import actor_for

    try:
        actor_user, actor_name = actor_for(actor)
        with transaction.atomic():
            Notification.objects.create(
                user=user,
                kind=kind,
                actor_user=actor_user,
                actor_name=actor_name[:150],
                data={'collection_id': str(collection.pk), 'collection_name': collection.name, **extra},
            )
    except Exception:
        logger.exception('Could not send a %s notice to user %s', kind, getattr(user, 'pk', None))


def member_removed(collection, user, actor, copied):
    """Tell ``user`` that ``actor`` removed them from ``collection`` and ``copied`` locations were copied to them."""
    from adventures.models import Notification

    _collection_notice(user, Notification.Kind.COLLECTION_MEMBER_REMOVED, actor, collection, copied=copied)


def collection_invited(invite):
    """Tell the invitee that the owner invited them to a collection."""
    from adventures.models import Notification

    _collection_notice(
        invite.invited_user, Notification.Kind.COLLECTION_INVITE, invite.collection.user, invite.collection
    )


def collection_deleted(collection, actor):
    """Before ``collection`` is deleted by ``actor`` (its owner, who is never a member): tell each member."""
    from adventures.models import Notification

    for member in collection.shared_with.all():
        _collection_notice(member, Notification.Kind.COLLECTION_DELETED, actor, collection)


def invite_answered(collection, actor, accepted):
    """Tell the owner that ``actor`` accepted (or declined) the invitation to ``collection``."""
    from adventures.models import Notification

    kind = Notification.Kind.INVITE_ACCEPTED if accepted else Notification.Kind.INVITE_DECLINED
    _collection_notice(collection.user, kind, actor, collection)


def member_left(collection, actor):
    """Tell the owner that ``actor`` left ``collection``."""
    from adventures.models import Notification

    _collection_notice(collection.user, Notification.Kind.MEMBER_LEFT, actor, collection)


def clear_invite_notification(collection_id, user_id):
    """Delete the invitation notice once the invitation is answered or withdrawn. Never raises."""
    from adventures.models import Notification

    try:
        # A savepoint: a caught DB error must not poison the caller's transaction.
        with transaction.atomic():
            Notification.objects.filter(
                user_id=user_id,
                kind=Notification.Kind.COLLECTION_INVITE,
                data__collection_id=str(collection_id),
            ).delete()
    except Exception:
        logger.exception('Could not clear the invitation notice for user %s', user_id)


def unread_notification_count(user):
    from adventures.models import Notification

    return Notification.objects.filter(user=user, read_at__isnull=True).count()


def mark_read(user, ids=None):
    """Mark the user's own notifications read (all of them, or those in ``ids``). Returns the unread count left."""
    from adventures.models import Notification

    qs = Notification.objects.filter(user=user, read_at__isnull=True)
    if ids is not None:
        qs = qs.filter(pk__in=ids)
    qs.update(read_at=timezone.now())
    return unread_notification_count(user)


def _added_visit_ids(note):
    """The visits an "added you" notification is about (none for other kinds)."""
    from adventures.models import Notification

    if note.kind != Notification.Kind.VISIT_TRAVELER_ADDED:
        return set()
    ids = note.data.get('visit_ids') or [note.data.get('visit_id')]
    return {str(pk) for pk in ids if pk}


def serialize_notifications(notes, user):
    """
    Notifications as their recipient sees them. The place and trip names are read again now:
    when the recipient can no longer read the place (public, theirs, or in a collection they own
    or belong to) or is no longer a member of the trip, they are left out. The kinds about the trip
    itself (every kind but the visit kinds: a removal, a deleted trip, ...) keep its name as it was then, but not its id.
    The places and memberships are read once for the whole page, so each row costs nothing more.
    """
    from django.db.models import Q

    from adventures.models import Collection, Location, Notification
    from adventures.services.discussion import person_summary
    from core.visibility import can_read_published

    # Every kind but these is about the collection itself, and shows the name it had then once the
    # recipient is out of it or it is gone. An invitee is not a member yet, but was invited on
    # purpose: they may see it. A visit notice's trip name is only for its members.
    visit_kinds = {Notification.Kind.VISIT_TRAVELER_ADDED, Notification.Kind.VISIT_TRAVELER_REMOVED}

    notes = list(notes)
    location_ids = {n.data['location_id'] for n in notes if n.data.get('location_id')}
    locations = {
        str(location.pk): location
        for location in Location.objects.filter(pk__in=location_ids).prefetch_related('collections')
    }
    collection_ids = {n.data['collection_id'] for n in notes if n.data.get('collection_id')}
    collection_ids |= {str(c.pk) for location in locations.values() for c in location.collections.all()}
    collections = {str(c.pk): c for c in Collection.objects.filter(pk__in=collection_ids)}
    mine = {
        str(pk) for pk in Collection.objects.filter(pk__in=collection_ids)
        .filter(Q(user=user) | Q(shared_with=user)).values_list('pk', flat=True)
    }
    public_ok = can_read_published(user)
    from adventures.services.notification_review import visit_rows

    visits = visit_rows(notes, user)

    def readable(location):
        return (
            (location.is_public and public_ok)
            or location.user_id == user.pk
            or any(str(c.pk) in mine for c in location.collections.all())
        )

    rows = []
    for note in notes:
        data = note.data
        location = locations.get(str(data.get('location_id')))
        if location is not None and not readable(location):
            location = None
        collection = collections.get(str(data.get('collection_id')))
        if collection is not None and str(collection.pk) not in mine:
            collection = None
        removed = note.kind == Notification.Kind.COLLECTION_MEMBER_REMOVED
        if collection is not None:
            collection_name = collection.name
        else:
            collection_name = data.get('collection_name', '') if note.kind not in visit_kinds else ''
        rows.append({
            'id': str(note.pk),
            'kind': note.kind,
            'actor': {'name': note.actor_name, **person_summary(note.actor_user, user)},
            'visit_id': data.get('visit_id'),  # kept so they can still remove themselves
            'location_id': str(location.pk) if location is not None else None,
            'location_name': location.name if location is not None else '',
            'collection_id': str(collection.pk) if collection is not None else None,
            'collection_name': collection_name,
            'copied': data.get('copied', 0) if removed else None,
            'visits': visits.get(note.pk, []),
            'count': data.get('count', 1),
            'locations': data.get('locations', 1),
            'start_date': data.get('start_date'),
            'end_date': data.get('end_date'),
            'created_at': note.created_at,
            'read': note.read_at is not None,
        })
    return rows


def clear_visit_notifications(visit_ids, user_ids=None, removals=False):
    """
    Delete the single-visit "added you" notifications for these visits and these
    people, because they are off the visit or it is gone; with ``removals``, the single-visit "took
    you off" ones instead, because they are back on it. Always pass ``user_ids`` so the recipient index is used
    (``None`` means everyone and scans the table). Summary notifications name no visit and stay.
    Never raises: it must not break the change that triggered it.
    """
    from adventures.models import Notification

    try:
        ids = [str(pk) for pk in visit_ids]
        if user_ids is not None:
            user_ids = list(user_ids)
        if not ids or user_ids == []:
            return
        with transaction.atomic():
            kinds = (
                [Notification.Kind.VISIT_TRAVELER_REMOVED] if removals
                else [Notification.Kind.VISIT_TRAVELER_ADDED]
            )
            qs = Notification.objects.filter(kind__in=kinds, data__visit_id__in=ids)
            if user_ids is not None:
                qs = qs.filter(user_id__in=user_ids)
            qs.delete()
    except Exception:
        logger.exception('Could not clear notifications for visits %s', visit_ids)


def actor_name_for(actor, collection=None, visits=()):
    """How a notification names ``actor``: their name, a guest link's label, or empty."""
    from adventures.services.activity_log import actor_for

    try:
        actor_user, name = actor_for(actor)
        if actor_user is None and hasattr(actor, 'META'):
            link = _guest_link(actor, collection, visits)
            if link is not None:
                name = link.label or 'Guest'
        return actor_user, name
    except Exception:  # pragma: no cover
        logger.exception('Could not name the actor of a notification')
        return None, ''
