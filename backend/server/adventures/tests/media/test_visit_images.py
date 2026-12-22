"""
Photos on visits (decision Q27). A visit's travelers and the location owner add photos to it, and
the location's gallery shows its own photos plus the photos of the visits the reader may see, each
naming its visit.
"""
import io
import json
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test.utils import CaptureQueriesContext

from adventures.models import ContentImage, Location
from adventures.tests.factories import PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june, utc


class VisitImagesTests(TempMedia, TravelerTestBase):
    def upload(self, visit):
        return self.client.post(
            '/api/images/',
            {
                'content_type': 'visit', 'object_id': str(visit.id),
                'image': SimpleUploadedFile('view.png', PNG, content_type='image/png'),
            },
            format='multipart',
        )

    def gallery(self, location=None):
        response = self.client.get(f'/api/locations/{(location or self.hut).id}/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.data

    def test_traveler_uploads_photo_to_visit(self):
        # The viewer only views the trip, but it is their visit.
        visit = self.visit([self.viewer], june(1), collection=self.trip)
        self.as_user(self.viewer)
        response = self.upload(visit)
        self.assertEqual(response.status_code, 201, response.content)
        photo = ContentImage.objects.get(pk=response.data['id'])
        self.assertEqual((photo.content_object, photo.user), (visit, self.viewer))

        shown = self.client.get(f'/api/visits/{visit.id}/')
        self.assertEqual([image['id'] for image in shown.data['images']], [str(photo.id)])
        self.assertEqual(shown.data['attachments'], [])

        # The location owner adds one too; someone who did not travel and cannot edit may not.
        self.as_user(self.owner)
        self.assertEqual(self.upload(visit).status_code, 201)
        self.as_user(self.stranger)
        self.assertIn(self.upload(visit).status_code, (403, 404))

        # Their own photo is theirs to take off again.
        self.as_user(self.viewer)
        self.assertEqual(self.client.delete(f'/api/images/{photo.id}/').status_code, 204)

    def test_location_gallery_includes_visit_photos_with_visit_ref(self):
        own = self.photo(self.owner, self.hut, 'hut.png')
        visit = self.visit([self.owner], june(2, 9))
        taken = self.photo(self.owner, visit, 'summit.png')
        self.as_user(self.owner)

        place = self.gallery()
        by_id = {image['id']: image for image in place['images']}
        self.assertEqual(set(by_id), {str(own.id), str(taken.id)})
        self.assertIsNone(by_id[str(own.id)]['visit'])
        [shown_visit] = place['visits']
        self.assertEqual(
            by_id[str(taken.id)]['visit'],
            {'id': str(visit.id), 'start_date': shown_visit['start_date'], 'timezone': None},
        )
        # The visit itself lists its photo as well.
        self.assertEqual([image['id'] for image in shown_visit['images']], [str(taken.id)])

        # More visits and photos cost no more queries.
        with CaptureQueriesContext(connection) as few:
            self.gallery()
        for day in (1, 3):
            more = self.visit([self.owner], june(day))
            self.photo(self.owner, more, 'a.png')
            self.photo(self.owner, more, 'b.png')
        with CaptureQueriesContext(connection) as many:
            place = self.gallery()
        self.assertEqual(len(place['images']), 6)
        self.assertEqual(len(many), len(few))

    def test_public_reader_sees_only_owner_visit_photos(self):
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)
        owners = self.visit([self.owner], utc(2026, 5, 1))
        editors = self.visit([self.editor], june(2), collection=self.trip)
        owner_photo = self.photo(self.owner, owners, 'owner.png')
        editor_photo = self.photo(self.editor, editors, 'editor.png')

        for reader in (None, self.stranger):
            with self.subTest(reader=getattr(reader, 'username', 'anonymous')):
                if reader is None:
                    self.as_anonymous()
                else:
                    self.as_user(reader)
                ids = {image['id'] for image in self.gallery()['images']}
                self.assertIn(str(owner_photo.id), ids)
                self.assertNotIn(str(editor_photo.id), ids)

        # A member of the trip sees the editor's photo too.
        self.as_user(self.viewer)
        ids = {image['id'] for image in self.gallery()['images']}
        self.assertEqual(ids, {str(owner_photo.id), str(editor_photo.id)})

    def test_backup_roundtrip_keeps_visit_photos(self):
        visit = self.visit([self.owner], june(1))
        self.photo(self.owner, visit, 'summit.png')
        self.as_user(self.owner)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            data = json.loads(archive.read('data.json'))
        [hut] = [place for place in data['locations'] if place['name'] == 'Hut']
        self.assertEqual(len(hut['visits'][0]['images']), 1)

        Location.objects.filter(user=self.owner).delete()
        upload = SimpleUploadedFile('backup.zip', response.content, content_type='application/zip')
        restored = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(restored.status_code, 200, restored.content)

        place = Location.objects.get(user=self.owner, name='Hut')
        [visit] = place.visits.all()
        self.assertEqual(visit.images.count(), 1)
        self.assertEqual([image['visit']['id'] for image in self.gallery(place)['images']], [str(visit.id)])

