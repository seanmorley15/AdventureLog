"""Storing the files of an archive, for ``restorer.BackupRestorer``."""

import logging
from contextlib import contextmanager

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction

from adventures.services.media_quota import (
    enforce_media_storage_limit, get_media_storage_limit_bytes, get_user_media_usage, lock_media_storage, zip_media_bytes,
)

from .errors import BackupError
from .members import read_file

logger = logging.getLogger(__name__)

# Photos are saved again as WebP, which can make one slightly larger. This much over the limit is
# fine, so the backup of a full account still restores.
ROOM_FOR_RESAVED_PHOTOS = 1.1


def _allowed(validate_name, filename):
    """Whether a model's file type check accepts this name. Creating a row directly skips the check."""
    try:
        validate_name(ContentFile(b'', name=filename))
    except ValidationError:
        return False
    return True


class FileRestore:
    """
    Each file of the archive is stored once: records that list the same file share it, as copied
    places do. So a restore never stores more than the archive holds, which is what is checked
    against the user's storage limit.
    """

    def _start_files(self):
        self.stored = {}         # archive member -> name in storage
        self.stored_bytes = 0
        self.room = None         # most bytes this restore may store; None without a limit

    @contextmanager
    def all_or_nothing(self):
        """One transaction; when it fails, the files stored so far are deleted too."""
        try:
            with transaction.atomic():
                lock_media_storage(self.user)
                yield
        except Exception:
            for name in self.stored.values():
                try:
                    default_storage.delete(name)
                except Exception:
                    logger.exception('Could not delete %s after a failed restore', name)
            raise

    def _check_storage(self):
        """Refuse an archive that does not fit next to what the user has now."""
        allowed, details = enforce_media_storage_limit(self.user, zip_media_bytes(self.archive))
        if not allowed:
            raise BackupError('Media storage limit exceeded', status=413, extra=details)
        limit = get_media_storage_limit_bytes()
        if limit:
            self.room = limit * ROOM_FOR_RESAVED_PHOTOS - get_user_media_usage(self.user)['total_bytes']

    def _remember_file(self, member, field_file):
        """Note a file just stored. A tiny picture can grow a lot when saved, so its stored size counts."""
        self.stored[member] = field_file.name
        if self.room is None:
            return
        self.stored_bytes += field_file.size
        if self.stored_bytes > self.room:
            raise BackupError('Media storage limit exceeded', status=413)

    def _restore_file(self, record, field, folder, filename, validate_name):
        """
        Put an archive's file on an unsaved ``record``. Returns False when it is missing, or is a
        type that cannot be uploaded either (counted in ``files_skipped``).
        """
        if not _allowed(validate_name, filename):
            self.summary['files_skipped'] += 1
            return False
        member = f'{folder}/{filename}'
        if member in self.stored:
            setattr(record, field, self.stored[member])
            return True
        try:
            content = read_file(self.archive, member)
        except KeyError:
            return False
        field_file = getattr(record, field)
        field_file.save(filename, ContentFile(content), save=False)
        self._remember_file(member, field_file)
        return True
