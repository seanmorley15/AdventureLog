"""
An Immich photo is linked to the uploader's Immich only when the uploader owns the photo. In every
other case the server downloads it from the uploader's Immich and stores a file owned by the record's
owner, so nobody's Immich is linked under someone else's name.
"""
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

from adventures.models import ContentImage
from adventures.services.day_plan import get_day_by_index
from adventures.tests.factories import PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june
from django.core.files.uploadedfile import SimpleUploadedFile
from integrations.models import ImmichIntegration

IMMICH_ID = '0b6a2c2e-6b1e-4d5e-9d0a-2f6f0b6c1d11'


def fake_immich_session():
    response = MagicMock(content=PNG, headers={'Content-Type': 'image/png'})
    response.raise_for_status.return_value = None
    session = MagicMock()
    session.get.return_value = response

    @contextmanager
    def opened():
        yield session

    return opened, session


class ImmichPhotoOwnerTests(TempMedia, TravelerTestBase):
    def setUp(self):
        super().setUp()
        for user in (self.owner, self.editor):
            ImmichIntegration.objects.create(user=user, server_url=f'http://{user.username}.example/api', api_key=f'key-{user.username}')
        self.day = get_day_by_index(self.trip, 1)
        # Linking a photo asks Immich where it was taken; the servers here do not exist.
        coordinates = patch('adventures.views.images.fetch_immich_coordinates', return_value=None)
        self.fetch_coordinates = coordinates.start()
        self.addCleanup(coordinates.stop)

    def add(self, content_type, target, **extra):
        return self.client.post(
            '/api/images/',
            {'content_type': content_type, 'object_id': str(target.id), 'immich_id': IMMICH_ID, **extra},
            format='multipart' if 'image' in extra else 'json',
        )

    def test_trip_editor_photo_on_a_day_is_stored_for_the_trip_owner(self):
        opened, session = fake_immich_session()
        self.as_user(self.editor)
        with patch('adventures.views.images.self_hosted_session', opened):
            response = self.add('collectionitineraryday', self.day)

        self.assertEqual(response.status_code, 201, response.content)
        photo = ContentImage.objects.get(pk=response.data['id'])
        self.assertEqual(photo.user, self.owner)
        self.assertFalse(photo.immich_id)
        self.assertTrue(photo.image.name)
        self.assertIn('editor.example', session.get.call_args.args[0])

    def test_traveler_photo_on_their_visit_links_their_immich(self):
        visit = self.visit([self.editor], june(1), collection=self.trip)
        self.as_user(self.editor)
        response = self.add('visit', visit)

        self.assertEqual(response.status_code, 201, response.content)
        photo = ContentImage.objects.get(pk=response.data['id'])
        self.assertEqual((photo.user, photo.immich_id), (self.editor, IMMICH_ID))

    def test_location_owner_photo_on_their_location_links_their_immich(self):
        self.as_user(self.owner)
        response = self.add('location', self.hut)

        self.assertEqual(response.status_code, 201, response.content)
        photo = ContentImage.objects.get(pk=response.data['id'])
        self.assertEqual((photo.user, photo.immich_id), (self.owner, IMMICH_ID))

    def test_copied_locally_photo_reads_coordinates_from_the_uploaders_immich(self):
        self.as_user(self.editor)
        response = self.add(
            'collectionitineraryday', self.day,
            image=SimpleUploadedFile('p.png', PNG, content_type='image/png'),
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.fetch_coordinates.call_args.args[0].user, self.editor)
        self.assertEqual(ContentImage.objects.get(pk=response.data['id']).user, self.owner)
