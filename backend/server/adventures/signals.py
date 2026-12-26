import logging

from django.db.models.signals import m2m_changed, post_delete, post_save, pre_delete
from django.dispatch import receiver
from django.contrib.contenttypes.models import ContentType

from worldtravel.signals import explaining_visits

from adventures.models import (
    Activity,
    Checklist,
    Collection,
    CollectionInvite,
    CollectionItineraryItem,
    ContentAttachment,
    ContentImage,
    Location,
    Lodging,
    Note,
    Transportation,
    Visit,
)

logger = logging.getLogger(__name__)


@receiver(m2m_changed, sender=Collection.shared_with.through)
def sync_collection_members(sender, instance, action, pk_set=None, **kwargs):
    """
    Keep one CollectionMember role row per shared_with user.

    Linking a location to a collection no longer changes ``location.is_public``,
    and publishing a collection no longer changes its children.
    """
    if not isinstance(instance, Collection):
        return
    from adventures.models import CollectionMember

    if action == 'post_add' and pk_set:
        CollectionMember.objects.bulk_create(
            [CollectionMember(collection=instance, user_id=pk) for pk in pk_set],
            ignore_conflicts=True,
        )
    elif action == 'post_remove' and pk_set:
        CollectionMember.objects.filter(collection=instance, user_id__in=pk_set).delete()
    elif action == 'post_clear':
        CollectionMember.objects.filter(collection=instance).delete()


def _remove_collection_itinerary_items_on_object_delete(sender, instance, **kwargs):
    """
    When something an itinerary item can point at is deleted, remove the items that
    refer to it through the GenericForeignKey (matched by ContentType and object_id).
    """
    CollectionItineraryItem.objects.filter(
        content_type=ContentType.objects.get_for_model(sender),
        object_id=instance.pk,
    ).delete()


# The records CollectionItineraryItem.item can refer to (see CONTENT_MODELS in the itinerary view).
for _model in (Location, Visit, Lodging, Transportation, Note, Checklist):
    post_delete.connect(
        _remove_collection_itinerary_items_on_object_delete,
        sender=_model,
        dispatch_uid=f'remove_itinerary_items_{_model.__name__}',
    )


def _delete_file_when_unreferenced(model, field_name, file):
    """
    Remove a stored file once no row of ``model`` uses it, after the delete commits.
    Rows can share one file (a duplicated place, a traveler's copy), so the file stays while any
    remains. Never call ``FieldFile.delete`` on these fields: delete the row and let this run.
    """
    if not file or not file.name:
        return
    from adventures.tasks import delete_stored_file

    # Queued in the deleting transaction: a rolled-back delete queues nothing, and a failed
    # storage call is retried instead of leaving the file behind.
    delete_stored_file.defer(model_label=model._meta.label, field_name=field_name, name=file.name)


@receiver(post_delete, sender=CollectionInvite)
def _clear_invite_notification(sender, instance, **kwargs):
    # However the invitation went (answered, withdrawn, collection or person deleted), so did its notice.
    from adventures.services.notifications import clear_invite_notification

    clear_invite_notification(instance.collection_id, instance.invited_user_id)


@receiver(post_delete, sender=ContentImage)
def _delete_image_file(sender, instance, **kwargs):
    _delete_file_when_unreferenced(ContentImage, 'image', instance.image)


@receiver(post_delete, sender=ContentAttachment)
def _delete_attachment_file(sender, instance, **kwargs):
    _delete_file_when_unreferenced(ContentAttachment, 'file', instance.file)


@receiver(post_delete, sender=Activity)
def _delete_activity_gpx_file(sender, instance, **kwargs):
    _delete_file_when_unreferenced(Activity, 'gpx_file', instance.gpx_file)


@receiver(post_save, sender=Visit)
def default_visit_traveler(sender, instance, created, raw=False, **kwargs):
    """A new visit counts for the location owner until travelers are set explicitly."""
    if not created or raw:
        return
    from adventures.services.travelers import ensure_default_traveler

    ensure_default_traveler(instance)


@receiver(m2m_changed, sender=Visit.travelers.through)
def clear_notifications_when_a_traveler_leaves(sender, instance, action, reverse=False, pk_set=None, **kwargs):
    """Someone no longer on a visit has nothing left to be told about it."""
    from adventures.services.notifications import clear_visit_notifications

    if action == 'pre_clear' and not reverse:
        clear_visit_notifications([instance.pk], instance.travelers.values_list('pk', flat=True))
    elif action == 'pre_clear':
        clear_visit_notifications(instance.visits_traveled.values_list('pk', flat=True), [instance.pk])
    elif action == 'post_remove' and pk_set:
        if reverse:
            clear_visit_notifications(pk_set, [instance.pk])
        else:
            clear_visit_notifications([instance.pk], pk_set)


@receiver(m2m_changed, sender=Visit.travelers.through)
def clear_removals_when_a_traveler_is_back(sender, instance, action, reverse=False, pk_set=None, **kwargs):
    """Back on a visit: an earlier "you were taken off it" is out of date."""
    if action == 'post_add' and pk_set:
        from adventures.services.notifications import clear_visit_notifications

        if reverse:
            clear_visit_notifications(pk_set, [instance.pk], removals=True)
        else:
            clear_visit_notifications([instance.pk], pk_set, removals=True)


@receiver(pre_delete, sender=Visit)
def remember_travelers_of_a_visit_being_deleted(sender, instance, **kwargs):
    """Read who travelled while the rows still exist, so the cleanup can look them up by recipient."""
    try:
        instance._traveler_ids_for_cleanup = list(instance.travelers.values_list('pk', flat=True))
    except Exception:  # pragma: no cover - never break a delete
        logger.exception('Could not read travelers of visit %s', instance.pk)
        instance._traveler_ids_for_cleanup = []


@receiver(post_delete, sender=Visit)
def clear_notifications_of_a_deleted_visit(sender, instance, **kwargs):
    """Notifications are only sent to people who were travelers, so those are the only recipients to look at."""
    from adventures.services.notifications import clear_visit_notifications

    clear_visit_notifications([instance.pk], getattr(instance, '_traveler_ids_for_cleanup', []))


# ---------------------------------------------------------------------------
# World Travel follows visits (Q6): whatever may stop a visit explaining a region or city queues a
# re-sync of the visited regions of everyone it concerns. Adding is done where visits are marked.
# ---------------------------------------------------------------------------


@receiver(post_delete, sender=Visit)
def resync_when_a_visit_goes(sender, instance, **kwargs):
    """A deleted visit (also when its location goes) explains nothing for anyone who was on it."""
    from adventures.services.visited import queue_visited_sync

    queue_visited_sync(getattr(instance, '_traveler_ids_for_cleanup', []))


@receiver(m2m_changed, sender=Visit.travelers.through)
def resync_when_a_traveler_comes_off(sender, instance, action, reverse=False, pk_set=None, **kwargs):
    """Someone taken off a visit (leaving, removed, detached) no longer has it explain anything."""
    from adventures.services.visited import queue_visited_sync

    if action == 'pre_clear':
        instance._cleared_traveler_ids = [instance.pk] if reverse else list(
            instance.travelers.values_list('pk', flat=True)
        )
    elif action == 'post_clear':
        queue_visited_sync(getattr(instance, '_cleared_traveler_ids', []))
    elif action == 'post_remove' and pk_set:
        queue_visited_sync([instance.pk] if reverse else pk_set)


@receiver(post_save, sender=Visit)
def resync_when_a_visit_moves(sender, instance, created, raw=False, **kwargs):
    """New dates (it may not have started yet) or another place: its travelers are synced again."""
    from adventures.models.location import visit_counted_key
    from adventures.services.visited import queue_visited_sync

    key = visit_counted_key(instance)
    if created or raw:
        instance._counted_key = key
        return
    if key is not None and key == getattr(instance, '_counted_key', None):
        return
    instance._counted_key = key
    queue_visited_sync(instance.travelers.values_list('pk', flat=True))


@receiver(post_save, sender=Location)
def resync_when_a_location_moves(sender, instance, created, raw=False, **kwargs):
    """A place in another region or city (its pin moved): everyone who went there is synced again."""
    from adventures.models.location import location_place_key
    from adventures.services.visited import location_traveler_ids, queue_visited_sync

    key = location_place_key(instance)
    before = getattr(instance, '_place_key', None)
    instance._place_key = key
    if created or raw or key is None or before is None or key == before:
        return
    queue_visited_sync(location_traveler_ids(instance.pk))


@receiver(explaining_visits)
def visits_behind_a_visited_place(sender, user_id, region_id=None, city_id=None, **kwargs):
    """World Travel asks which of a person's visits make a region or city visited (Q22)."""
    from adventures.services.visited import visits_explaining

    return visits_explaining(user_id, region_id=region_id, city_id=city_id)
