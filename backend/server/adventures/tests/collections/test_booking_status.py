from rest_framework.test import APITestCase

from adventures.models import Collection, Location, Lodging, Transportation
from adventures.services.backup.restorer import _booking_status
from users.models import CustomUser


class BookingStatusApiTests(APITestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username='booking-owner', email='booking-owner@example.com', password='testpassword123',
        )
        self.trip = Collection.objects.create(user=self.owner, name='Japan')
        self.client.force_authenticate(user=self.owner)

    def test_new_items_have_no_status(self):
        created = self.client.post('/api/lodgings/', {'name': 'Ryokan'}, format='json')
        self.assertEqual(created.status_code, 201)
        self.assertIsNone(created.json()['booking_status'])

    def test_each_item_kind_saves_every_status(self):
        stay = Lodging.objects.create(user=self.owner, name='Ryokan', collection=self.trip)
        train = Transportation.objects.create(user=self.owner, name='Shinkansen', type='train', collection=self.trip)
        place = Location.objects.create(user=self.owner, name='teamLab')
        for url in (f'/api/lodgings/{stay.id}/', f'/api/transportations/{train.id}/', f'/api/locations/{place.id}/'):
            for status in ('not_booked', 'reserved', 'deposit_paid', 'paid', None):
                response = self.client.patch(url, {'booking_status': status}, format='json')
                self.assertEqual(response.status_code, 200, (url, status, response.content))
                self.assertEqual(response.json()['booking_status'], status)
        stay.refresh_from_db()
        self.assertIsNone(stay.booking_status)

    def test_unknown_status_is_rejected(self):
        stay = Lodging.objects.create(user=self.owner, name='Ryokan', booking_status='reserved')
        response = self.client.patch(f'/api/lodgings/{stay.id}/', {'booking_status': 'maybe'}, format='json')
        self.assertEqual(response.status_code, 400)
        stay.refresh_from_db()
        self.assertEqual(stay.booking_status, 'reserved')

    def test_duplicating_a_trip_keeps_statuses(self):
        Lodging.objects.create(user=self.owner, name='Ryokan', collection=self.trip, booking_status='deposit_paid')
        Transportation.objects.create(
            user=self.owner, name='Shinkansen', type='train', collection=self.trip, booking_status='paid',
        )
        response = self.client.post(f'/api/collections/{self.trip.id}/duplicate/')
        self.assertIn(response.status_code, (200, 201), response.content)
        copy = Collection.objects.exclude(pk=self.trip.pk).get(user=self.owner)
        self.assertEqual(Lodging.objects.get(collection=copy).booking_status, 'deposit_paid')
        self.assertEqual(Transportation.objects.get(collection=copy).booking_status, 'paid')


class RestoredStatusTests(APITestCase):
    def test_restore_keeps_known_statuses_and_drops_the_rest(self):
        self.assertEqual(_booking_status('paid'), 'paid')
        self.assertEqual(_booking_status('deposit_paid'), 'deposit_paid')
        self.assertIsNone(_booking_status(None))
        self.assertIsNone(_booking_status('Paid'))
        self.assertIsNone(_booking_status(''))
