"""An archive that declares a small size but unpacks to a large one."""

import io
import struct
import tracemalloc
import zipfile

from django.test import SimpleTestCase

from adventures.services.activities.readers import kml
from adventures.services.activities.errors import UnreadableTrackError
from adventures.services.backup.members import read_data

REAL_SIZE = 60 * 1024 * 1024


def lying_zip(name):
    """``name`` holds 60 MB of zeros, and both headers say it is 10 bytes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(name, b'\0' * REAL_SIZE)
    data = buffer.getvalue()
    size = struct.pack('<L', REAL_SIZE)
    assert data.count(size) == 2
    return io.BytesIO(data.replace(size, struct.pack('<L', 10)))


class LyingArchiveTests(SimpleTestCase):
    def assert_small(self, read, error):
        tracemalloc.start()
        try:
            with self.assertRaises(error):
                read()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        self.assertLess(peak, REAL_SIZE // 4)

    def test_backup_data_is_not_unpacked_past_its_declared_size(self):
        with zipfile.ZipFile(lying_zip('data.json')) as archive:
            self.assert_small(lambda: read_data(archive, 'data.json'), zipfile.BadZipFile)

    def test_kmz_is_not_unpacked_past_its_declared_size(self):
        kmz = lying_zip('doc.kml')
        self.assert_small(lambda: kml.read(kmz), UnreadableTrackError)
