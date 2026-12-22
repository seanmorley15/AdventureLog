"""
Merging your copies back when you rejoin a trip.

Leaving a trip (or losing a place any other way) gives you your own copy of each place you
travelled to, which remembers the place it came from (``Location.copied_from``). When you are back
in a collection holding that place, ``my_duplicates`` lists those copies, and ``merge`` folds each
one back: you become a traveler on the original's visits that are on the same dates as the copy's
(only visits you can see, ``visit_access``), what you added to the copy's visits moves onto them,
and the copy goes. Nobody is notified.

Nothing is lost: a copy is skipped, untouched, when any of its visits has no visit to go back to
(``unmatched_visits``), or only one you can no longer see (``hidden_visits``: the original has a
visit on those dates, but it is not yours to see, so the copy cannot go back to it), when someone else is on one of its visits (``other_travelers``), when one
of its visits has notes the original's does not (``changed_notes``) or a rating it does not
(``changed_rating``) or a cost it does not (``changed_cost``), when it holds photos, files
or trails of its own that are not the original's (``own_files``), or when it is in a collection
(``in_collections``). Only your own copies of places in the collection are merged; any other id is
``not_found``.
"""
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q

from adventures.models import Activity, ContentAttachment, ContentImage, Location, Visit
from adventures.services.day_plan.dates import visit_local_dates
from adventures.services.visit_access import visible_visits_q
from adventures.services.visited import mark_regions_for_travelers


def _span(visit):
    """The days a visit covers in its own time zone: what two visits must share to match."""
    return visit_local_dates(visit.start_date, visit.end_date, visit.timezone)


def _copies(collection, user):
    """``user``'s copies of places in ``collection`` (not their own places), oldest first."""
    return (
        Location.objects.filter(user=user, copied_from__collections=collection)
        .exclude(copied_from__user=user).select_related('copied_from').order_by('created_at', 'pk')
    )


def _plan(copy, user):
    """
    ``(matches, reason, hidden)`` for merging one copy: ``matches`` pairs each of its visits with the
    original visit it goes back to (``None`` when there is none you can see); ``reason`` is why it
    cannot be merged, or None; ``hidden`` is how many unmatched visits have a same-dates visit on
    the original that is hidden from ``user`` (never merged: it is not theirs to see).
    """
    originals = list(
        Visit.objects.filter(location=copy.copied_from).filter(visible_visits_q(user))
        .prefetch_related('travelers').order_by('start_date', 'pk')
    )
    by_span = {}
    for visit in originals:
        # Prefer a visit they are already on, then the earliest.
        mine = any(t.pk == user.pk for t in visit.travelers.all())
        current = by_span.get(_span(visit))
        if current is None or (mine and not current[1]):
            by_span[_span(visit)] = (visit, mine)
    visits = list(copy.visits.prefetch_related('travelers').order_by('start_date', 'pk'))
    matches = [(visit, by_span.get(_span(visit), (None, False))[0]) for visit in visits]
    hidden = 0
    if any(original is None for _, original in matches):
        hidden_spans = {_span(v) for v in Visit.objects.filter(location=copy.copied_from).exclude(
            pk__in=[o.pk for o in originals]
        )}
        hidden = sum(1 for visit, original in matches if original is None and _span(visit) in hidden_spans)
    return matches, _blocker(copy, user, matches, hidden), hidden


def _blocker(copy, user, matches, hidden=0):
    missing = sum(1 for _, original in matches if original is None)
    if missing:
        return 'unmatched_visits' if missing > hidden else 'hidden_visits'
    if any(t.pk != user.pk for visit, _ in matches for t in visit.travelers.all()):
        return 'other_travelers'
    if any(visit.notes and visit.notes != original.notes for visit, original in matches):
        return 'changed_notes'
    if any(visit.rating is not None and visit.rating != original.rating for visit, original in matches):
        return 'changed_rating'
    if any(visit.cost is not None and visit.cost != original.cost for visit, original in matches):
        return 'changed_cost'
    theirs = set(copy.copied_from.images.values_list('image', flat=True))
    if (
        copy.attachments.exists() or copy.trails.exists()
        or copy.images.exclude(image__in=[name for name in theirs if name]).exists()
    ):
        return 'own_files'
    if copy.collections.exists():
        return 'in_collections'
    return None


def my_duplicates(collection, user):
    """
    ``[{copy_id, original_id, name, my_visits, original_visits_matching, unmatched_visits, hidden_visits}]``: the
    requester's copies of places in ``collection``. ``my_visits`` is how many visits the copy has,
    ``original_visits_matching`` how many of the original's visits (that they can see) are on the
    same dates as one of them, ``unmatched_visits`` how many of the copy's have no visit at all on those
    dates, and ``hidden_visits`` how many have one that is hidden from them.
    """
    result = []
    for copy in _copies(collection, user):
        matches, _, hidden = _plan(copy, user)
        result.append({
            'copy_id': str(copy.pk),
            'original_id': str(copy.copied_from_id),
            'name': copy.name,
            'my_visits': len(matches),
            'original_visits_matching': len({original.pk for _, original in matches if original is not None}),
            'unmatched_visits': sum(1 for _, original in matches if original is None) - hidden,
            'hidden_visits': hidden,
        })
    return result


def _move_uploads(visit, target, user):
    """
    Move what ``user`` added to ``visit`` (a copy's visit) onto ``target``. A row the target already
    has (the same stored file, Immich photo or track) is deleted instead; its file stays, since the
    target's row still uses it.
    """
    visit_type = ContentType.objects.get_for_model(Visit)
    for photo in ContentImage.objects.filter(content_type=visit_type, object_id=visit.pk):
        key = {'image': photo.image.name} if photo.image else {'immich_id': photo.immich_id}
        if target.images.filter(user=user, **key).exists():
            photo.delete()
        else:
            ContentImage.objects.filter(pk=photo.pk).update(object_id=target.pk)
    for attachment in ContentAttachment.objects.filter(content_type=visit_type, object_id=visit.pk):
        if target.attachments.filter(user=user, file=attachment.file.name).exists():
            attachment.delete()
        else:
            ContentAttachment.objects.filter(pk=attachment.pk).update(object_id=target.pk)
    activity_type = ContentType.objects.get_for_model(Activity)
    for activity in Activity.objects.filter(visit=visit):
        if activity.gpx_file:
            same = target.activities.filter(user=user, gpx_file=activity.gpx_file.name)
        else:
            same = target.activities.filter(user=user, name=activity.name, start_date=activity.start_date).filter(
                Q(gpx_file='') | Q(gpx_file__isnull=True)
            )
        twin = same.first()
        if twin is None:
            Activity.objects.filter(pk=activity.pk).update(visit=target)
            continue
        # Its photos the twin lacks move to the twin, so deleting the duplicate loses none.
        names = set(twin.images.values_list('image', flat=True))
        ContentImage.objects.filter(content_type=activity_type, object_id=activity.pk).exclude(
            image__in=[n for n in names if n]
        ).update(object_id=twin.pk)
        activity.delete()


def merge(collection, user, copy_ids, dry_run=False):
    """
    Merge the requester's copies named by ``copy_ids`` back into the places they came from (see
    the module). Returns ``{merged: [{copy_id, original_id, visits_joined}], skipped: [{copy_id,
    reason}]}``; with ``dry_run`` nothing changes. All in one transaction: the visits are locked
    in pk order first, as every multi-visit change does.
    """
    from adventures.services.travelers import _lock_visits

    copies = {str(copy.pk): copy for copy in _copies(collection, user).filter(pk__in=copy_ids)}
    merged, skipped = [], []
    with transaction.atomic():
        if not dry_run and copies:
            _lock_visits(
                Visit.objects.filter(location__in=[*copies.values(), *[c.copied_from for c in copies.values()]])
                .values('pk')
            )
        for copy_id in dict.fromkeys(str(i) for i in copy_ids):
            copy = copies.get(copy_id)
            # Read again once locked: a merge of the same copy at the same moment has deleted it.
            if copy is None or not Location.objects.filter(pk=copy.pk).exists():
                skipped.append({'copy_id': copy_id, 'reason': 'not_found'})
                continue
            matches, reason, _ = _plan(copy, user)
            if reason:
                skipped.append({'copy_id': copy_id, 'reason': reason})
                continue
            joining = {original.pk: original for _, original in matches}
            joined = [v for v in joining.values() if not any(t.pk == user.pk for t in v.travelers.all())]
            merged.append({'copy_id': copy_id, 'original_id': str(copy.copied_from_id), 'visits_joined': len(joined)})
            if dry_run:
                continue
            for visit in joined:
                visit.travelers.add(user)
            for visit, original in matches:
                _move_uploads(visit, original, user)
            original = copy.copied_from
            copy.delete()
            mark_regions_for_travelers(original)
    return {'merged': merged, 'skipped': skipped}
