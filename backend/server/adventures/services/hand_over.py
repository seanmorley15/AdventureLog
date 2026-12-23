"""
Q33: when someone stops being a member of a collection, the collection keeps its own copy of each
location they own in it (``hand_over_locations``), and the one-time fix for collections that already
hold such a location (``fix_former_member_locations``), and the same move before a restore or an
account deletion (``hand_over_memberships``). Who travelled on a visit, and the copies
people get when they lose access, are in ``services/travelers.py``.
"""
import logging

from adventures.services import travelers
from adventures.services.visited import mark_regions_for_travelers

logger = logging.getLogger(__name__)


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


def hand_over_locations(collection, user, take_uploads=False, delete_others=True):
    """
    Q33: when ``user`` stops being a member of ``collection`` (leaving, removed, or already gone, see
    ``fix_former_member_locations``), the collection gets its own copy of each location ``user`` owns
    in it, owned by its owner (``copy_location``), so nothing in it belongs to someone outside it.
    ``user`` keeps each original, only unlinked from this collection.

    The copy takes the original's place here: this collection's day-plan entries point at it, and of
    the ``handed_over_visits``, those others were on (``someone_else_on``) move to it. One ``user``
    shared with others is split: the others keep it, on the copy, and ``user`` gets their own on the
    original (``travelers._own_visit_copy``, with ``take_uploads`` as ``take_my_visits`` has it). One
    only ``user`` was on stays on the original, no longer this collection's; with ``delete_others``
    what others added to it is deleted (``others_uploads``, which the leave and remove previews
    count), otherwise it stays there. The location's photos, attachments and trails that others
    added move to the copy, still theirs; the copy gets its owner's copy of ``user``'s photos, and
    the originals stay on the original. A cover chosen from ``user``'s photos becomes the copy's
    copy of it, or none when the copy has no copy of it (an Immich photo), so the usual cover
    applies. Anyone left on the original's other visits who reached it only through this
    collection, or on a moved visit without reaching the copy, gets their own copy
    (``release_lost_access``), as unlinking does. Locks the visits at those locations first
    (``_lock_visits``). Returns how many locations were copied.
    """
    from django.contrib.contenttypes.models import ContentType
    from django.db import transaction

    from adventures.models import (
        Collection, CollectionItineraryItem, ContentAttachment, ContentImage, Location, Trail, Visit,
    )
    from adventures.services.locations import copy as copying

    with transaction.atomic():
        originals = list(Location.objects.filter(collections=collection, user=user).order_by('name', 'pk'))
        if not originals:
            return 0
        travelers._lock_visits(Visit.objects.filter(location__in=originals).values('pk'))
        location_type = ContentType.objects.get_for_model(Location)
        for original in originals:
            visits = handed_over_visits(collection, user).filter(location=original)
            # Read before anything changes: splitting takes ``user`` off the shared visits.
            staying = list(visits.exclude(someone_else_on(user)).values_list('pk', flat=True))
            moving = list(visits.filter(someone_else_on(user)).values_list('pk', flat=True))
            split = list(visits.filter(someone_else_on(user), travelers=user).order_by('pk'))
            copy = copying.copy_location(
                original, collection.user, collection=collection, name=original.name, photos_by=user
            )
            for visit in split:
                travelers._own_visit_copy(visit, original, user, take_uploads)
                travelers.detach_if_traveler(visit, user)
            # ``update`` skips ``resync_when_a_visit_moves``: safe, as the copy has the original's region
            # and city, and ``mark_regions_for_travelers(copy)`` runs below.
            Visit.objects.filter(pk__in=moving).update(location=copy)
            # Location-level photos, files and trails other people added stay theirs, on the copy.
            for model in (ContentImage, ContentAttachment):
                model.objects.filter(content_type=location_type, object_id=original.pk).exclude(user=user).update(
                    object_id=copy.pk
                )
            Trail.objects.filter(location=original).exclude(user=user).update(location=copy)
            if delete_others and staying:
                photos, attachments, activities, activity_photos = copying.others_uploads(staying, [user])
                # Row by row, so each stored file goes only when no row still uses it (``adventures.signals``).
                for rows in (activity_photos, activities, photos, attachments):
                    rows.delete()
            Visit.objects.filter(pk__in=staying, collection=collection).update(collection=None)

            items = CollectionItineraryItem.objects.filter(collection=collection)
            items.filter(logged_visit__in=staying).update(logged_visit=None)
            items.filter(content_type=location_type, object_id=original.pk).update(object_id=copy.pk)
            # Others' photos moved above, so a cover still on the original is one of ``user``'s.
            cover = original.images.filter(primary_for_collections=collection).first()
            if cover is not None:
                twin = copy.images.filter(image=cover.image.name).first() if cover.image else None
                Collection.objects.filter(pk=collection.pk).update(primary_image=twin)
            # Anyone left on the original's other visits who reached it only through here gets their
            # own copy, as unlinking does.
            travelers.release_lost_access(original, ignoring=[collection])
            # Someone on a moved visit who reaches the copy through no collection (the leaver named
            # them from another trip of theirs) gets their own copy too.
            travelers.release_lost_access(copy)
            original.collections.remove(collection)
            mark_regions_for_travelers(copy)
        return len(originals)


def hand_over_memberships(user):
    """
    Q35: before a backup restore or an account deletion clears ``user``'s data, every collection
    they are a member of keeps its copy of their locations, as when they leave
    (``hand_over_locations``, same visit and upload rules). Their membership is left alone: a
    restore keeps them in those collections, and a deleted account goes with its memberships.
    The collections are locked first, as leaving does (``still_member_of``).
    """
    from django.db import transaction

    from adventures.models import Collection

    with transaction.atomic():
        for collection in travelers.still_member_of(Collection.objects.filter(shared_with=user), user):
            hand_over_locations(collection, user)


def fix_former_member_locations():
    """
    The one-time fix for collections that already hold a location owned by someone who is neither
    their owner nor a member (they left before ``hand_over_locations``): the same move, as if they
    were leaving now, without taking their uploads out or deleting what others added to visits only
    they were on (nobody was warned). Safe to repeat: once moved, nothing is found.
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
                copied += hand_over_locations(
                    collection, get_user_model().objects.get(pk=user_id), delete_others=False
                )
        except Exception:
            logger.exception('Could not hand over the locations of user %s in collection %s', user_id, collection_id)
    return copied
