import uuid
from unittest.mock import ANY, patch

from rest_framework.test import APITestCase

from adventures.models import Category, Location, Lodging
from adventures.services.places.model import Place
from users.models import CustomUser


@patch('adventures.services.places.engine.locate', return_value=None)
class LocationQuickAddCategoryTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='quick-add-user',
            email='quick-add-user@example.com',
            password='testpassword123',
        )
        self.client.force_authenticate(user=self.user)
        self.base_payload = {
            'name': 'Acadia National Park',
            'latitude': 44.3385,
            'longitude': -68.2733,
        }

    def test_quick_add_creates_category_from_client_generated_id(self, _reverse):
        """The category dropdown used to send a fake UUID for new categories."""
        response = self.client.post(
            '/api/locations/quick-add/',
            {
                **self.base_payload,
                'category': {
                    'id': str(uuid.uuid4()),
                    'name': 'national_park',
                    'display_name': 'National Park',
                    'icon': '🏞️',
                },
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.content)
        location = Location.objects.get(id=response.json()['id'])
        self.assertIsNotNone(location.category)
        self.assertEqual(location.category.name, 'national_park')
        self.assertEqual(location.category.display_name, 'National Park')
        self.assertEqual(location.category.icon, '🏞️')
        self.assertEqual(location.category.user, self.user)
        self.assertTrue(
            Category.objects.filter(user=self.user, name='national_park').exists()
        )

    def test_quick_add_creates_category_from_name_without_id(self, _reverse):
        response = self.client.post(
            '/api/locations/quick-add/',
            {
                **self.base_payload,
                'category': {
                    'name': 'hiking',
                    'display_name': 'Hiking',
                    'icon': '🥾',
                },
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.content)
        location = Location.objects.get(id=response.json()['id'])
        self.assertEqual(location.category.name, 'hiking')
        self.assertEqual(location.category.display_name, 'Hiking')

    def test_quick_add_uses_existing_category_by_id(self, _reverse):
        category = Category.objects.create(
            user=self.user,
            name='museum',
            display_name='Museum',
            icon='🏛️',
        )

        response = self.client.post(
            '/api/locations/quick-add/',
            {
                **self.base_payload,
                'category': {
                    'id': str(category.id),
                    'name': 'ignored',
                    'display_name': 'Ignored',
                    'icon': '❓',
                },
            },
            format='json',
        )

        self.assertEqual(response.status_code, 201, response.content)
        location = Location.objects.get(id=response.json()['id'])
        self.assertEqual(location.category_id, category.id)
        self.assertEqual(location.category.display_name, 'Museum')

    def test_quick_add_unknown_id_without_name_still_errors(self, _reverse):
        response = self.client.post(
            '/api/locations/quick-add/',
            {
                **self.base_payload,
                'category': {'id': str(uuid.uuid4())},
            },
            format='json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {'detail': 'Category not found or inaccessible', 'code': ANY},
        )
        self.assertFalse(Location.objects.filter(user=self.user).exists())


PROVIDER_DETAILS = Place(rating=4.6, types=['museum', 'tourist_attraction'])


@patch('adventures.services.places.engine.locate', return_value=None)
@patch('adventures.services.places.engine.details', return_value=PROVIDER_DETAILS)
class QuickAddStoresOnlyYourDataTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='own-data-user', email='own-data-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        self.payload = {
            'name': 'Louvre',
            'place_id': 'x',
            'latitude': 48.8606,
            'longitude': 2.3376,
            'rating': 4.8,
            'types': ['museum', 'point_of_interest'],
        }

    def test_quick_add_ignores_provider_rating_and_types(self, _details, _reverse):
        response = self.client.post('/api/locations/quick-add/', self.payload, format='json')

        self.assertEqual(response.status_code, 201, response.content)
        location = Location.objects.get(id=response.json()['id'])
        self.assertIsNone(location.rating)
        self.assertEqual(location.tags or [], [])

    def test_quick_add_keeps_explicit_tags(self, _details, _reverse):
        response = self.client.post(
            '/api/locations/quick-add/', {**self.payload, 'tags': ['art', 'rainy-day']}, format='json'
        )

        self.assertEqual(response.status_code, 201, response.content)
        location = Location.objects.get(id=response.json()['id'])
        self.assertEqual(sorted(location.tags), ['art', 'rainy-day'])
        self.assertIsNone(location.rating)

    def test_lodging_from_openstreetmap_gets_its_type_even_when_the_lookup_fails(self, details, _reverse):
        details.side_effect = RuntimeError('boom')
        place = {'name': 'Hut', 'latitude': 46.3, 'longitude': 13.8, 'osm_id': 'node/1', 'type': 'alpine_hut', 'types': []}
        response = self.client.post('/api/lodgings/quick-add/', place, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Lodging.objects.get(id=response.json()['id']).type, 'cabin')

    def test_lodging_quick_add_ignores_provider_rating(self, _details, _reverse):
        response = self.client.post('/api/lodgings/quick-add/', self.payload, format='json')

        self.assertEqual(response.status_code, 201, response.content)
        self.assertIsNone(Lodging.objects.get(id=response.json()['id']).rating)
