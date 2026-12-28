"""Reading files out of an uploaded archive."""

from django.conf import settings

from .errors import BackupError


def _read(archive, name, limit_mb, setting):
    info = archive.getinfo(name)  # KeyError when it is not in the archive
    # zipfile never returns more than this size, whatever the compressed data holds.
    if info.file_size > limit_mb * 1024 * 1024:
        raise BackupError(
            f'"{name}" in this file is larger than {limit_mb} MB. The server\'s {setting} setting can raise the limit.'
        )
    return archive.read(info)


def read_data(archive, name):
    """The JSON of an archive. Its limit is lower because parsing takes many times its size in memory."""
    return _read(archive, name, settings.BACKUP_DATA_MAX_MB, 'BACKUP_DATA_MAX_MB')


def read_file(archive, name):
    """A photo, attachment or track of an archive. Raises ``KeyError`` when it is missing."""
    return _read(archive, name, settings.BACKUP_FILE_MAX_MB, 'BACKUP_FILE_MAX_MB')
