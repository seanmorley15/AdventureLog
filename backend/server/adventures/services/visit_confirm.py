"""
"Did you go?": confirming a planned visit someone else put you on.

When someone adds another person to a visit that has not started yet (by its own time zone), that
person is on the visit and sees it, but it does not count as visited for them until they say they
went: a ``VisitTravelerPending`` row (``record_pending``). Adding yourself never does this, nor do
the internal paths with no actor (copies, restores, the owner default), nor adding anyone to a visit
that has already started: travel logged after the fact counts at once.

Once the visit has started, the nightly job asks each of them once, in the app
(``ask_due``: a ``visit_confirm`` notification). ``confirm`` answers it: going removes the row (the
visit counts, and its region and city are marked); not going takes them off the visit, as leaving
does (a visit left with nobody is deleted). Leaving the visit any other way drops the row too
(``adventures.signals``).
"""
from django.db import transaction
from django.utils import timezone

from adventures.services import notifications
from adventures.services.travelers import TravelerError, _account, _leave_locked, _locked
from adventures.services.visited import has_started, mark_regions_for_travelers, started_q


def record_pending(visit, users, actor, collection=None):
    """
    Mark ``users``, just added to ``visit`` by ``actor``, as waiting to confirm, when the visit has
    not started. Never the actor, and nothing without one.
    """
    from adventures.models import VisitTravelerPending

    if actor is None or not users or has_started(visit):
        return
    actor_user, name = notifications.actor_name_for(actor, collection, [visit])
    rows = [
        VisitTravelerPending(visit=visit, user=user, added_by=actor_user, added_by_name=name[:150])
        for user in users
        if actor_user is None or user.pk != actor_user.pk
    ]
    if rows:
        VisitTravelerPending.objects.bulk_create(rows, ignore_conflicts=True)


def carry_pending(visit, target, user):
    """
    Keep ``user``'s unanswered confirmation when their ``visit`` is copied to ``target``. Not marked
    as asked: a question already sent goes with the old visit, so they are asked about the copy.
    """
    from adventures.models import VisitTravelerPending

    row = VisitTravelerPending.objects.filter(visit=visit, user=user).first()
    if row is not None:
        VisitTravelerPending.objects.create(
            visit=target, user=user, added_by=row.added_by, added_by_name=row.added_by_name
        )


def is_pending(visit, user):
    """Whether ``user`` is waiting to confirm ``visit``. Reads a loaded ``pending``."""
    user = _account(user)
    return user is not None and any(row.user_id == user.pk for row in visit.pending.all())


def confirm(visit, user, went):
    """
    ``user`` answers "Did you go?" for ``visit``. Returns ``'confirmed'``, ``'left'`` (taken off,
    the visit stays for the others) or ``'deleted'`` (they were its last traveler). Someone with
    nothing to confirm gets a 409 ``not_pending``.
    """
    from adventures.models import Notification, VisitTravelerPending

    with transaction.atomic():
        visit = _locked(visit)
        row = VisitTravelerPending.objects.filter(visit=visit, user=user).first()
        if row is None:
            raise TravelerError('You have nothing to confirm on this visit.', code='not_pending', status=409)
        if not went:
            return 'deleted' if _leave_locked(visit, user) else 'left'
        row.delete()
        Notification.objects.filter(
            user=user, kind=Notification.Kind.VISIT_CONFIRM, data__visit_id=str(visit.pk)
        ).delete()
        mark_regions_for_travelers(visit.location)
    return 'confirmed'


def ask_due(now=None):
    """
    Ask everyone waiting on a visit that has now started, once each (``asked_at``), and return how
    many were asked. Safe to run again, and two runs at once ask nobody twice.
    """
    from adventures.models import VisitTravelerPending

    now = now or timezone.now()
    due = (
        VisitTravelerPending.objects.filter(started_q(now, 'visit__'), asked_at__isnull=True)
        .select_related('visit__location', 'added_by').order_by('pk')
    )
    asked = 0
    for row in due.iterator(chunk_size=200):
        with transaction.atomic():
            # Claim the row first: a second run finds it asked and moves on.
            if not VisitTravelerPending.objects.filter(pk=row.pk, asked_at__isnull=True).update(asked_at=now):
                continue
            if notifications.ask_whether_they_went(row):
                asked += 1
            else:
                VisitTravelerPending.objects.filter(pk=row.pk).update(asked_at=None)
    return asked
