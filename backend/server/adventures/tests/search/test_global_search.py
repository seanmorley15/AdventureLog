from rest_framework.test import APITestCase

from adventures.models import Activity, Checklist, Collection, Location, Lodging, Note
from users.models import CustomUser
from worldtravel.models import City, Country, Region, VisitedCity


class GlobalSearchAPITestCase(APITestCase):
    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username='search-owner',
            email='search-owner@example.com',
            password='testpassword123',
            public_profile=True,
            first_name='Search',
            last_name='Owner',
        )
        self.collaborator = CustomUser.objects.create_user(
            username='search-collab',
            email='search-collab@example.com',
            password='testpassword123',
        )
        self.country = Country.objects.create(name='France', country_code='FR')
        self.region = Region.objects.create(id='FR-75', name='Paris Region', country=self.country)
        self.city = City.objects.create(id='FR-75-paris', name='Paris City', region=self.region)

        self.collection = Collection.objects.create(
            user=self.owner,
            name='Europe Trip',
            description='Summer in Paris',
        )
        self.shared_collection = Collection.objects.create(
            user=self.owner,
            name='Shared Adventure',
            description='Collaborative plans',
        )
        self.shared_collection.shared_with.add(self.collaborator)

        self.location = Location.objects.create(
            user=self.owner,
            name='Eiffel Tower Visit',
            description='Evening lights in Paris',
            location='Paris, France',
            country=self.country,
        )
        self.note = Note.objects.create(
            user=self.owner,
            name='Paris Notes',
            content='Remember croissants',
            collection=self.collection,
        )
        self.lodging = Lodging.objects.create(
            user=self.owner,
            name='Left Bank Hotel',
            description='Near the Seine in Paris',
            location='Paris, France',
            collection=self.collection,
        )
        self.checklist = Checklist.objects.create(
            user=self.owner,
            name='Paris Packing List',
            collection=self.collection,
        )

        VisitedCity.objects.create(user=self.owner, city=self.city)

    def test_empty_query_returns_400(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()['fields']), {'q'})

    def test_short_query_returns_400(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=a')
        self.assertEqual(response.status_code, 400)
        self.assertIn('at least 2 characters', response.json()['detail'])

    def test_location_hit_returns_lightweight_shape(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=paris')
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertEqual(payload['query'], 'paris')
        self.assertIn('results', payload)
        self.assertIn('facets', payload)

        location_hits = [hit for hit in payload['results'] if hit['type'] == 'location']
        self.assertTrue(location_hits)
        hit = location_hits[0]
        self.assertEqual(hit['title'], 'Eiffel Tower Visit')
        self.assertEqual(hit['url'], f'/locations/{self.location.id}')
        self.assertIn('score', hit)
        self.assertNotIn('visits', hit)

    def test_shared_collection_searchable_by_collaborator(self):
        self.client.force_authenticate(user=self.collaborator)
        response = self.client.get('/api/search/?q=shared')
        self.assertEqual(response.status_code, 200)

        collection_hits = [hit for hit in response.json()['results'] if hit['type'] == 'collection']
        self.assertEqual(len(collection_hits), 1)
        self.assertEqual(collection_hits[0]['title'], 'Shared Adventure')
        self.assertTrue(collection_hits[0]['meta']['is_shared'])

    def test_city_hit_includes_visited_meta_without_visit_list(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=paris')
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertNotIn('visited_cities', payload)
        self.assertNotIn('visited_regions', payload)

        city_hits = [hit for hit in payload['results'] if hit['type'] == 'city']
        self.assertTrue(city_hits)
        self.assertTrue(city_hits[0]['meta']['is_visited'])

    def test_types_filter_limits_results(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=paris&types=note')
        self.assertEqual(response.status_code, 200)

        payload = response.json()
        self.assertTrue(all(hit['type'] == 'note' for hit in payload['results']))
        self.assertEqual(payload['facets'].keys(), {'note'})

    def test_sub_entity_types_are_included(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=paris')
        self.assertEqual(response.status_code, 200)

        result_types = {hit['type'] for hit in response.json()['results']}
        self.assertIn('note', result_types)
        self.assertIn('lodging', result_types)
        self.assertIn('checklist', result_types)

    def test_pagination_uses_offset(self):
        self.client.force_authenticate(user=self.owner)
        first_page = self.client.get('/api/search/?q=paris&limit=1&offset=0').json()
        second_page = self.client.get('/api/search/?q=paris&limit=1&offset=1').json()

        self.assertEqual(first_page['limit'], 1)
        self.assertEqual(first_page['offset'], 0)
        self.assertEqual(len(first_page['results']), 1)
        if second_page['results']:
            self.assertNotEqual(first_page['results'][0]['id'], second_page['results'][0]['id'])

    def test_partial_location_name_match(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?q=eiff&types=location')
        self.assertEqual(response.status_code, 200)

        location_hits = [hit for hit in response.json()['results'] if hit['type'] == 'location']
        self.assertTrue(location_hits)
        self.assertEqual(location_hits[0]['title'], 'Eiffel Tower Visit')

    def test_the_old_query_parameter_is_not_accepted(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get('/api/search/?query=eiffel')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()['fields']), {'q'})


class SearchRankingTests(APITestCase):
    """The name decides first, then the kind of thing."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(username='ranker', password='pw-123456789')
        self.client.force_authenticate(user=self.user)

    def _titles(self, query, **params):
        response = self.client.get('/api/search/', {'q': query, **params})
        self.assertEqual(response.status_code, 200)
        return [(hit['type'], hit['title']) for hit in response.json()['results']]

    def test_equal_then_starting_then_containing_then_other_text(self):
        Location.objects.create(user=self.user, name='Ramen shop', description='The best in Japan')
        Location.objects.create(user=self.user, name='Little Japan')
        Location.objects.create(user=self.user, name='Japan Alps hut')
        Collection.objects.create(user=self.user, name='Winter in japan')
        Collection.objects.create(user=self.user, name='Japan 2026')
        Country.objects.create(name='Japan', country_code='JP')
        self.assertEqual(
            self._titles('japan'),
            [
                ('country', 'Japan'),
                ('collection', 'Japan 2026'),
                ('location', 'Japan Alps hut'),
                ('collection', 'Winter in japan'),
                ('location', 'Little Japan'),
                ('location', 'Ramen shop'),
            ],
        )

    def test_a_trip_comes_before_places_that_only_mention_it(self):
        for number in range(12):
            Location.objects.create(user=self.user, name=f'Hut {number}', location='Patagonia, Argentina')
        Collection.objects.create(user=self.user, name='Patagonia')
        self.assertEqual(self._titles('patagonia', limit=8)[0], ('collection', 'Patagonia'))

    def test_country_code_and_full_name_count_as_equal(self):
        Country.objects.create(name='France', country_code='FR')
        Location.objects.create(user=self.user, name='Fresno')
        self.assertEqual(self._titles('fr')[0], ('country', 'France'))
        CustomUser.objects.create_user(
            username='zz9', password='pw-123456789', first_name='Ada', last_name='Byron', public_profile=True
        )
        Location.objects.create(user=self.user, name='Ada Byron street')
        self.assertEqual(self._titles('ada byron')[0], ('user', 'Ada Byron'))

    def test_pages_hold_every_result_once(self):
        country = Country.objects.create(name='Portugal', country_code='PT')
        region = Region.objects.create(id='PT-1', name='Lagos region', country=country)
        # More than one page of a single kind, with equal names, and past 50.
        for number in range(40):
            City.objects.create(id=f'PT-1-{number}', name='Lagos', region=region)
        for _ in range(30):
            Location.objects.create(user=self.user, name='Lagos')
        seen, offset = [], 0
        while True:
            page = self.client.get('/api/search/', {'q': 'lagos', 'limit': 20, 'offset': offset}).json()
            if not page['results']:
                break
            seen += [(hit['type'], hit['id']) for hit in page['results']]
            offset += 20
        self.assertEqual(len(seen), 71)
        self.assertEqual(len(set(seen)), 71)
        self.assertEqual(page['count'], 71)


class MemberSearchTests(APITestCase):
    """A member finds what anyone added to a trip they are on; someone outside it finds none of it."""

    def setUp(self):
        from datetime import date

        from adventures.services.day_plan import get_day_by_index
        from adventures.services.day_plan.conversion import convert_collection

        self.owner = CustomUser.objects.create_user(username='kyoto-owner', password='pw-123456789')
        self.member = CustomUser.objects.create_user(username='kyoto-member', password='pw-123456789')
        self.outsider = CustomUser.objects.create_user(username='kyoto-outsider', password='pw-123456789')
        self.trip = Collection.objects.create(
            user=self.owner, name='Kyoto', type='trip', start_date=date(2026, 4, 1), end_date=date(2026, 4, 3)
        )
        convert_collection(self.trip)
        self.trip.shared_with.add(self.member)
        self.lodging = Lodging.objects.create(user=self.owner, name='Gion Ryokan', collection=self.trip)
        self.shrine = Location.objects.create(user=self.owner, name='Fushimi Inari Shrine', is_public=False)
        self.shrine.collections.add(self.trip)
        self.day = get_day_by_index(self.trip, 2)
        self.hike = Activity.objects.create(user=self.owner, day=self.day, name='Mount Inari hike')

    def _hits(self, user, query):
        self.client.force_authenticate(user=user)
        response = self.client.get(f'/api/search/?q={query}')
        self.assertEqual(response.status_code, 200)
        return {(hit['type'], hit['id']): hit for hit in response.json()['results']}

    def test_member_finds_lodging_added_by_owner(self):
        hits = self._hits(self.member, 'ryokan')
        hit = hits[('lodging', str(self.lodging.id))]
        self.assertEqual(hit['url'], f'/collections/{self.trip.id}')
        self.assertEqual(hit['meta']['collection_name'], 'Kyoto')

    def test_member_finds_a_location_in_the_trip_they_never_visited(self):
        hits = self._hits(self.member, 'fushimi')
        self.assertEqual(hits[('location', str(self.shrine.id))]['url'], f'/locations/{self.shrine.id}')

    def test_non_member_does_not_find_what_is_in_the_trip(self):
        for query in ('ryokan', 'fushimi', 'inari hike'):
            self.assertEqual(self._hits(self.outsider, query), {}, query)

    def test_day_activity_links_to_its_day(self):
        for user in (self.owner, self.member):
            hit = self._hits(user, 'inari hike')[('activity', str(self.hike.id))]
            self.assertEqual(hit['url'], f'/collections/{self.trip.id}?view=itinerary&day={self.day.index}')
            self.assertEqual(hit['subtitle'], 'Kyoto')

    def test_ideas_activity_links_to_its_trip(self):
        self.hike.day = None
        self.hike.collection = self.trip
        self.hike.save()
        hit = self._hits(self.member, 'inari hike')[('activity', str(self.hike.id))]
        self.assertEqual(hit['url'], f'/collections/{self.trip.id}')

    def test_former_member_does_not_find_their_day_activity_in_the_trip(self):
        # It stays in the trip when they leave; like the activity list, search only shows it to members.
        walk = Activity.objects.create(user=self.member, day=self.day, name='Bamboo grove walk')
        self.assertIn(('activity', str(walk.id)), self._hits(self.member, 'bamboo'))
        self.trip.shared_with.remove(self.member)
        self.assertEqual(self._hits(self.member, 'bamboo'), {})
