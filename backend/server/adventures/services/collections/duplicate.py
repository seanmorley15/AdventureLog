"""Copying a collection and what belongs to it."""

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from adventures.services.locations.copy import ACTIVITY_LINKS
from adventures.models import (
    Activity, Checklist, ChecklistItem, Collection, CollectionItineraryDay, CollectionItineraryItem,
    ContentAttachment, ContentImage, Lodging, Note, Trail, Transportation,
)


def _read_file(field):
    """The bytes of a stored file, closing it afterwards."""
    try:
        field.open('rb')
        return field.read()
    finally:
        try:
            field.close()
        except Exception:
            pass


def _file_copy(field, fallback):
    """A new file holding the bytes of a stored one, named like it."""
    return ContentFile(_read_file(field), name=(field.name or '').split('/')[-1] or fallback)


def _copy_image(image, user, target):
    """A new photo of ``target`` from an existing one: the file is copied, an Immich photo is referenced."""
    if image.image:
        copy = ContentImage(
            user=user,
            image=_file_copy(image.image, 'image.webp'),
            immich_id=None,
            is_primary=image.is_primary,
        )
    else:
        copy = ContentImage(user=user, immich_id=image.immich_id, is_primary=image.is_primary)
    copy.content_object = target
    copy.save()
    return copy


def copy_attachment(attachment, user, target):
    """A new attachment of ``target`` from an existing one, with its own copy of the file."""
    copy = ContentAttachment(
        user=user,
        file=_file_copy(attachment.file, 'attachment'),
        name=attachment.name,
    )
    copy.content_object = target
    copy.save()
    return copy


def _copy_images(source, target, user):
    """Photos of one record, for another."""
    for image in source.images.all():
        _copy_image(image, user, target)


def _copy_media(source, target, user):
    """Photos and attachments of one record, for another."""
    _copy_images(source, target, user)

    for attachment in source.attachments.all():
        copy_attachment(attachment, user, target)


def _copy_records(original, copy, user):
    """Transport, notes, lodging and checklists. Returns ``{original id: copy id}`` for relinking placements."""
    id_map = {}

    for item in Transportation.objects.filter(collection=original):
        new_item = Transportation.objects.create(
            user=user, collection=copy, type=item.type, name=item.name, description=item.description,
            rating=item.rating, price=item.price, link=item.link, date=item.date, end_date=item.end_date,
            start_timezone=item.start_timezone, end_timezone=item.end_timezone,
            flight_number=item.flight_number, from_location=item.from_location, origin=item.origin,
            destination=item.destination, start_code=item.start_code, end_code=item.end_code,
            to_location=item.to_location, is_public=item.is_public,
        )
        id_map[item.id] = new_item.id
        _copy_media(item, new_item, user)

    for item in Note.objects.filter(collection=original):
        new_item = Note.objects.create(
            user=user, collection=copy, name=item.name, content=item.content, links=item.links,
            date=item.date, is_public=item.is_public, is_private=item.is_private,
        )
        id_map[item.id] = new_item.id
        _copy_media(item, new_item, user)

    for item in Lodging.objects.filter(collection=original):
        new_item = Lodging.objects.create(
            user=user, collection=copy, name=item.name, type=item.type, description=item.description,
            rating=item.rating, link=item.link, check_in=item.check_in, check_out=item.check_out,
            timezone=item.timezone, reservation_number=item.reservation_number, price=item.price,
            coordinates=item.coordinates, location=item.location, is_public=item.is_public,
        )
        id_map[item.id] = new_item.id
        _copy_media(item, new_item, user)

    for checklist in Checklist.objects.filter(collection=original):
        new_checklist = Checklist.objects.create(
            user=user, collection=copy, name=checklist.name, date=checklist.date, is_public=checklist.is_public,
        )
        id_map[checklist.id] = new_checklist.id
        for entry in checklist.checklistitem_set.all():
            ChecklistItem.objects.create(
                user=user, checklist=new_checklist, name=entry.name,
                is_checked=entry.is_checked, is_private=entry.is_private,
            )

    return id_map


def _fields(record, skip):
    """A record's own field values, for building a copy, without the ones in ``skip``."""
    return {
        field.attname: getattr(record, field.attname)
        for field in type(record)._meta.concrete_fields
        if field.name not in skip
    }


def _copy_day_files(original, copy, days, user):
    """
    Trails and activities on the days and in Ideas, with their photos and tracks. An activity's
    trail is relinked to the copied trail (unlinked if its trail was not copied). Activities
    logged on a visit stay with the original, and a copied day activity is not marked logged.
    """
    def parent(record):
        if record.day_id:
            return {'day': days[record.day_id]}
        return {'collection': copy}

    trails = {}
    for trail in Trail.objects.filter(Q(day__collection=original) | Q(collection=original)):
        new_trail = Trail(user=user, **parent(trail), **_fields(trail, {'id', 'user', 'location', 'day', 'collection'}))
        new_trail.save()
        trails[trail.id] = new_trail
        _copy_images(trail, new_trail, user)

    for activity in Activity.objects.filter(Q(day__collection=original) | Q(collection=original)):
        new_activity = Activity(
            user=user, trail=trails.get(activity.trail_id), **parent(activity), **_fields(activity, ACTIVITY_LINKS)
        )
        if activity.gpx_file:
            new_activity.gpx_file = _file_copy(activity.gpx_file, 'track.gpx')
        new_activity.save()
        _copy_images(activity, new_activity, user)


def _copy_day_plan(original, copy, id_map, user, skipped_locations=()):
    """
    Days with their photos, trails and activities, and placements. Logged visits stay with the
    original; stops at ``skipped_locations`` are left out.
    """
    days = {}
    for day in CollectionItineraryDay.objects.filter(collection=original):
        days[day.id] = CollectionItineraryDay.objects.create(
            collection=copy, index=day.index, date=day.date, name=day.name, description=day.description,
        )
        _copy_images(day, days[day.id], user)
    _copy_day_files(original, copy, days, user)

    for item in CollectionItineraryItem.objects.filter(collection=original).select_related('content_type'):
        if item.content_type.model == 'location' and item.object_id in skipped_locations:
            continue
        CollectionItineraryItem.objects.create(
            collection=copy,
            content_type=item.content_type,
            # A copied record is placed in the copy; a linked place is shared with the original.
            object_id=id_map.get(item.object_id, item.object_id),
            day=days.get(item.day_id),
            date=item.date,
            is_global=item.is_global,
            order=item.order,
            span_end_index=item.span_end_index,
            is_optional=item.is_optional,
            start_time=item.start_time,
            end_time=item.end_time,
            timezone=item.timezone,
        )


@transaction.atomic
def duplicate_collection(original, user):
    """
    Copy a collection as a new private one named "Copy of ...".

    Places are linked to the copy, not cloned, and only the ones ``user`` owns: the copy has no
    members, so a member's place could not be in it (a place's owner must own or belong to each
    collection holding it). Their stops are left out of the day plan too. Transport, notes,
    checklists and lodging are copied with their photos and attachments, as are the days' and Ideas photos
    and the trails and activities on the days and in Ideas (with their photos and tracks); the day
    plan is rebuilt over the copies. Every copy and copied file belongs to ``user``. Sharing, guest
    links, comments and logged visits are left behind.
    """
    copy = Collection.objects.create(
        user=user,
        name=f'Copy of {original.name}',
        description=original.description,
        link=original.link,
        is_public=False,
        is_archived=False,
        start_date=original.start_date,
        end_date=original.end_date,
        type=original.type,
        timezone=original.timezone,
    )

    linked_locations = list(original.locations.filter(user=user))
    if linked_locations:
        copy.locations.set(linked_locations)
    skipped = set(original.locations.exclude(user=user).values_list('pk', flat=True))

    # The cover is copied so it belongs to the new collection and its permissions.
    if original.primary_image:
        copy.primary_image = _copy_image(original.primary_image, user, copy)
        copy.save(update_fields=['primary_image'])

    # Ideas photos: the collection's own photos besides the cover (copied above).
    photos = ContentImage.objects.filter(content_type=ContentType.objects.get_for_model(Collection), object_id=original.pk)
    for image in photos.exclude(pk=original.primary_image_id):
        _copy_image(image, user, copy)

    _copy_day_plan(original, copy, _copy_records(original, copy, user), user, skipped)
    return copy
