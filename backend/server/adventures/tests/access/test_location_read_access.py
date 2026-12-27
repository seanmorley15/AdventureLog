from datetime import timedelta
from unittest.mock import patch

from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Collection, CollectionGuestLink, CollectionMember, Location, Lodging, Transportation
from core.testing import make_user


class SunriseSunsetLocationAccessTests(APITestCase):
    """The public sunrise endpoint reveals where a place is, so it follows who may read the place."""


    def setUp(self):
        from core.geo import make_point

        self.owner = make_user('sun-owner')
        self.editor = make_user('sun-editor')
        self.viewer = make_user('sun-viewer')
        self.stranger = make_user('sun-stranger')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.trip.shared_with.add(self.editor, self.viewer)
        CollectionMember.objects.filter(collection=self.trip, user=self.viewer).update(role='viewer')
        self.guest_link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer')
        self.place = Location.objects.create(user=self.owner, name='Hut', coordinates=make_point(13.0, 67.9))
        self.place.collections.add(self.trip)
        self.public_place = Location.objects.create(
            user=self.owner, name='Lookout', coordinates=make_point(13.1, 67.8), is_public=True
        )
        self.loose_place = Location.objects.create(user=self.owner, name='Home', coordinates=make_point(10.7, 59.9))
        patcher = patch(
            'adventures.views.locations.get_sunrise_sunset_for_date',
            return_value={'sunrise': '03:00', 'sunset': '23:00'},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def lookup(self, location, user=None, **extra):
        self.client.force_authenticate(user=user)
        return self.client.get(f'/api/locations/{location.id}/sun-times/', {'date': '2026-06-21'}, **extra)

    def test_public_place_is_open_to_anyone(self):
        self.assertEqual(self.lookup(self.public_place).status_code, 200)

    def test_owner_and_collection_members_can_look_up_a_private_place(self):
        for user in (self.owner, self.editor, self.viewer):
            self.assertEqual(self.lookup(self.place, user).status_code, 200, user)

    def test_a_guest_link_can_look_up_places_in_its_collection_only(self):
        header = {'HTTP_X_GUEST_TOKEN': self.guest_link.token}

        self.assertEqual(self.lookup(self.place, **header).status_code, 200)
        self.assertEqual(self.lookup(self.loose_place, **header).status_code, 404)

    def test_strangers_and_anonymous_visitors_are_refused(self):
        for user in (self.stranger, None):
            self.assertIn(self.lookup(self.place, user).status_code, (401, 404), user)
            self.assertIn(self.lookup(self.loose_place, user).status_code, (401, 404), user)


class LocationAdditionalInfoAccessTests(APITestCase):
    def setUp(self):
        self.owner = make_user('info-owner')
        self.viewer = make_user('info-viewer')
        self.stranger = make_user('info-stranger')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.trip.shared_with.add(self.viewer)
        CollectionMember.objects.filter(collection=self.trip, user=self.viewer).update(role='viewer')
        self.place = Location.objects.create(user=self.owner, name='Hut')
        self.place.collections.add(self.trip)

    def test_members_read_the_place_and_strangers_cannot(self):
        url = f'/api/locations/{self.place.id}/'
        for user, expected in ((self.owner, 200), (self.viewer, 200), (self.stranger, 404)):
            self.client.force_authenticate(user=user)
            self.assertEqual(self.client.get(url).status_code, expected, user)

    def test_a_viewer_copies_a_place_into_their_own_account_and_leaves_the_original_alone(self):
        # Copying needs read access only (#1005); the original and the collection are untouched.
        self.client.force_authenticate(user=self.viewer)

        response = self.client.post(f'/api/locations/{self.place.id}/duplicate/', {}, format='json')

        self.assertEqual(response.status_code, 201, response.content)
        copy = Location.objects.get(id=response.json()['id'])
        self.assertEqual((copy.user, copy.is_public), (self.viewer, False))
        self.assertFalse(copy.collections.exists())
        self.place.refresh_from_db()
        self.assertEqual((self.place.user, self.place.name), (self.owner, 'Hut'))

    def test_a_viewer_cannot_copy_a_place_into_the_collection_they_only_view(self):
        self.client.force_authenticate(user=self.viewer)

        response = self.client.post(
            f'/api/locations/{self.place.id}/duplicate/', {'collection': str(self.trip.id)}, format='json'
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(Location.objects.filter(name__startswith='Copy of').count(), 0)

    def test_a_stranger_cannot_copy_a_private_place(self):
        self.client.force_authenticate(user=self.stranger)

        response = self.client.post(f'/api/locations/{self.place.id}/duplicate/', {}, format='json')

        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(Location.objects.filter(name__startswith='Copy of').count(), 0)


class GuestLinkLocationRetrieveTests(APITestCase):
    def setUp(self):
        self.owner = make_user('guest-owner')
        self.stranger = make_user('guest-stranger')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.guest_link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer')
        self.place = Location.objects.create(user=self.owner, name='Hut')
        self.place.collections.add(self.trip)
        self.loose_place = Location.objects.create(user=self.owner, name='Home')
        self.header = {'HTTP_X_GUEST_TOKEN': self.guest_link.token}

    def get(self, location, user=None, **extra):
        self.client.force_authenticate(user=user)
        return self.client.get(f'/api/locations/{location.id}/', **extra)

    def test_guest_link_reads_a_private_location_in_its_collection(self):
        response = self.get(self.place, **self.header)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['id'], str(self.place.id))

    def test_signed_in_non_member_with_guest_token_reads_the_location(self):
        self.assertEqual(self.get(self.place, self.stranger).status_code, 404)
        self.assertEqual(self.get(self.place, self.stranger, **self.header).status_code, 200)

    def test_guest_link_cannot_read_a_location_outside_its_collection(self):
        self.assertEqual(self.get(self.loose_place, **self.header).status_code, 404)

    def test_revoked_soft_revoked_or_expired_guest_link_gets_404(self):
        self.assertEqual(self.get(self.place, **self.header).status_code, 200)

        self.guest_link.expires_at = timezone.now() - timedelta(hours=1)
        self.guest_link.save()
        self.assertEqual(self.get(self.place, **self.header).status_code, 404)

        self.guest_link.expires_at = None
        self.guest_link.revoked_at = timezone.now()
        self.guest_link.save()
        self.assertEqual(self.get(self.place, **self.header).status_code, 404)

        self.guest_link.delete()
        self.assertEqual(self.get(self.place, **self.header).status_code, 404)

    def test_guest_link_reads_only_the_stays_and_transport_of_its_collection(self):
        for model, path in ((Lodging, 'lodgings'), (Transportation, 'transportations')):
            with self.subTest(path):
                shared = model.objects.create(user=self.owner, name='Shared', type='hotel', collection=self.trip)
                other = model.objects.create(
                    user=self.owner, name='Other', type='hotel',
                    collection=Collection.objects.create(user=self.owner, name='Other trip'),
                )
                url = f'/api/{path}/{shared.id}/'
                self.client.force_authenticate(user=None)
                self.assertEqual(self.client.get(url).status_code, 404)
                self.assertEqual(self.client.get(url, **self.header).status_code, 200)
                self.assertEqual(self.client.get(f'/api/{path}/{other.id}/', **self.header).status_code, 404)
                changed = self.client.patch(url, {'name': 'Changed'}, format='json', **self.header)
                self.assertIn(changed.status_code, (401, 403, 404))
                self.assertIn(self.client.delete(url, **self.header).status_code, (401, 403, 404))
                self.guest_link.revoked_at = timezone.now()
                self.guest_link.save()
                self.assertEqual(self.client.get(url, **self.header).status_code, 404)
                self.guest_link.revoked_at = None
                self.guest_link.save()

    def test_guest_link_cannot_patch(self):
        self.client.force_authenticate(user=None)
        response = self.client.patch(
            f'/api/locations/{self.place.id}/', {'name': 'Changed'}, format='json', **self.header
        )

        self.assertIn(response.status_code, (401, 403, 404))
        self.place.refresh_from_db()
        self.assertEqual(self.place.name, 'Hut')
