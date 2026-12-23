"""
Q35: restoring a backup works like leaving the trips you are a member of, without leaving them.
Each of those trips keeps a copy of your locations, with its stops and other people's visits
(``hand_over.hand_over_locations``), and what you added to other people's trips and records stays.
The restore replaces only what the backup holds, so nothing of that comes back a second time.
"""
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile

from adventures.models import Activity, ContentImage, Location, Lodging, Note
from adventures.services.day_plan import get_day_by_index, place_object
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june


class RestoreLikeLeavingTests(TempMedia, TravelerTestBase):
    """The editor is a member of the owner's trip, Lofoten."""

    def _backup_and_restore(self, user):
        self.as_user(user)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        upload = SimpleUploadedFile('backup.zip', response.content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

    def test_restore_keeps_trip_copy_of_member_locations(self):
        cabin = Location.objects.create(user=self.editor, name='Cabin')
        cabin.collections.add(self.trip)
        location_type = ContentType.objects.get_for_model(Location)
        stop, _ = place_object(self.trip, location_type, cabin.id, day=get_day_by_index(self.trip, 2))
        owners_visit = self.visit([self.owner], start=june(2), location=cabin)

        self._backup_and_restore(self.editor)

        copy = Location.objects.get(user=self.owner, name='Cabin', collections=self.trip)
        stop.refresh_from_db()
        self.assertEqual((stop.content_type, stop.object_id), (location_type, copy.pk))
        owners_visit.refresh_from_db()
        self.assertEqual(owners_visit.location, copy)
        # Still a member, and the restored Cabin is a new location of theirs, not in the trip.
        self.assertTrue(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        [restored] = Location.objects.filter(user=self.editor, name='Cabin')
        self.assertNotEqual(restored.pk, cabin.pk)
        self.assertFalse(restored.collections.filter(pk=self.trip.pk).exists())

    def test_restore_keeps_additions_to_others_trips(self):
        lodging = Lodging.objects.create(user=self.editor, collection=self.trip, name='Rorbu')
        note = Note.objects.create(user=self.editor, collection=self.trip, name='Ferry times')
        day = get_day_by_index(self.trip, 1)
        hike = Activity.objects.create(user=self.editor, day=day, name='Ridge hike')
        # A visit to the owner's Hut the editor was on too: the backup carries their photo on it.
        shared = self.visit([self.owner, self.editor], start=june(1))
        photo = self.photo(self.editor, shared, name='summit.png')

        self._backup_and_restore(self.editor)

        self.assertEqual(list(Lodging.objects.filter(user=self.editor)), [lodging])
        self.assertEqual(list(Note.objects.filter(user=self.editor)), [note])
        self.assertEqual(list(Activity.objects.filter(user=self.editor)), [hike])
        self.assertEqual(list(ContentImage.objects.filter(user=self.editor)), [photo])
        lodging.refresh_from_db()
        self.assertEqual(lodging.collection, self.trip)
        self.assertFalse(Location.objects.filter(user=self.editor).exists())
