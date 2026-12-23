from rest_framework.test import APITestCase

from adventures.models import Collection, Lodging, Transportation
from users.models import CustomUser


class TripItemCollectionNameTests(APITestCase):
    """Lodging and transportation say which trip they belong to, so their pages can link back."""

    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username='trip-item-owner', email='trip-item-owner@example.com', password='testpassword123'
        )
        self.trip = Collection.objects.create(user=self.owner, name='Lisbon in May')
        self.client.force_authenticate(user=self.owner)

    def test_lodging_names_its_trip_or_null(self):
        in_trip = Lodging.objects.create(user=self.owner, name='Hotel', collection=self.trip)
        alone = Lodging.objects.create(user=self.owner, name='Hostel')

        self.assertEqual(self.client.get(f'/api/lodgings/{in_trip.id}/').json()['collection_name'], 'Lisbon in May')
        self.assertIsNone(self.client.get(f'/api/lodgings/{alone.id}/').json()['collection_name'])

    def test_transportation_names_its_trip_or_null(self):
        in_trip = Transportation.objects.create(user=self.owner, name='Flight', type='plane', collection=self.trip)
        alone = Transportation.objects.create(user=self.owner, name='Train', type='train')

        self.assertEqual(
            self.client.get(f'/api/transportations/{in_trip.id}/').json()['collection_name'], 'Lisbon in May'
        )
        self.assertIsNone(self.client.get(f'/api/transportations/{alone.id}/').json()['collection_name'])

    def test_name_is_not_shown_to_someone_outside_the_trip(self):
        stay = Lodging.objects.create(user=self.owner, name='Hotel', collection=self.trip, is_public=True)
        stranger = CustomUser.objects.create_user(
            username='trip-item-stranger', email='trip-item-stranger@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=stranger)

        response = self.client.get(f'/api/lodgings/{stay.id}/')
        if response.status_code == 200:
            self.assertIsNone(response.json()['collection_name'])
        else:
            self.assertIn(response.status_code, (403, 404))
