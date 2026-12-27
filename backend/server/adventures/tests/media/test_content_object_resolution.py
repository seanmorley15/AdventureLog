import uuid

from rest_framework.test import APITestCase

from adventures.models import Location
from users.models import CustomUser


class ContentObjectResolutionTests(APITestCase):
    """The validation images and attachments share before attaching a file to a record."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='attach-user', email='attach-user@example.com', password='testpassword123'
        )
        self.stranger = CustomUser.objects.create_user(
            username='attach-stranger', email='attach-stranger@example.com', password='testpassword123'
        )
        self.private = Location.objects.create(user=self.stranger, name='Private', is_public=False)
        self.client.force_authenticate(user=self.user)

    def _post(self, url, **data):
        return self.client.post(url, data, format='json')

    def assert_refused(self, url, cases):
        """Each case: the request, the status, and the field or (key, value) the answer names."""
        for data, status, named in cases:
            with self.subTest(url=url, **data):
                response = self._post(url, **data)
                self.assertEqual(response.status_code, status, response.content)
                if isinstance(named, tuple):
                    self.assertEqual(response.json()[named[0]], named[1])
                else:
                    self.assertEqual(set(response.json()['fields']), {named})

    def test_images_refuse_a_bad_missing_or_private_target(self):
        private = str(self.private.id)
        self.assert_refused('/api/images/', [
            ({'content_type': 'bogus', 'object_id': private}, 400, 'content_type'),
            ({'content_type': 'location', 'object_id': 'undefined'}, 400, 'object_id'),
            ({'content_type': 'location', 'object_id': 'not-a-uuid'}, 400, 'object_id'),
            ({'content_type': 'location', 'object_id': str(uuid.uuid4())}, 404, ('detail', 'location not found.')),
            ({'content_type': 'location', 'object_id': private}, 403, ('code', 'permission_denied')),
        ])

    def test_import_from_urls_uses_the_same_validation(self):
        self.assert_refused('/api/images/import-from-urls/', [
            (
                {'content_type': 'bogus', 'object_id': str(self.private.id), 'urls': ['https://example.com/a.jpg']},
                400, 'content_type',
            ),
        ])

    def test_attachments_refuse_a_bad_missing_or_private_target(self):
        self.assert_refused('/api/attachments/', [
            # Images accept a trail; attachments do not.
            ({'content_type': 'trail', 'object_id': str(uuid.uuid4())}, 400, 'content_type'),
            ({'content_type': 'location'}, 400, 'object_id'),
            ({'content_type': 'note', 'object_id': str(uuid.uuid4())}, 404, ('detail', 'note not found.')),
            ({'content_type': 'location', 'object_id': str(self.private.id)}, 403, ('code', 'permission_denied')),
        ])
