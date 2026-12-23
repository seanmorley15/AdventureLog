"""Removing everything a user has in the adventures app."""

from django.contrib.contenttypes.models import ContentType
from django.db.models import Q

from adventures.models import (
    Activity, Category, Checklist, ChecklistItem, Collection, CollectionItineraryItem,
    ContentAttachment, ContentImage, Location, Lodging, Note, Trail, Transportation,
)
from adventures.services import hand_over, travelers
from worldtravel.models import VisitedCity, VisitedRegion


def clear_user_adventure_data(user, restoring=False) -> None:
    """
    Remove the user's adventure and world-travel data, for an account deletion or, with
    ``restoring``, before a backup restore replaces it.

    Q35: first every collection they are a member of keeps its copy of their locations, as when
    they leave (``hand_over.hand_over_memberships``). A restore replaces only what a backup holds:
    their collections, the locations they own, and what hangs off those (deleted with them), and
    their lodging, transport, notes and checklists outside other people's collections. What they
    added to other people's collections and records stays, and the restore does not bring it back a
    second time. An account deletion removes those additions too.
    """
    hand_over.hand_over_memberships(user)
    # Everyone else who travelled to a place that goes keeps their history as a copy: other people's
    # places in this user's collections (when nothing else reaches them), and every place of this user's,
    # whichever collections hold it. Done first: the places and collections are deleted below.
    travelers.carry_out(travelers.account_release_plan(user))
    CollectionItineraryItem.objects.filter(collection__user=user).delete()

    # Files are never deleted here directly: each row delete, cascades included, queues the refcounted
    # clean-up (adventures.signals), which keeps a file another row still uses and runs only on commit.
    if restoring:
        outside_others_collections = Q(collection__isnull=True) | Q(collection__user=user)
        for model in (Checklist, Note, Transportation, Lodging):
            model.objects.filter(user=user).filter(outside_others_collections).delete()
    else:
        for image in ContentImage.objects.filter(user=user):
            image.delete()

        for attachment in ContentAttachment.objects.filter(user=user):
            attachment.delete()

        Activity.objects.filter(user=user).delete()
        Trail.objects.filter(user=user).delete()
        ChecklistItem.objects.filter(user=user).delete()
        for model in (Checklist, Note, Transportation, Lodging):
            model.objects.filter(user=user).delete()

    # Ideas photos hang off the collection itself, which does not take them with it: everyone's go
    # with the collection, as everything else in it does.
    ContentImage.objects.filter(
        content_type=ContentType.objects.get_for_model(Collection),
        object_id__in=Collection.objects.filter(user=user).values('id'),
    ).delete()
    Location.objects.filter(user=user).delete()
    Collection.objects.filter(user=user).delete()
    Category.objects.filter(user=user).delete()
    VisitedCity.objects.filter(user=user).delete()
    VisitedRegion.objects.filter(user=user).delete()
