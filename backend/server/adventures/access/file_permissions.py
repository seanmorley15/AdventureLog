from adventures.models import Activity, Collection, ContentAttachment, ContentImage, Visit
from adventures.access.audience import is_member
from core.visibility import can_read_published
from adventures.services.day_plan.files import activity_collection, image_day_collection
import posixpath

PUBLIC_MEDIA_PATHS = ('profile-pics/', 'flags/')
PROTECTED_MEDIA_PATHS = ('images/', 'attachments/', 'activities/')


def normalize_media_request_path(path):
    if not path or '\x00' in path:
        return None

    normalized = posixpath.normpath(path)
    if normalized in ('.', '..') or normalized.startswith('../') or normalized.startswith('/'):
        return None

    return normalized


def is_public_media_path(path):
    return path.startswith(PUBLIC_MEDIA_PATHS)


def is_protected_media_path(path):
    return path.startswith(PROTECTED_MEDIA_PATHS)


def _authenticated(user):
    return user is not None and getattr(user, 'is_authenticated', False)


def _published_collection(collection, user, story_group=None):
    """A public or unlisted story (or a signed-in one, for a signed-in reader), with ``story_group`` on."""
    published = (
        (collection.visibility == Collection.Visibility.SIGNED_IN and _authenticated(user))
        or (
            collection.visibility in (Collection.Visibility.PUBLIC, Collection.Visibility.UNLISTED)
            and can_read_published(user)
        )
    )
    return published and (story_group is None or collection.story_group(story_group))


def _collection_allows(collection, user, request=None, story_group=None):
    """
    Members and guest links read every file. A reader of a public or unlisted
    story reads photos, and reads attachments or GPX only when that group is on.
    Unlisted media has no secret in its URL; the file names are random.
    """
    if collection is None:
        return False
    if _authenticated(user) and is_member(user, collection):
        return True
    if request is not None and is_member(request, collection):
        return True
    return _published_collection(collection, user, story_group)


def _published_location(location, user, story_group=None):
    """A place readable without being its owner or a member: public, or in a published story."""
    if getattr(location, 'is_public', False) and can_read_published(user):
        return True
    return any(_published_collection(collection, user, story_group) for collection in location.collections.all())


def _check_content_object_permission(content_object, user, request=None, story_group=None):
    """Check if the requester may read a file attached to ``content_object``."""
    # A visit's files follow its location, for the people who may see that visit
    # (``services.visit_access``); anyone else reads them only the public way.
    if isinstance(content_object, Visit):
        from adventures.services.visit_access import visit_visible

        location = content_object.location
        if location is None:
            return False
        if not visit_visible(request if request is not None else user, content_object):
            return _published_location(location, user, story_group)
        content_object = location

    # Check if user owns the content object
    if _authenticated(user) and getattr(content_object, 'user', None) == user:
        return True

    published = getattr(content_object, 'is_public', False) and can_read_published(user)

    # A location's own public flag publishes its files, as before.
    if hasattr(content_object, 'collections'):
        if published:
            return True
        return any(
            _collection_allows(collection, user, request, story_group)
            for collection in content_object.collections.all()
        )

    # Lodging, transport, and notes in a collection follow that collection, not their own flag.
    collection = getattr(content_object, 'collection', None)
    if collection is not None:
        return _collection_allows(collection, user, request, story_group)
    return bool(published)


def can_read_content_image(content_image, user, request=None):
    """
    Whether the requester may read this photo's file: the owner, collection members and
    guest links, and readers of a public or unlisted story. Protected media and the
    Immich proxy both ask this, so a photo is readable the same way wherever it is served.
    """
    day_collection = image_day_collection(content_image)
    if day_collection is not None:
        return _collection_allows(day_collection, user, request)
    content_object = content_image.content_object
    return bool(content_object and _check_content_object_permission(content_object, user, request))


def check_file_permission(fileId, user, mediaType, request=None):
    if mediaType not in PROTECTED_MEDIA_PATHS:
        return False
    if mediaType == 'images/':
        image_path = f"images/{fileId}"
        # Use filter() instead of get() to handle multiple ContentImage entries
        # pointing to the same file (e.g. after location duplication)
        content_images = list(ContentImage.objects.filter(image=image_path))
        if not content_images:
            return False
        # Grant access if ANY associated content object permits it.
        return any(can_read_content_image(content_image, user, request) for content_image in content_images)
    elif mediaType == 'attachments/':
        # Several attachments can share one file (a copy keeps the original's), like images.
        attachments = ContentAttachment.objects.filter(file=f"attachments/{fileId}")
        return any(
            attachment.content_object is not None
            and _check_content_object_permission(attachment.content_object, user, request, story_group='attachments')
            for attachment in attachments
        )
    elif mediaType == 'activities/':
        activity_path = f"activities/{fileId}"
        activities = list(Activity.objects.filter(gpx_file=activity_path).select_related('visit'))
        if not activities:
            return False
        for activity in activities:
            if activity.visit_id:
                if activity.visit and _check_content_object_permission(activity.visit, user, request, story_group='gpx'):
                    return True
                continue
            if _collection_allows(activity_collection(activity), user, request, story_group='gpx'):
                return True
        return False
    return False


def is_day_owned_media(file_id, media_type):
    """
    True when every row for this file is a day-owned activity or photo.

    A denied request for that file is 404, including for a public collection.
    A location GPX that shares nothing with a day file keeps today's response.
    """
    if media_type == 'activities/':
        activities = list(Activity.objects.filter(gpx_file=f'activities/{file_id}'))
        return bool(activities) and all(activity.visit_id is None for activity in activities)
    if media_type == 'images/':
        images = list(ContentImage.objects.filter(image=f'images/{file_id}'))
        return bool(images) and all(image_day_collection(image) is not None for image in images)
    return False
