from rest_framework.test import APITestCase

from adventures.tests.day_plan.base import item_url

from adventures.models import Collection, CollectionItineraryItem, Location
from users.models import CustomUser


class ItineraryAPITestCase(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='itinerary-user',
            email='itinerary-user@example.com',
            password='testpassword123',
        )
        self.collection = Collection.objects.create(user=self.user, name='Test Trip')
        self.location = Location.objects.create(user=self.user, name='Test Location', is_public=True)
        self.client.force_authenticate(user=self.user)

    def test_create_global_itinerary_item_without_date(self):
        response = self.client.post(
            item_url(self.collection),
            {
                'content_type': 'location',
                'object_id': str(self.location.id),
                'is_global': True,
                'order': 0,
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(CollectionItineraryItem.objects.count(), 1)

        item = CollectionItineraryItem.objects.get()
        self.assertTrue(item.is_global)
        self.assertIsNone(item.date)
        self.assertEqual(item.collection, self.collection)

        payload = response.json()
        self.assertTrue(payload['is_global'])
        self.assertIsNone(payload['date'])
        self.assertEqual(payload['content_type'], 'location')
        self.assertEqual(payload['object_name'], 'location')
        self.assertEqual(payload['item']['type'], 'location')

    def test_collection_retrieve_serializes_itinerary_content_type_as_model_name(self):
        self.collection.locations.add(self.location)
        create_response = self.client.post(
            item_url(self.collection),
            {
                'content_type': 'location',
                'object_id': str(self.location.id),
                'is_global': True,
                'order': 0,
            },
            format='json',
        )
        self.assertEqual(create_response.status_code, 201)

        response = self.client.get(f'/api/collections/{self.collection.id}/')
        self.assertEqual(response.status_code, 200)

        itinerary = response.json()['itinerary']
        self.assertEqual(len(itinerary), 1)
        self.assertEqual(itinerary[0]['content_type'], 'location')
        self.assertEqual(itinerary[0]['object_name'], 'location')
        self.assertEqual(itinerary[0]['object_id'], str(self.location.id))

class ItineraryCreatePermissionTestCase(APITestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username='itinerary-owner', email='itinerary-owner@example.com', password='testpassword123'
        )
        self.outsider = CustomUser.objects.create_user(
            username='itinerary-outsider', email='itinerary-outsider@example.com', password='testpassword123'
        )
        self.collection = Collection.objects.create(user=self.owner, name='Private Trip')
        self.location = Location.objects.create(user=self.owner, name='Owner Place')
        self.outsider_location = Location.objects.create(user=self.outsider, name='Outsider Place')

    def _payload(self, location, **extra):
        return {
            'content_type': 'location',
            'object_id': str(location.id),
            'is_global': True,
            'order': 0,
            **extra,
        }

    def test_non_member_cannot_create_item_in_date_keyed_collection(self):
        self.client.force_authenticate(user=self.outsider)
        response = self.client.post(item_url(self.collection), self._payload(self.outsider_location), format='json')

        # The outsider cannot see the collection, so it does not exist for them.
        self.assertEqual(response.status_code, 404)
        self.assertEqual(CollectionItineraryItem.objects.count(), 0)

    def test_owner_cannot_place_a_record_they_cannot_access(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(item_url(self.collection), self._payload(self.outsider_location), format='json')

        self.assertEqual(response.status_code, 403)
        self.assertEqual(CollectionItineraryItem.objects.count(), 0)

    def test_a_numeric_content_type_is_refused(self):
        from django.contrib.contenttypes.models import ContentType

        self.client.force_authenticate(user=self.owner)
        payload = self._payload(self.location, content_type=ContentType.objects.get_for_model(Location).pk)
        response = self.client.post(item_url(self.collection), payload, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('content_type', response.json()['fields'])
        self.assertEqual(CollectionItineraryItem.objects.count(), 0)

    def test_owner_can_create_an_item(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(item_url(self.collection), self._payload(self.location), format='json')

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(CollectionItineraryItem.objects.count(), 1)


class AutoGenerateZonedBookingTests(APITestCase):
    """Filling a date-keyed trip from dates reads a zoned booking on its local date (one all-day rule)."""

    def test_auto_generate_puts_a_ny_7pm_lodging_on_its_local_date(self):
        from datetime import date

        from adventures.models import Lodging, Visit
        from adventures.services.day_plan.legacy import auto_generate_itinerary
        from adventures.tests.day_plan.base import utc

        user = CustomUser.objects.create_user(username='legacy-user', email='legacy@example.com', password='pw-12345678')
        trip = Collection.objects.create(
            user=user, name='Trip', type='trip', start_date=date(2027, 1, 10), end_date=date(2027, 1, 12),
        )
        # 7 PM Jan 10 in New York is 00:00 UTC on Jan 11.
        inn = Lodging.objects.create(
            user=user, name='Inn', collection=trip, timezone='America/New_York',
            check_in=utc(2027, 1, 11), check_out=utc(2027, 1, 12, 16),
        )
        # A visit keeps its own rule: UTC midnight is its date, whatever its zone.
        hut = Location.objects.create(user=user, name='Hut')
        hut.collections.add(trip)
        Visit.objects.create(
            location=hut, timezone='America/New_York', start_date=utc(2027, 1, 11), end_date=utc(2027, 1, 11),
        )

        auto_generate_itinerary(trip)

        rows = CollectionItineraryItem.objects.filter(collection=trip)
        self.assertEqual(rows.get(object_id=inn.id).date, date(2027, 1, 10))
        self.assertEqual([row.date for row in rows.filter(object_id=hut.id)], [date(2027, 1, 11)])
