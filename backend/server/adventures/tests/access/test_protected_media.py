from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from adventures.access.audience import GUEST_COOKIE
from adventures.models import Activity, CollectionGuestLink, ContentAttachment, Location, Visit
from adventures.tests.activities.factories import make_gpx, walk
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june
from users.models import APIKey
from users.tests.test_session_token_auth import app_login

User = get_user_model()


@override_settings(DEBUG=True)
class ProtectedMediaTestCase(TempMedia, TestCase):
    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user(
            username='media-owner',
            email='media-owner@example.com',
            password='testpassword123',
        )
        self.other = User.objects.create_user(
            username='media-other',
            email='media-other@example.com',
            password='testpassword123',
        )
        self.location = Location.objects.create(
            user=self.owner,
            name='Private Trailhead',
            is_public=False,
        )
        self.visit = Visit.objects.create(location=self.location)
        self.gpx_name = 'test-track.gpx'
        self.gpx_path = f'activities/{self.gpx_name}'
        self._write_media_file(self.gpx_path, b'SECRET_GPX_TRACK_DATA')
        self.activity = Activity.objects.create(
            user=self.owner,
            visit=self.visit,
            name='Morning Run',
            gpx_file=self.gpx_path,
        )

    def _write_media_file(self, relative_path, content):
        absolute_path = Path(settings.MEDIA_ROOT) / relative_path
        absolute_path.parent.mkdir(parents=True, exist_ok=True)
        absolute_path.write_bytes(content)

    def _response_body(self, response):
        if getattr(response, 'streaming', False):
            return b''.join(response.streaming_content)
        return response.content

    def test_anonymous_user_cannot_download_private_gpx(self):
        response = self.client.get(f'/media/{self.gpx_path}')
        self.assertEqual(response.status_code, 403)

    def test_unauthorized_user_cannot_download_private_gpx(self):
        self.client.force_login(self.other)
        response = self.client.get(f'/media/{self.gpx_path}')
        self.assertEqual(response.status_code, 403)

    def test_owner_can_download_private_gpx(self):
        self.client.force_login(self.owner)
        response = self.client.get(f'/media/{self.gpx_path}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._response_body(response), b'SECRET_GPX_TRACK_DATA')

    def test_unknown_media_subtree_is_denied(self):
        self._write_media_file('secret-stash/leak.txt', b'leaked')
        response = self.client.get('/media/secret-stash/leak.txt')
        self.assertEqual(response.status_code, 403)

    def test_public_media_subtree_is_accessible_without_auth(self):
        self._write_media_file('flags/us.png', b'flag-bytes')
        response = self.client.get('/media/flags/us.png')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._response_body(response), b'flag-bytes')

    def test_path_traversal_cannot_bypass_gpx_protection(self):
        response = self.client.get(f'/media/profile-pics/../{self.gpx_path}')
        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_can_download_public_location_gpx(self):
        public_location = Location.objects.create(
            user=self.owner,
            name='Public Trail',
            is_public=True,
        )
        public_visit = Visit.objects.create(location=public_location)
        public_gpx_path = 'activities/public-track.gpx'
        self._write_media_file(public_gpx_path, b'PUBLIC_GPX_DATA')
        Activity.objects.create(
            user=self.owner,
            visit=public_visit,
            name='Public Run',
            gpx_file=public_gpx_path,
        )

        response = self.client.get(f'/media/{public_gpx_path}')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self._response_body(response), b'PUBLIC_GPX_DATA')

    def test_an_attachment_file_shared_by_two_rows_is_readable_by_each_owner_only(self):
        path = 'attachments/shared-permit.txt'
        self._write_media_file(path, b'PERMIT')
        ContentAttachment.objects.create(user=self.owner, file=path, name='permit', content_object=self.location)
        their_place = Location.objects.create(user=self.other, name='Their copy', is_public=False)
        ContentAttachment.objects.create(user=self.other, file=path, name='permit', content_object=their_place)
        stranger = User.objects.create_user(
            username='media-stranger', email='media-stranger@example.com', password='testpassword123',
        )

        for user in (self.owner, self.other):
            self.client.force_login(user)
            response = self.client.get(f'/media/{path}')
            self.assertEqual(response.status_code, 200, user.username)
            self.assertEqual(self._response_body(response), b'PERMIT')
        self.client.force_login(stranger)
        self.assertEqual(self.client.get(f'/media/{path}').status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(f'/media/{path}').status_code, 403)


class HeaderCredentialVisitMediaTests(TempMedia, TravelerTestBase):
    """
    API keys and app session tokens (``X-Session-Token``) reach visit files exactly as a browser session
    does: every permission check sees the person they name, not an anonymous request.
    """

    def setUp(self):
        super().setUp()
        # The editor went alone on the trip; the hut is the owner's.
        self.editors = self.visit([self.editor], june(2), collection=self.trip)
        self.hike = self.gpx(self.editor, self.editors, 'editor-hike')

    def gpx(self, user, visit, name):
        return Activity.objects.create(
            user=user, visit=visit, name=name, gpx_file=ContentFile(make_gpx(walk(30)), name=f'{name}.gpx'),
        )

    def publish_hut(self):
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)

    def credentials(self, user):
        """Headers for each kind of header credential naming ``user``."""
        _, key = APIKey.generate(user=user, name='media')
        token = app_login(APIClient(), username=user.username, password='pw-12345678')
        return {'api key': {'HTTP_X_API_KEY': key}, 'session token': {'HTTP_X_SESSION_TOKEN': token}}

    def status(self, activity, **headers):
        self.client.logout()
        return self.client.get(f'/media/{activity.gpx_file.name}', **headers).status_code

    def assert_each(self, user, activity, expected):
        for kind, headers in self.credentials(user).items():
            with self.subTest(user=user.username, credential=kind):
                self.assertEqual(self.status(activity, **headers), expected)

    def test_owner_reads_a_cotravelers_visit_file_at_their_private_location(self):
        self.assert_each(self.owner, self.hike, 200)

    def test_owner_reads_a_cotravelers_visit_file_at_their_public_location(self):
        self.publish_hut()
        self.assert_each(self.owner, self.hike, 200)

    def test_traveler_reads_their_own_visit_file_at_someone_elses_public_location(self):
        self.publish_hut()
        former = make_user('former')  # in no collection holding the hut
        theirs = self.gpx(former, self.visit([former], june(1)), 'former-hike')
        self.assert_each(former, theirs, 200)

    def test_stranger_with_a_header_credential_still_gets_404_for_a_hidden_visit_file(self):
        self.publish_hut()
        self.assert_each(self.stranger, self.hike, 404)

    def test_a_guest_link_still_counts_alongside_a_header_credential(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Family')
        self.client.cookies[GUEST_COOKIE] = link.token
        for kind, headers in self.credentials(self.stranger).items():
            with self.subTest(credential=kind):
                response = self.client.get(f'/media/{self.hike.gpx_file.name}', **headers)
                self.assertEqual(response.status_code, 200)

    def test_anonymous_without_a_credential_is_unchanged(self):
        self.assertEqual(self.status(self.hike), 403)
        self.publish_hut()
        self.assertEqual(self.status(self.hike), 404)
