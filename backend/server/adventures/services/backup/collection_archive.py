"""One collection as a file: download it, or add it to an account."""

import json
import re
import zipfile

from .errors import BackupError
from .exporter import COLLECTION_ARCHIVE, BackupExporter
from .legacy import LEGACY_DATA_FILE, upgrade_legacy_metadata
from .members import read_data
from .restorer import (
    EXISTING_LOCATION_CHOICES,
    LINK_EXISTING_LOCATIONS,
    BackupRestorer,
    RestoreOptions,
)
from .service import DATA_FILE, ArchiveFile, build_archive, ensure_schema_supported, read_data_file


def collection_archive_filename(collection):
    # The name ends up in a Content-Disposition header, so keep it to one safe line.
    name = re.sub(r'["\r\n\\]', '', collection.name).replace(' ', '_')
    return f'collection-{name}.zip'


def export_collection_archive(user, collection):
    return ArchiveFile(
        content=build_archive(BackupExporter(user, collection)), filename=collection_archive_filename(collection)
    )


def _read_collection_data(archive):
    names = archive.namelist()
    if DATA_FILE in names:
        data = read_data_file(archive)
        if data.get('archive_kind') != COLLECTION_ARCHIVE:
            raise BackupError(
                'This file is a full backup, not a single collection. '
                'Restore it from Settings instead.'
            )
        ensure_schema_supported(data)
        return data

    if LEGACY_DATA_FILE in names:
        try:
            metadata = json.loads(read_data(archive, LEGACY_DATA_FILE).decode('utf-8'))
        except json.JSONDecodeError:
            raise BackupError('Invalid JSON in collection file')
        # Older files can be newer than this server: upgrade refuses those.
        ensure_schema_supported(metadata)
        return upgrade_legacy_metadata(metadata, archive)

    raise BackupError('Invalid collection file - missing data.json')


def _only_the_importers_own(data):
    """
    ``data`` without anything that reaches past the importer's new collection. The file may come from
    anyone, and an export never holds these (``BackupExporter``), but a file can be edited: it shares
    with nobody, publishes nothing, marks nothing visited and leaves existing visits alone.
    """
    data['visited_cities'] = data['visited_regions'] = []
    for collection in data['collections']:
        collection.update(
            visibility='private', is_public=False, members=[], shared_with_user_ids=[], guest_links=[],
        )
    for location in data.get('locations') or []:
        location.pop('travelled_copy', None)
        location.pop('travelled_from', None)
    for kind in ('locations', 'transportation', 'notes', 'checklists', 'lodging'):
        for record in data.get(kind) or []:
            record['is_public'] = False
    return data


def restore_collection_archive(upload, user, existing_locations=LINK_EXISTING_LOCATIONS):
    """
    Add the collection in a file to the user's account, next to what they already have.

    ``existing_locations`` decides what happens to a place in the file that the user already
    has: ``link`` puts the place they have into the new collection, ``create`` makes a new one.
    The new collection is private and shared with nobody, whatever the file says.
    Returns the restore result; its first collection is the new one.
    """
    if existing_locations not in EXISTING_LOCATION_CHOICES:
        raise BackupError(
            "existing_locations must be 'link' or 'create'."
        )

    with zipfile.ZipFile(upload, 'r') as archive:
        data = _read_collection_data(archive)
        if len(data.get('collections') or []) != 1:
            raise BackupError('A collection file must contain exactly one collection.')

        data = _only_the_importers_own(data)
        options = RestoreOptions(unique_collection_names=True, existing_locations=existing_locations)
        restorer = BackupRestorer(data, archive, user, options)
        with restorer.all_or_nothing():
            result = restorer.restore()
            # The restorer builds rows from the file's text (dates as strings); hand back what was stored.
            for collection in result.collections:
                collection.refresh_from_db()
            return result
