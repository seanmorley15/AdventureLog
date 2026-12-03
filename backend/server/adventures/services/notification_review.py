"""
Reviewing the visits a notification is about, and leaving some of them at once.

A visit notification holds the ids of every visit it is about (``data['visit_ids']``; rows written
before that hold only the single form's ``visit_id``). ``visit_rows`` shows them to the recipient
(only the visits they can still see, ``visit_access``), and ``leave_visits`` takes them off the ones
they choose, in one transaction, with the usual rule that a visit left with nobody is deleted.
"""
from django.db import transaction
from django.db.models import Count

VISIT_KINDS = ('visit_traveler_added', 'visit_traveler_removed', 'visit_confirm')


def note_visit_ids(note):
    """The ids (strings) of the visits ``note`` is about, in the order it lists them."""
    if note.kind not in VISIT_KINDS:
        return []
    data = note.data or {}
    ids = data.get('visit_ids')
    if ids is None:
        ids = [data['visit_id']] if data.get('visit_id') else []
    return [str(pk) for pk in ids]


def visit_rows(notes, user):
    """
    ``{note pk: [{id, location_name, start_date, end_date, still_on, only_traveler}]}`` for
    ``notes``: the visits each is about that ``user`` can still see, with whether they are still on
    each and whether they are its only traveler (leaving would delete it). A fixed number of queries
    for the whole page.
    """
    from adventures.models import Visit
    from adventures.services.notifications import _day
    from adventures.services.visit_access import readable_visits_q

    wanted = {pk for note in notes for pk in note_visit_ids(note)}
    if not wanted:
        return {}
    shown = {
        str(visit.pk): visit
        for visit in Visit.objects.filter(readable_visits_q(user), pk__in=wanted).select_related('location')
    }
    through = Visit.travelers.through
    user_field = Visit.travelers.field.m2m_reverse_name()
    mine = {
        str(pk) for pk in through.objects.filter(**{user_field: user.pk}, visit_id__in=list(shown))
        .values_list('visit_id', flat=True)
    }
    counts = {
        str(row['visit_id']): row['n']
        for row in through.objects.filter(visit_id__in=list(mine)).values('visit_id').annotate(n=Count('pk'))
    }
    rows = {}
    for note in notes:
        rows[note.pk] = [
            {
                'id': pk,
                'location_name': shown[pk].location.name,
                'start_date': _day(shown[pk].start_date, shown[pk].timezone),
                'end_date': _day(shown[pk].end_date or shown[pk].start_date, shown[pk].timezone),
                'still_on': pk in mine,
                'only_traveler': pk in mine and counts.get(pk) == 1,
            }
            for pk in note_visit_ids(note)
            if pk in shown
        ]
    return rows


def leave_visits(note, user, visit_ids):
    """
    Take ``user`` off the chosen visits of ``note`` at once. Returns ``{left, deleted, skipped}``
    (visit ids): ``deleted`` are the ones they were the last traveler on, which went with them;
    ``skipped`` are ids the notification is not about, visits already gone, and visits they are no
    longer on. All in one transaction, every visit locked first in pk order.
    """
    from adventures.models import Visit
    from adventures.services.travelers import _leave_locked, _lock_visits

    chosen = list(dict.fromkeys(str(pk) for pk in visit_ids))
    about = set(note_visit_ids(note))
    result = {'left': [], 'deleted': [], 'skipped': []}
    with transaction.atomic():
        locked = {
            str(pk) for pk in _lock_visits(
                Visit.objects.filter(pk__in=[pk for pk in chosen if pk in about], travelers=user).values('pk')
            )
        }
        visits = {str(v.pk): v for v in Visit.objects.filter(pk__in=locked).select_related('location')}
        for pk in chosen:
            if pk not in visits:
                result['skipped'].append(pk)
            elif _leave_locked(visits[pk], user):
                result['deleted'].append(pk)
            else:
                result['left'].append(pk)
    return result
