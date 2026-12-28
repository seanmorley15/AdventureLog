import io
import json
import os
import shutil
import tempfile
import zipfile

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from adventures.models import Activity, Collection, ContentAttachment, Location, Note, Visit
from adventures.utils.collection_type import BACKUP_SCHEMA
from users.models import CustomUser


class MediaQuotaTests(APITestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media_root, MEDIA_STORAGE_LIMIT_BYTES=1000)
        override.enable()
        self.addCleanup(override.disable)

        self.user = CustomUser.objects.create_user(
            username='quota-user', email='quota-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)

    def _zip(self, members):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            for name, content in members.items():
                archive.writestr(name, content)
        return SimpleUploadedFile('upload.zip', buffer.getvalue(), content_type='application/zip')

    def test_backup_import_over_the_limit_is_refused_before_anything_is_wiped(self):
        Collection.objects.create(user=self.user, name='Keep me')
        backup = {'backup_schema': BACKUP_SCHEMA, 'collections': [], 'locations': []}
        upload = self._zip({'data.json': json.dumps(backup), 'images/huge.webp': b'x' * 5000})

        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')

        self.assertEqual(response.status_code, 413, response.content)
        self.assertEqual(response.json()['detail'], 'Media storage limit exceeded')
        self.assertTrue(Collection.objects.filter(user=self.user, name='Keep me').exists())

    def test_backup_import_within_the_limit_still_works(self):
        backup = {'backup_schema': BACKUP_SCHEMA, 'collections': [], 'locations': []}
        upload = self._zip({'data.json': json.dumps(backup), 'images/small.webp': b'x' * 100})

        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')

        self.assertEqual(response.status_code, 200, response.content)

    def test_collection_import_over_the_limit_is_refused(self):
        upload = self._zip({'metadata.json': json.dumps({'collection': {'name': 'Big'}}), 'images/huge.webp': b'x' * 5000})

        response = self.client.post('/api/collections/import/', {'file': upload}, format='multipart')

        self.assertEqual(response.status_code, 413, response.content)
        self.assertFalse(Collection.objects.filter(user=self.user, name='Big').exists())

    def _place_backup(self, **place):
        return {
            'backup_schema': BACKUP_SCHEMA, 'collections': [], 'categories': [],
            'locations': [{'export_id': 0, 'name': 'Place', **place}],
        }

    def _import(self, backup, files):
        upload = self._zip({'data.json': json.dumps(backup), **files})
        return self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')

    def _stored(self):
        return [name for _, _, names in os.walk(settings.MEDIA_ROOT) for name in names]

    def test_a_file_listed_many_times_is_stored_once(self):
        backup = self._place_backup(attachments=[{'filename': 'a.txt', 'name': str(n)} for n in range(20)])

        response = self._import(backup, {'attachments/a.txt': b'x' * 400})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(ContentAttachment.objects.filter(user=self.user).count(), 20)
        self.assertEqual(len(self._stored()), 1)

    def test_a_photo_that_grows_when_it_is_saved_counts_as_stored(self):
        # Nine tiny patterned pictures, each far bigger as WebP than as PNG.
        picture = io.BytesIO()
        Image.frombytes('L', (640, 640), bytes([0, 255, 255, 0] * (640 * 160))).save(picture, format='PNG', optimize=True)
        files = {f'images/{n}.png': picture.getvalue() for n in range(9)}
        limit = len(picture.getvalue()) * 10
        backup = self._place_backup(images=[{'filename': f'{n}.png'} for n in range(9)])

        with override_settings(MEDIA_STORAGE_LIMIT_BYTES=limit):
            response = self._import(backup, files)

        self.assertEqual(response.status_code, 413, response.content)
        self.assertEqual(self._stored(), [])

    def test_a_failed_import_leaves_no_files(self):
        backup = self._place_backup(attachments=[{'filename': 'a.txt'}])
        backup['locations'].append({'export_id': 1, 'name': None})

        response = self._import(backup, {'attachments/a.txt': b'x' * 400})

        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(self._stored(), [])

    def test_activity_tracks_count_and_a_file_named_json_does_too(self):
        self.assertEqual(self._import(self._place_backup(), {'gpx/x.json': b'x' * 5000}).status_code, 413)

        location = Location.objects.create(user=self.user, name='Place')
        visit = Visit.objects.create(location=location)
        Activity.objects.create(user=self.user, visit=visit, name='Run', gpx_file=ContentFile(b'x' * 900, name='a.gpx'))
        response = self.client.post(
            '/api/attachments/',
            {'content_type': 'location', 'object_id': str(location.id), 'file': SimpleUploadedFile('b.txt', b'x' * 200)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 413, response.content)

    # GHSA-vr7m-q5hr-xx4c
    def test_an_import_applies_the_upload_rules(self):
        backup = self._place_backup(
            link='javascript:alert(1)',
            attachments=[{'filename': 'evil.html'}, {'filename': 'fine.txt'}],
            visits=[{'activities': [{'name': 'Run', 'sport_type': 'Run', 'gpx_filename': 'evil.html'}]}],
        )
        backup['notes'] = [{'name': 'Note', 'links': ['javascript:alert(1)', 'https://example.com/']}]

        response = self._import(
            backup, {'attachments/evil.html': b'<form>', 'attachments/fine.txt': b'ok', 'gpx/evil.html': b'<form>'}
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['summary']['files_skipped'], 2)
        self.assertIsNone(Location.objects.get(user=self.user).link)
        self.assertEqual(Note.objects.get(user=self.user).links, ['https://example.com/'])
        self.assertTrue(ContentAttachment.objects.get(user=self.user).file.name.endswith('.txt'))
        self.assertFalse(Activity.objects.get(user=self.user).gpx_file)

    def test_replacing_an_attachment_with_a_file_over_the_limit_is_refused(self):
        location = Location.objects.create(user=self.user, name='Place')
        attachment = ContentAttachment(
            user=self.user,
            content_type=ContentType.objects.get_for_model(Location),
            object_id=location.id,
            name='notes',
        )
        attachment.file.save('notes.txt', ContentFile(b'small'), save=True)

        response = self.client.patch(
            f'/api/attachments/{attachment.id}/',
            {'file': SimpleUploadedFile('big.txt', b'x' * 5000)},
            format='multipart',
        )

        self.assertEqual(response.status_code, 413, response.content)
        self.assertEqual(response.json()['code'], 'media_quota_exceeded')
        attachment.refresh_from_db()
        self.assertTrue(attachment.file.name.endswith('.txt'))
        self.assertEqual(attachment.file.size, 5)

    def test_renaming_an_attachment_without_a_new_file_is_not_limited(self):
        location = Location.objects.create(user=self.user, name='Place')
        attachment = ContentAttachment(
            user=self.user,
            content_type=ContentType.objects.get_for_model(Location),
            object_id=location.id,
            name='notes',
        )
        attachment.file.save('notes.txt', ContentFile(b'small'), save=True)

        response = self.client.patch(f'/api/attachments/{attachment.id}/', {'name': 'renamed'}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
