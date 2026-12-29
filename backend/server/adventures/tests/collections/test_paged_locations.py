from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from adventures.models import Collection, Location
from users.models import CustomUser


class PagedCollectionLocationsTests(APITestCase):
    """A long collection is read without its locations, then a part of them at a time."""

    def setUp(self):
        self.owner = CustomUser.objects.create_user('paged-owner', 'paged@example.com', 'testpassword123')
        self.trip = Collection.objects.create(
            user=self.owner, name='Long trip', type='trip', start_date='2027-01-01', end_date='2027-01-03',
            visibility='public', is_public=True,
        )
        self.locations = [
            Location.objects.create(user=self.owner, name=f'Place {i}', description='mine', rating=4) for i in range(5)
        ]
        self.trip.locations.add(*self.locations)
        self.url = f'/api/collections/{self.trip.pk}/'

    def by_id(self, rows):
        return {row['id']: row for row in rows}

    def pages(self, **params):
        rows = []
        for page, expected in ((1, 2), (2, 2), (3, 1)):
            response = self.client.get(f'{self.url}locations/', {'page_size': 2, 'page': page, **params})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual((response.json()['count'], len(response.json()['results'])), (5, expected))
            rows += response.json()['results']
        return self.by_id(rows)

    def test_locations_can_be_left_out(self):
        self.client.force_authenticate(self.owner)
        without = self.client.get(self.url, {'locations': 'false'}).json()
        self.assertEqual((without['locations'], without['location_count']), ([], 5))
        whole = self.client.get(self.url).json()
        self.assertEqual((len(whole['locations']), whole['location_count']), (5, 5))

    def test_the_pages_hold_what_the_collection_does(self):
        self.client.force_authenticate(self.owner)
        whole = self.by_id(self.client.get(self.url).json()['locations'])
        self.assertIn('trip_visit', next(iter(whole.values())))
        self.assertEqual(self.pages(), whole)

    def test_a_public_reader_gets_the_story_of_each_location(self):
        self.client.logout()
        story = self.client.get(self.url).json()
        self.assertEqual(story['location_count'], 5)
        pages = self.pages()
        self.assertEqual(pages, self.by_id(story['locations']))
        self.assertNotIn('user', next(iter(pages.values())))

    def test_a_private_collection_does_not_open_for_others(self):
        Collection.objects.filter(pk=self.trip.pk).update(visibility='private', is_public=False)
        self.client.force_authenticate(CustomUser.objects.create_user('stranger', 's@example.com', 'testpassword123'))
        self.assertEqual(self.client.get(f'{self.url}locations/').status_code, 404)

    def test_saving_reads_every_location_in_a_fixed_number_of_queries(self):
        self.client.force_authenticate(self.owner)

        def save(**params):
            query = '?locations=false' if params else ''
            with CaptureQueriesContext(connection) as queries:
                response = self.client.patch(f'{self.url}{query}', {'name': 'Renamed'}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            return response.json(), len(queries)

        saved, few = save()
        self.assertEqual((saved['name'], len(saved['locations'])), ('Renamed', 5))
        self.trip.locations.add(*[Location.objects.create(user=self.owner, name=f'More {i}') for i in range(5)])
        saved, more = save()
        self.assertEqual(len(saved['locations']), 10)
        self.assertLessEqual(more, few + 2)
        saved, _ = save(without=True)
        self.assertEqual((saved['locations'], saved['location_count']), ([], 10))
