from contextlib import contextmanager

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import connection, transaction

from adventures.models import Activity, ContentAttachment, ContentImage
from core.errors import ServiceError


class MediaQuotaExceeded(ServiceError):
    """An upload that would take the owner over their storage limit. ``extra`` has the numbers."""

    status = 413
    code = 'media_quota_exceeded'


def get_media_storage_limit_bytes():
    limit = getattr(settings, 'MEDIA_STORAGE_LIMIT_BYTES', 0) or 0
    return limit if limit > 0 else None


def get_uploaded_file_size(file_obj):
    if not file_obj:
        return 0
    size = getattr(file_obj, 'size', None)
    if size is None:
        try:
            size = len(file_obj)
        except TypeError:
            size = 0
    return size or 0


def _sum_storage_sizes(names):
    total = 0
    for name in names:
        if not name:
            continue
        try:
            total += default_storage.size(name)
        except (OSError, ValueError, FileNotFoundError):
            continue
    return total


def _names(model, field, user):
    """Storage names in ``field`` on the user's rows. Rows sharing one file give it once."""
    return set(model.objects.filter(user=user).exclude(**{field: ''}).values_list(field, flat=True)) - {None}


def get_user_media_usage(user, exclude_names=None):
    exclude_names = set(filter(None, exclude_names or []))
    names = {
        'images': _names(ContentImage, 'image', user),
        'attachments': _names(ContentAttachment, 'file', user),
        'activities': _names(Activity, 'gpx_file', user),
        'profile_pics': {user.profile_pic.name} if user.profile_pic and user.profile_pic.name else set(),
    }

    usage = {'total_bytes': 0}
    for kind, stored in names.items():
        stored -= exclude_names
        usage[f'{kind}_bytes'] = _sum_storage_sizes(stored)
        usage[f'{kind}_files'] = len(stored)
        usage['total_bytes'] += usage[f'{kind}_bytes']
    return usage


def enforce_media_storage_limit(user, incoming_bytes, exclude_names=None):
    limit = get_media_storage_limit_bytes()
    if not limit:
        return True, None

    usage = get_user_media_usage(user, exclude_names=exclude_names)
    projected = usage["total_bytes"] + max(incoming_bytes, 0)

    if projected > limit:
        return False, {
            "limit_bytes": limit,
            "current_bytes": usage["total_bytes"],
            "incoming_bytes": incoming_bytes,
        }

    return True, None


def zip_media_bytes(zip_file):
    """Uncompressed size of the files a backup zip can restore: everything but its own data file."""
    return sum(
        info.file_size
        for info in zip_file.infolist()
        if not info.is_dir() and info.filename not in ('data.json', 'metadata.json')
    )


def user_content_media_names(user):
    """Storage names of the user's photos, attachments and activity tracks."""
    return _names(ContentImage, 'image', user) | _names(ContentAttachment, 'file', user) | _names(Activity, 'gpx_file', user)


def ensure_media_storage_available(user, incoming_bytes, exclude_names=None):
    """Raise ``MediaQuotaExceeded`` when ``incoming_bytes`` more would exceed the user's limit."""
    allowed, details = enforce_media_storage_limit(user, incoming_bytes, exclude_names=exclude_names)
    if not allowed:
        raise MediaQuotaExceeded('Media storage limit exceeded.', extra=details)


# First key of the advisory lock below, so it never meets a lock taken for something else.
_STORAGE_LOCK = 5150


def lock_media_storage(user):
    """
    Make anything else storing files for ``user`` wait until this transaction ends, so two uploads
    at once cannot both be measured before either is saved. Not needed without a limit.
    """
    if get_media_storage_limit_bytes():
        with connection.cursor() as cursor:
            cursor.execute('SELECT pg_advisory_xact_lock(%s, %s)', [_STORAGE_LOCK, user.pk])


@contextmanager
def media_storage_room(user, incoming_bytes, exclude_names=None):
    """
    Save a new file of ``user`` inside this block: it raises ``MediaQuotaExceeded`` when
    ``incoming_bytes`` more would exceed their limit, and keeps their other uploads waiting until the
    file is saved.
    """
    with transaction.atomic():
        lock_media_storage(user)
        ensure_media_storage_available(user, incoming_bytes, exclude_names=exclude_names)
        yield


def incoming_bytes_for_names(user, names):
    """
    What sharing the stored files ``names`` with ``user`` would add to their usage: the sizes of
    the names their records don't use yet, each counted once. A missing file adds 0.
    """
    return _sum_storage_sizes(set(filter(None, names)) - user_content_media_names(user))


def ensure_room_for_names(user, names):
    """
    Raise ``MediaQuotaExceeded`` when sharing the stored files ``names`` with ``user`` would take
    them over their limit. Files they already hold add nothing, and a copy that adds nothing is never refused.
    """
    if not get_media_storage_limit_bytes():
        return
    incoming = incoming_bytes_for_names(user, names)
    if incoming:
        ensure_media_storage_available(user, incoming)
