"""How the locations list orders places with ``?ordering=``."""

from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Location
from users.models import CustomUser


class LocationSortingTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='locsort-user', email='locsort-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        now = timezone.now()
        for name, days_ago, rating in (('beta', 3, 2.0), ('Alpha', 1, 5.0), ('gamma', 2, 3.5)):
            place = Location.objects.create(user=self.user, name=name, rating=rating)
            Location.objects.filter(pk=place.pk).update(updated_at=now - timedelta(days=days_ago))

    def names(self, **params):
        response = self.client.get('/api/locations/', params)
        self.assertEqual(response.status_code, 200, response.content)
        return [place['name'] for place in response.json()['results']]

    def test_name_is_plain_ascending_and_descending_ignoring_case(self):
        self.assertEqual(self.names(ordering='name'), ['Alpha', 'beta', 'gamma'])
        self.assertEqual(self.names(ordering='-name'), ['gamma', 'beta', 'Alpha'])

    def test_rating_is_plain_ascending_and_descending(self):
        self.assertEqual(self.names(ordering='rating'), ['beta', 'gamma', 'Alpha'])
        self.assertEqual(self.names(ordering='-rating'), ['Alpha', 'gamma', 'beta'])

    def test_updated_at_is_plain_ascending_and_descending(self):
        self.assertEqual(self.names(ordering='-updated_at'), ['Alpha', 'gamma', 'beta'])
        self.assertEqual(self.names(ordering='updated_at'), ['beta', 'gamma', 'Alpha'])

    def test_with_no_parameters_the_newest_places_come_first(self):
        self.assertEqual(self.names(), ['Alpha', 'gamma', 'beta'])

    def test_places_without_a_rating_come_last_instead_of_disappearing(self):
        Location.objects.create(user=self.user, name='unrated')
        self.assertEqual(self.names(ordering='-rating')[-1], 'unrated')
        self.assertEqual(self.names(ordering='rating')[-1], 'unrated')

    def test_an_unknown_ordering_is_a_validation_error(self):
        response = self.client.get('/api/locations/', {'ordering': 'secret_field'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('ordering', response.json()['fields'])

    def test_ordering_created_at(self):
        now = timezone.now()
        for name, days_ago in (('beta', 1), ('Alpha', 3), ('gamma', 2)):
            Location.objects.filter(name=name).update(created_at=now - timedelta(days=days_ago))
        self.assertEqual(self.names(ordering='-created_at'), ['beta', 'gamma', 'Alpha'])
        self.assertEqual(self.names(ordering='created_at'), ['Alpha', 'gamma', 'beta'])


class LocationListFilterTests(APITestCase):
    def setUp(self):
        from worldtravel.models import Country, Region

        self.user = CustomUser.objects.create_user(
            username='locfilter-user', email='locfilter-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        self.fr = Country.objects.create(name='France', country_code='FR')
        self.it = Country.objects.create(name='Italy', country_code='IT')
        self.idf = Region.objects.create(id='FR-IDF', name='Ile-de-France', country=self.fr)
        Location.objects.create(user=self.user, name='Eiffel Tower', country=self.fr, region=self.idf)
        Location.objects.create(user=self.user, name='Colosseum', description='Ancient arena', country=self.it)
        Location.objects.create(user=self.user, name='Cafe', location='Rue de Rivoli, Paris', country=self.fr)

    def get(self, **params):
        response = self.client.get('/api/locations/', params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def names(self, **params):
        return sorted(place['name'] for place in self.get(**params)['results'])

    def test_location_list_filters_q_country_region(self):
        self.assertEqual(self.names(q='eiffel'), ['Eiffel Tower'])
        self.assertEqual(self.names(q='ARENA'), ['Colosseum'])
        self.assertEqual(self.names(q='rivoli'), ['Cafe'])
        self.assertEqual(self.names(country='fr'), ['Cafe', 'Eiffel Tower'])
        self.assertEqual(self.names(region='FR-IDF'), ['Eiffel Tower'])
        self.assertEqual(self.names(country='FR', q='cafe'), ['Cafe'])
        self.assertEqual(self.names(country='IT', q='cafe'), [])

    def test_totals_follow_the_filtered_set(self):
        body = self.get(country='FR')
        self.assertEqual(body['count'], 2)
        self.assertEqual(body['visited_count'] + body['planned_count'], 2)
