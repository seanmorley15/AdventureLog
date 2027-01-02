"""Reading files out of an uploaded archive."""

from django.conf import settings

from .errors import BackupError


def _read(archive, name, limit_mb, setting):
    info = archive.getinfo(name)  # KeyError when it is not in the archive
    if info.file_size > limit_mb * 1024 * 1024:
        raise BackupError(
            f'"{name}" in this file is larger than {limit_mb} MB. The server\'s {setting} setting can raise the limit.'
        )
    # The declared size can be false, and `archive.read` unpacks everything before it looks at it.
    # A read with a size stops there; a file that holds more than it declares raises BadZipFile.
    with archive.open(info) as member:
        return member.read(info.file_size + 1)


def read_data(archive, name):
    """The JSON of an archive. Its limit is lower because parsing takes many times its size in memory."""
    return _read(archive, name, settings.BACKUP_DATA_MAX_MB, 'BACKUP_DATA_MAX_MB')


def read_file(archive, name):
    """A photo, attachment or track of an archive. Raises ``KeyError`` when it is missing."""
    return _read(archive, name, settings.BACKUP_FILE_MAX_MB, 'BACKUP_FILE_MAX_MB')
