"""
Q35: restoring a backup works like leaving the trips you are a member of, without leaving them.
Each of those trips keeps a copy of your locations, with its stops and other people's visits
(``hand_over.hand_over_locations``), and what you added to other people's trips and records stays.
The restore replaces only what the backup holds, so nothing of that comes back a second time:
lodging, transport, notes and checklists in someone else's collection are in the backup with their
own id, and come back loose only when the original is gone (or into another account).
"""
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile

from adventures.models import (
    Activity, Checklist, ChecklistItem, ContentImage, Location, Lodging, Note, Transportation,
)
from adventures.services.day_plan import get_day_by_index, place_object
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june


class RestoreLikeLeavingTests(TempMedia, TravelerTestBase):
    """The editor is a member of the owner's trip, Lofoten."""

    def _export(self, user):
        self.as_user(user)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        return response.content

    def _import(self, user, content):
        self.as_user(user)
        upload = SimpleUploadedFile('backup.zip', content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

    def _backup_and_restore(self, user):
        self._import(user, self._export(user))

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

        # Kept in place, and skipped by the restore though the backup carries them (marked with their id).
        self.assertEqual(list(Lodging.objects.filter(user=self.editor)), [lodging])
        self.assertEqual(list(Note.objects.filter(user=self.editor)), [note])
        self.assertEqual(list(Activity.objects.filter(user=self.editor)), [hike])
        self.assertEqual(list(ContentImage.objects.filter(user=self.editor)), [photo])
        lodging.refresh_from_db()
        self.assertEqual(lodging.collection, self.trip)
        self.assertFalse(Location.objects.filter(user=self.editor).exists())

    def _additions(self):
        """Lodging, transport, a note and a checklist with an item the editor added to the owner's trip."""
        checklist = Checklist.objects.create(user=self.editor, collection=self.trip, name='Packing')
        ChecklistItem.objects.create(user=self.editor, checklist=checklist, name='Boots')
        return [
            Lodging.objects.create(user=self.editor, collection=self.trip, name='Rorbu'),
            Transportation.objects.create(user=self.editor, collection=self.trip, type='bus', name='Ferry'),
            Note.objects.create(user=self.editor, collection=self.trip, name='Ferry times'),
            checklist,
        ]

    def _assert_back_loose(self, user):
        for model, name in ((Lodging, 'Rorbu'), (Transportation, 'Ferry'), (Note, 'Ferry times'), (Checklist, 'Packing')):
            [row] = model.objects.filter(user=user)
            self.assertEqual((row.name, row.collection), (name, None))
        self.assertEqual(
            list(Checklist.objects.get(user=user).checklistitem_set.values_list('name', flat=True)), ['Boots']
        )

    def test_restore_brings_back_additions_whose_original_is_gone(self):
        rows = self._additions()
        content = self._export(self.editor)
        for row in rows:
            row.delete()
        self._import(self.editor, content)
        self._assert_back_loose(self.editor)

    def test_another_account_restoring_the_backup_gets_the_additions_loose(self):
        rows = self._additions()
        content = self._export(self.editor)
        newcomer = make_user('newcomer')
        self._import(newcomer, content)
        self._assert_back_loose(newcomer)
        # The editor's rows stay in the owner's trip.
        for row in rows:
            row.refresh_from_db()
            self.assertEqual((row.user, row.collection), (self.editor, self.trip))
