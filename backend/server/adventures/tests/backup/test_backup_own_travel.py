"""
Backups and collection archives carry only your own travel. An account backup also carries the
places you travelled to but do not own (``travelled_copy``), with only your visits and uploads, and
restoring it makes them your own places, without doubling a visit you are still on.
"""

import io
import json
import shutil
import tempfile
import zipfile
from datetime import datetime, timezone as dt_timezone

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from adventures.models import Activity, Category, ContentImage, Location, Visit
from adventures.tests.base import AudienceTestBase, make_user
from adventures.tests.factories import GPX, PNG


def _at(day):
    return datetime(2026, 6, day, 10, 0, tzinfo=dt_timezone.utc)


class OwnTravelBackupTests(AudienceTestBase):
    def setUp(self):
        super().setUp()
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media_root)
        override.enable()
        self.addCleanup(override.disable)

        self.hut.category = Category.objects.create(user=self.owner, name='huts', display_name='Huts', icon='H')
        self.hut.save()
        self.place_photo = self._photo(self.owner, self.hut, 'hut.png')
        ContentImage.objects.create(user=self.owner, immich_id='immich-owner', source='immich', content_object=self.hut)
        self.shared = Visit.objects.create(location=self.hut, start_date=_at(1), notes='Together')
        self.shared.travelers.set([self.owner, self.editor])
        self.editor_photo = self._photo(self.editor, self.shared, 'editor.png')
        self.owner_photo = self._photo(self.owner, self.shared, 'owner.png')
        Activity.objects.create(user=self.editor, visit=self.shared, name='Run', gpx_file=ContentFile(GPX, name='r.gpx'))
        Activity.objects.create(user=self.owner, visit=self.shared, name='Owner walk')
        self.owners_own = Visit.objects.create(location=self.hut, start_date=_at(2), notes='Owner alone')
        self.owners_own.travelers.set([self.owner])
        self.editors_own = Visit.objects.create(location=self.hut, start_date=_at(3), notes='Editor alone')
        self.editors_own.travelers.set([self.editor])

    def _photo(self, user, target, name):
        return ContentImage.objects.create(user=user, image=ContentFile(PNG, name=name), content_object=target)

    @staticmethod
    def _base(photo):
        return photo.image.name.rsplit('/', 1)[-1]

    def _backup(self, user):
        self.as_user(user)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            return json.loads(archive.read('data.json')), set(archive.namelist()), response.content

    def _restore(self, user, content):
        self.as_user(user)
        upload = SimpleUploadedFile('backup.zip', content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

    def test_a_collaborators_backup_has_the_place_with_only_their_travel(self):
        data, names, _ = self._backup(self.editor)
        [hut] = data['locations']
        self.assertEqual((hut['name'], hut['travelled_copy'], hut['travelled_from']), ('Hut', True, str(self.hut.pk)))
        self.assertFalse(hut['is_public'])
        self.assertEqual([v['notes'] for v in hut['visits']], ['Together', 'Editor alone'])
        together = hut['visits'][0]
        self.assertEqual([i['filename'] for i in together['images']], [self._base(self.editor_photo)])
        self.assertEqual([a['name'] for a in together['activities']], ['Run'])
        # The place's stored photo comes, the owner's Immich one does not; the category is carried by name.
        self.assertEqual([(i['filename'], i['immich_id']) for i in hut['images']], [(self._base(self.place_photo), None)])
        self.assertEqual(hut['category_name'], 'huts')
        self.assertIn('huts', [c['name'] for c in data['categories']])
        self.assertIn(f'images/{self._base(self.editor_photo)}', names)
        self.assertNotIn(f'images/{self._base(self.owner_photo)}', names)

    def test_the_owners_backup_has_only_the_owners_visits(self):
        data, _, _ = self._backup(self.owner)
        [hut] = data['locations']
        self.assertNotIn('travelled_copy', hut)
        self.assertEqual([v['notes'] for v in hut['visits']], ['Together', 'Owner alone'])

    def test_restored_elsewhere_it_is_their_own_place(self):
        _, _, content = self._backup(self.editor)
        newcomer = make_user('newcomer')
        self._restore(newcomer, content)
        [copy] = Location.objects.filter(user=newcomer)
        self.assertEqual(copy.name, 'Hut')
        self.assertEqual(copy.category.user, newcomer)
        self.assertEqual(sorted(v.notes for v in copy.visits.all()), ['Editor alone', 'Together'])
        for visit in copy.visits.all():
            self.assertEqual(list(visit.travelers.all()), [newcomer])
        self.assertEqual(copy.visits.get(notes='Together').images.count(), 1)

    def test_restored_into_the_same_account_nothing_is_doubled(self):
        _, _, content = self._backup(self.editor)
        self._restore(self.editor, content)
        # Still on both of the original's visits, so no copy is made; their uploads are back on them.
        self.assertFalse(Location.objects.filter(user=self.editor).exists())
        self.assertTrue(self.shared.travelers.filter(pk=self.editor.pk).exists())
        photos = {p.user_id: p for p in self.shared.images.all()}
        self.assertEqual(set(photos), {self.owner.pk, self.editor.pk})
        self.assertEqual(photos[self.owner.pk].pk, self.owner_photo.pk)
        self.assertEqual(sorted(a.name for a in self.shared.activities.all()), ['Owner walk', 'Run'])

    def test_a_visit_they_left_since_makes_a_copy(self):
        _, _, content = self._backup(self.editor)
        self.editors_own.travelers.set([self.owner])
        self._restore(self.editor, content)
        [copy] = Location.objects.filter(user=self.editor)
        self.assertEqual([v.notes for v in copy.visits.all()], ['Editor alone'])

    def test_a_collection_archive_has_only_the_exporters_visits(self):
        self.as_user(self.owner)
        response = self.client.get(f'/api/collections/{self.trip.id}/archive/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            data = json.loads(archive.read('data.json'))
        [hut] = data['locations']
        self.assertEqual([v['notes'] for v in hut['visits']], ['Together', 'Owner alone'])
