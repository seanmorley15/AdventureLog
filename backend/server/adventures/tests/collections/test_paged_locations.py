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
        for offset in (0, 2, 4):
            response = self.client.get(f'{self.url}locations/', {'limit': 2, 'offset': offset, **params})
            self.assertEqual(response.status_code, 200, response.content)
            rows += response.json()
        self.assertEqual(len(rows), 5)
        return self.by_id(rows)

    def test_locations_are_left_out_only_over_the_maximum(self):
        self.client.force_authenticate(self.owner)
        short = self.client.get(self.url, {'max_locations': 4}).json()
        self.assertEqual((short['locations'], short['location_count']), ([], 5))
        whole = self.client.get(self.url, {'max_locations': 5}).json()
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
