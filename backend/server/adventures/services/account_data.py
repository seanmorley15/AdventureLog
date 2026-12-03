"""Removing everything a user has in the adventures app."""

from adventures.models import (
    Activity, Category, Checklist, ChecklistItem, Collection, CollectionItineraryItem,
    ContentAttachment, ContentImage, Location, Lodging, Note, Trail, Transportation,
)
from adventures.services import travelers
from worldtravel.models import VisitedCity, VisitedRegion


def clear_user_adventure_data(user) -> None:
    """Remove all adventure and world-travel data owned by the user."""
    # Everyone else who travelled to a place that goes keeps their history as a copy: other people's
    # places in this user's collections (when nothing else reaches them), and every place of this user's,
    # whichever collections hold it. Done first: the places and collections are deleted below.
    travelers.carry_out(travelers.account_release_plan(user))
    CollectionItineraryItem.objects.filter(collection__user=user).delete()

    # Files are never deleted here directly: each row delete queues the refcounted clean-up
    # (adventures.signals), which keeps a file another row still uses and runs only on commit.
    for image in ContentImage.objects.filter(user=user):
        image.delete()

    for attachment in ContentAttachment.objects.filter(user=user):
        attachment.delete()

    Activity.objects.filter(user=user).delete()
    Trail.objects.filter(user=user).delete()
    ChecklistItem.objects.filter(user=user).delete()
    Checklist.objects.filter(user=user).delete()
    Note.objects.filter(user=user).delete()
    Transportation.objects.filter(user=user).delete()
    Lodging.objects.filter(user=user).delete()
    Location.objects.filter(user=user).delete()
    Collection.objects.filter(user=user).delete()
    Category.objects.filter(user=user).delete()
    VisitedCity.objects.filter(user=user).delete()
    VisitedRegion.objects.filter(user=user).delete()
