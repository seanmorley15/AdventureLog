"""
What taking people off visits would do, changing nothing: the counts and names the leave, removal,
unlink, delete and account previews answer with (see "Previews" in API.md). The rules themselves,
and carrying them out, are in ``services/travelers.py``, and for a leaver's own locations in
``services/hand_over.py``.
"""
from adventures.services import hand_over, travelers


def _uploads_on(visits, mine):
    """
    Photos, attachments and activities on ``visits`` (a queryset of pks) added by anyone not in
    ``mine``, with the photos on those activities (``others_uploads``).
    """
    from adventures.services.locations.copy import others_uploads

    return sum(rows.count() for rows in others_uploads(visits, mine))


def _visits_that_would_go(locations, leaving):
    """
    Visits at ``locations`` that only people in ``leaving`` (user pks) travelled on: taking them
    off deletes the visit.
    """
    from django.contrib.auth import get_user_model

    from adventures.models import Visit

    staying = get_user_model().objects.exclude(pk__in=leaving)
    # Scoped to the same places, so the subquery never walks every visit anyone else travelled on.
    shared = Visit.objects.filter(location__in=locations, travelers__in=staying).values('pk')
    return Visit.objects.filter(location__in=locations, travelers__in=leaving).exclude(pk__in=shared).distinct()


def _leave_impact(locations, user):
    """``{locations, others_uploads}`` for ``user`` being taken off visits at ``locations``."""
    doomed = _visits_that_would_go(locations, [user.pk]).values('pk')
    return {
        'locations': locations.count(),
        'visits_deleted': doomed.count(),
        'others_uploads': _uploads_on(doomed, [user]),
    }


def _my_uploads(locations, user):
    """
    What ``user`` added to the visits at ``locations`` they share with someone else (the ones that
    stay when they leave): their photos, attachments and activities that ``take_uploads`` moves
    out (``own_uploads``), with their photos of those activities.
    """
    from adventures.models import Visit

    doomed = _visits_that_would_go(locations, [user.pk]).values('pk')
    staying = Visit.objects.filter(location__in=locations, travelers=user).exclude(pk__in=doomed).values('pk')
    return _own_upload_count(staying, user)


def _own_upload_count(visits, user):
    """What ``user`` added to ``visits`` (pks) that ``take_uploads`` moves out (``own_uploads``)."""
    from django.contrib.contenttypes.models import ContentType

    from adventures.models import Activity, ContentImage
    from adventures.services.locations.copy import own_uploads

    photos, attachments, activities = own_uploads(visits, user)
    activity_type = ContentType.objects.get_for_model(Activity)
    return (
        photos.count() + attachments.count() + activities.count()
        + ContentImage.objects.filter(content_type=activity_type, object_id__in=activities.values('pk')).count()
    )


def _hand_over_impact(collections, user):
    """
    ``(others_uploads, my_uploads)`` at the locations ``user`` owns in ``collections``, which the
    collections keep copies of (``hand_over.hand_over_locations``): what others added to the visits
    of theirs only ``user`` was on (deleted), and what ``user`` added to the ones shared with
    others (moved out with ``take_uploads``).
    """
    others = mine = 0
    for collection in collections:
        visits = hand_over.handed_over_visits(collection, user)
        others += _uploads_on(visits.exclude(hand_over.someone_else_on(user)).values('pk'), [user])
        mine += _own_upload_count(visits.filter(hand_over.someone_else_on(user), travelers=user).values('pk'), user)
    return others, mine


def leave_preview(collection, user, mine=False):
    """
    What leaving (or being removed from) the collection would do, without changing anything.

    ``locations``: the locations it takes from ``user`` (see ``member_locations``), each one
    copied when copies are kept. ``others_uploads``: the photos, attachments and activities
    that other people added to visits ``user`` is the only traveler on. Those visits are
    deleted either way, so these go with them, as do other people's photos of activities on them;
    at a location ``user`` owns the visit stays theirs and only these go (``_hand_over_impact``).
    With ``mine`` (leaving by choice), also ``my_uploads`` (``_my_uploads``, and what they added
    to visits at their own locations they shared with others).
    """
    locations = travelers.member_locations(collection, user)
    impact = _leave_impact(locations, user)
    others, my_own = _hand_over_impact([collection], user)
    result = {'locations': impact['locations'], 'others_uploads': impact['others_uploads'] + others}
    if mine:
        result['my_uploads'] = _my_uploads(locations, user) + my_own
    return result


def leave_preview_all(collections, user):
    """
    ``leave_preview`` for leaving several collections at once (going private), judging each place
    against all of them together and counting a place held by more than one a single time. Also
    says ``visits_deleted``.
    """
    collections = list(collections)
    impact = _leave_impact(travelers.places_lost(collections, user), user)
    impact['others_uploads'] += _hand_over_impact(collections, user)[0]
    return impact


def hand_over_preview(collections, user, plan):
    """
    What handing over ``user``'s locations in ``collections`` would do before ``plan`` (a
    ``lost_access_plan`` of their places) is carried out, as an account deletion runs them
    (``hand_over.hand_over_memberships``). ``copies``: the copies the collections keep.
    ``others_uploads``: what the hand-over deletes (``_hand_over_impact``). ``plan``: ``plan``
    without the people whose visits at a location of ``user``'s all move to a copy (the visits
    others were on), who stay on them there.
    """
    from adventures.models import Location, Visit

    collections = list(collections)
    moving = set()
    for collection in collections:
        moving.update(
            hand_over.handed_over_visits(collection, user).filter(hand_over.someone_else_on(user))
            .values_list('pk', flat=True)
        )
    user_field = Visit.travelers.field.m2m_reverse_name()
    remaining = []
    for location, users in plan:
        if moving and location.user_id == user.pk:
            still_on = set(
                Visit.travelers.through.objects.filter(visit__location=location).exclude(visit__in=moving)
                .values_list(user_field, flat=True)
            )
            users = [person for person in users if person.pk in still_on]
        if users:
            remaining.append((location, users))
    return {
        'copies': Location.collections.through.objects.filter(
            collection__in=collections, location__user=user
        ).count(),
        'others_uploads': _hand_over_impact(collections, user)[0],
        'plan': remaining,
    }


def leave_preview_all_places(locations, user):
    """``{locations, visits_deleted, others_uploads}`` for ``user`` coming off the visits at ``locations``."""
    return _leave_impact(locations, user)


def release_preview(plan):
    """
    What carrying out a ``lost_access_plan`` would do, without changing anything.

    ``people``: everyone who would get a copy. ``places``: the places that would be copied.
    ``visits_deleted``: visits only released people travelled on, which go with the original
    place. ``others_uploads``: what people who are not released added to those visits.
    """
    people, places, visits_deleted, others_uploads = {}, 0, 0, 0
    for location, users in plan:
        places += 1
        people.update({user.pk: user for user in users})
        doomed = _visits_that_would_go([location], [user.pk for user in users]).values('pk')
        visits_deleted += doomed.count()
        others_uploads += _uploads_on(doomed, users)
    return {
        'people': sorted(people.values(), key=lambda user: user.username),
        'places': places,
        'visits_deleted': visits_deleted,
        'others_uploads': others_uploads,
    }


def released_named_for(plan, viewer):
    """
    The people a ``lost_access_plan`` releases whom ``viewer`` may see named: at each place, only the
    ones they share a collection holding it with (``candidates``), as the travelers on its visits
    are shown to them. Someone from a trip ``viewer`` left, or never joined, is left out. By username.
    """
    named = {}
    for location, users in plan:
        mates = set(travelers.candidates(location, viewer).values_list('pk', flat=True))
        named.update({user.pk: user for user in users if user.pk in mates})
    return sorted(named.values(), key=lambda user: user.username)


def release_summary(plan, viewer):
    """
    ``release_preview`` as the unlink, delete and collection-deletion previews answer it: the people
    released (``people_released``, named only if ``viewer`` shares a collection holding the place
    with them, as ``released_named_for`` does; the counts still cover everyone), whether ``viewer``
    is one of them (``includes_you``), and ``visits_deleted``, ``others_uploads`` and ``places``.
    """
    preview = release_preview(plan)
    return {
        'people_released': released_named_for(plan, viewer),
        'includes_you': any(user.pk == viewer.pk for user in preview['people']),
        'visits_deleted': preview['visits_deleted'],
        'others_uploads': preview['others_uploads'],
        'places': preview['places'],
    }


def collection_deletion_counts(collection):
    """
    What deleting ``collection`` removes besides locations (which are unlinked, not deleted): its
    bookings, notes, checklists, day files (activities, trails and photos on its days or in Ideas)
    and comments. One ``count()`` per kind.
    """
    from adventures.models import Checklist, Lodging, Note, Transportation
    from adventures.services.day_plan.files import day_file_activities, day_file_images, day_file_trails

    return {
        'lodging': Lodging.objects.filter(collection=collection).count(),
        'transportation': Transportation.objects.filter(collection=collection).count(),
        'notes': Note.objects.filter(collection=collection).count(),
        'checklists': Checklist.objects.filter(collection=collection).count(),
        'day_files': (
            day_file_activities(collection).count()
            + day_file_trails(collection).count()
            + day_file_images(collection).count()
        ),
        'comments': collection.comments.count(),
    }
