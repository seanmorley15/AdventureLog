from rest_framework.test import APITestCase

from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, ContentImage, Location
from core.geo import make_point
from users.models import CustomUser

PRIVATE_FIELDS = ('has_password', 'disable_password', 'shared_collection_count', 'pending_collection_invite_count')


class PublicProfileFieldTests(APITestCase):
    def setUp(self):
        self.viewer = CustomUser.objects.create_user(
            username='profile-viewer', email='profile-viewer@example.com', password='testpassword123'
        )
        self.person = CustomUser.objects.create_user(
            username='profile-person', email='profile-person@example.com', password='testpassword123',
            public_profile=True,
        )
        Collection.objects.create(user=self.viewer, name='Theirs').shared_with.add(self.person)

    def test_detail_view_hides_account_fields_of_other_users(self):
        self.client.force_authenticate(user=self.viewer)

        response = self.client.get(f'/api/users/{self.person.username}/')

        self.assertEqual(response.status_code, 200)
        user = response.json()['user']
        self.assertEqual(user['username'], 'profile-person')
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, user)

    def test_detail_view_works_for_anonymous_visitors_and_hides_account_fields(self):
        response = self.client.get(f'/api/users/{self.person.username}/')

        self.assertEqual(response.status_code, 200)
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, response.json()['user'])

    def test_list_view_hides_account_fields(self):
        self.client.force_authenticate(user=self.viewer)

        response = self.client.get('/api/users/')

        self.assertEqual(response.status_code, 200)
        people = response.json()['results']
        self.assertEqual([p['username'] for p in people], ['profile-person'])
        for field in PRIVATE_FIELDS:
            self.assertNotIn(field, people[0])

    def test_list_view_is_paged_searched_and_ordered(self):
        for username, first, staff in (('zed', 'Anna', False), ('bob', '', True), ('cy', 'Cyrus', False)):
            CustomUser.objects.create_user(
                username=username, email=f'{username}@example.com', password='testpassword123', first_name=first,
                last_name='Stone', is_staff=staff, public_profile=True,
            )
        self.client.force_authenticate(user=self.viewer)

        def names(**params):
            return [p['username'] for p in self.client.get('/api/users/', params).json()['results']]

        self.assertEqual(names(), ['zed', 'bob', 'cy', 'profile-person'])
        self.assertEqual(names(ordering='-name'), ['profile-person', 'cy', 'bob', 'zed'])
        self.assertEqual(names(q='anna sto'), ['zed'])
        self.assertEqual(names(is_staff='true'), ['bob'])
        page = self.client.get('/api/users/', {'page': 2, 'page_size': 3}).json()
        self.assertEqual((page['count'], [p['username'] for p in page['results']]), (4, ['profile-person']))

    def test_own_metadata_still_includes_account_fields(self):
        self.client.force_authenticate(user=self.person)

        response = self.client.get('/api/account/')

        self.assertEqual(response.status_code, 200)
        for field in PRIVATE_FIELDS:
            self.assertIn(field, response.json()['user'])


class PublicProfileListingTests(APITestCase):
    """The pieces the profile page loads: slim paged locations, map pins and public-only counts."""

    def setUp(self):
        from django.contrib.gis.geos import Point

        from adventures.models import Location

        self.person = CustomUser.objects.create_user(
            username='lister', email='lister@example.com', password='testpassword123', public_profile=True
        )
        self.viewer = CustomUser.objects.create_user(
            username='looker', email='looker@example.com', password='testpassword123'
        )
        for i in range(3):
            Location.objects.create(
                user=self.person, name=f'Public {i}', is_public=True, coordinates=Point(20 + i, 10 + i, srid=4326)
            )
        Location.objects.create(user=self.person, name='Secret', is_public=False, coordinates=Point(2, 1, srid=4326))
        Location.objects.create(user=self.person, name='No coords', is_public=True)

    def test_locations_are_public_only_and_paginated(self):
        response = self.client.get(f'/api/users/{self.person.username}/locations/?page_size=2')

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['count'], 4)
        self.assertEqual(len(body['results']), 2)
        self.assertNotIn('Secret', [r['name'] for r in body['results']])
        self.assertNotIn('visits', body['results'][0])

    def test_locations_can_be_ordered_by_name(self):
        response = self.client.get(f'/api/users/{self.person.username}/locations/?ordering=name')

        names = [r['name'] for r in response.json()['results']]
        self.assertEqual(names, sorted(names))

    def _only_someone_else_visited(self):
        from adventures.models import Location, Visit

        visit = Visit.objects.create(
            location=Location.objects.get(user=self.person, name='Public 0'), start_date='2026-01-01T00:00:00Z'
        )
        visit.travelers.set([self.viewer])

    def test_visited_on_the_profile_means_the_owner_went(self):
        self._only_someone_else_visited()

        listed = self.client.get(f'/api/users/{self.person.username}/locations/').json()['results']
        self.assertFalse(any(row['is_visited'] for row in listed))
        pins = self.client.get(f'/api/users/{self.person.username}/pins/').json()
        self.assertFalse(any(pin['is_visited'] for pin in pins))

    def test_pins_skip_private_and_coordinate_less_locations(self):
        response = self.client.get(f'/api/users/{self.person.username}/pins/')

        self.assertEqual(response.status_code, 200)
        pins = sorted(response.json(), key=lambda p: p['name'])
        self.assertEqual([p['name'] for p in pins], ['Public 0', 'Public 1', 'Public 2'])
        self.assertEqual((pins[0]['latitude'], pins[0]['longitude']), (10.0, 20.0))

    def test_detail_can_leave_locations_out(self):
        response = self.client.get(f'/api/users/{self.person.username}/?locations=false')

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('locations', response.json())
        self.assertIn('collections', response.json())

    def test_stats_count_only_what_is_public_for_other_people(self):
        theirs = self.client.get(f'/api/users/{self.person.username}/stats/').json()
        self.assertEqual(theirs['location_count'], 4)

        self.client.force_authenticate(user=self.person)
        own = self.client.get(f'/api/users/{self.person.username}/stats/').json()
        self.assertEqual(own['location_count'], 5)

    def test_private_profile_is_404_for_the_new_endpoints(self):
        hidden = CustomUser.objects.create_user(
            username='hidden', email='hidden@example.com', password='testpassword123'
        )
        for path in ('locations', 'pins'):
            self.assertEqual(self.client.get(f'/api/users/{hidden.username}/{path}/').status_code, 404)


class PublicStatsMatchTheListsTests(APITestCase):
    """
    Other people see counts of what the profile lists: World Travel rows from someone else's shared
    trip, private places and their tracks are not counted ("12 countries · 0 locations").
    """

    def setUp(self):
        from adventures.models import Activity, Location, Visit
        from core.geo import make_point
        from worldtravel.models import City, Country, Region, VisitedCity, VisitedRegion

        self.roamer = CustomUser.objects.create_user(
            username='roamer', email='roamer@example.com', password='testpassword123', public_profile=True
        )
        host = CustomUser.objects.create_user(username='host', email='host@example.com', password='testpassword123')
        self.places = {}
        for code, region_id in (('FR', 'FR-ARA'), ('NO', 'NO-18'), ('IT', 'IT-25'), ('ES', 'ES-CT')):
            country = Country.objects.create(name=code, country_code=code, coordinates=make_point(1, 1))
            region = Region.objects.create(id=region_id, name=region_id, country=country)
            city = City.objects.create(id=f'{region_id}-1', name=f'{region_id} city', region=region)
            self.places[code] = {'country': country, 'region': region, 'city': city}

        def visited(owner, code, *, distance=None, **fields):
            location = Location.objects.create(user=owner, name=f'{owner.username} {code}', **self.places[code], **fields)
            visit = Visit.objects.create(location=location, start_date='2026-06-01T00:00:00Z')
            visit.travelers.set([self.roamer])
            VisitedRegion.objects.get_or_create(user=self.roamer, region=self.places[code]['region'])
            VisitedCity.objects.get_or_create(user=self.roamer, city=self.places[code]['city'])
            if distance:
                Activity.objects.create(user=self.roamer, visit=visit, name='Run', sport_type='Run', distance=distance)
            return location

        # Their World Travel comes from the host's shared trip: none of those places is theirs.
        trip = Collection.objects.create(user=host, name='Shared trip')
        trip.shared_with.add(self.roamer)
        for code in ('FR', 'NO'):
            visited(host, code, distance=10000.0).collections.add(trip)
        self.visited = visited

    def public(self):
        self.client.force_authenticate(user=None)
        stats = self.client.get(f'/api/users/{self.roamer.username}/stats/').json()
        listed = self.client.get(f'/api/users/{self.roamer.username}/').json()['locations']
        return stats, listed

    def assert_counts_match(self, stats, listed):
        went = [row for row in listed if row['is_visited']]
        tracks = [a for row in went for visit in row['visits'] for a in visit['activities']]
        self.assertEqual(stats['location_count'], len(listed))
        self.assertEqual(stats['visited_location_count'], len(went))
        self.assertEqual(stats['visited_country_count'], len({row['country']['id'] for row in went}))
        self.assertEqual(stats['visited_region_count'], len({row['region']['id'] for row in went}))
        self.assertEqual(stats['visited_city_count'], len({row['city']['id'] for row in went}))
        self.assertEqual(stats['activity_count'], len(tracks))
        self.assertEqual(stats['activities_overall']['total_count'], len(tracks))
        self.assertEqual(stats['activity_distance'], sum(a['distance'] for a in tracks))

    def test_public_stats_match_visible_lists(self):
        from adventures.models import Location

        stats, listed = self.public()
        self.assertEqual(listed, [])
        self.assert_counts_match(stats, listed)
        self.assertEqual((stats['visited_country_count'], stats['activity_count']), (0, 0))

        # Their own places: a public one they went to, a private one they went to, a public plan.
        self.visited(self.roamer, 'IT', distance=3000.0, is_public=True)
        self.visited(self.roamer, 'ES', distance=2000.0, is_public=False)
        Location.objects.create(user=self.roamer, name='Someday', is_public=True, **self.places['FR'])

        stats, listed = self.public()
        self.assert_counts_match(stats, listed)
        self.assertEqual(
            (stats['location_count'], stats['visited_location_count'], stats['visited_country_count'],
             stats['visited_region_count'], stats['visited_city_count'], stats['activity_count']),
            (2, 1, 1, 1, 1, 1),
        )
        self.assertEqual(stats['activity_distance'], 3000.0)

        # They see everything they keep.
        self.client.force_authenticate(user=self.roamer)
        own = self.client.get(f'/api/users/{self.roamer.username}/stats/').json()
        self.assertEqual(
            (own['visited_country_count'], own['visited_region_count'], own['visited_city_count'],
             own['activity_count']),
            (4, 4, 4, 4),
        )
        self.assertEqual(own['activity_distance'], 25000.0)


class PublicProfileCollectionCardTests(APITestCase):
    """A card on a profile shows what the trip's story does, unless the reader is on the trip."""

    def setUp(self):
        def person(name, **fields):
            return CustomUser.objects.create_user(
                username=name, email=f'{name}@example.com', password='testpassword123', **fields
            )

        self.owner, self.member, self.reader = person('pc-owner', public_profile=True), person('pc-member'), person('pc-reader')
        self.trip = Collection.objects.create(user=self.owner, name='Alps', visibility='public')
        self.trip.shared_with.add(self.member)
        place = Location.objects.create(user=self.owner, name='Hut')
        place.collections.add(self.trip)
        photo = ContentImage(
            user=self.owner, content_type=ContentType.objects.get_for_model(Location), object_id=place.pk,
            image='images/hut.webp', coordinates=make_point(6.8, 45.9), source_url='https://example.com/hut',
        )
        ContentImage.objects.bulk_create([photo])
        self.trip.primary_image = photo
        self.trip.save()

    def card(self, user=None):
        self.client.force_authenticate(user=user)
        return self.client.get('/api/users/pc-owner/').json()['collections'][0]

    def test_a_reader_gets_no_members_and_no_photo_locations(self):
        for reader in (None, self.reader):
            card = self.card(reader)
            self.assertEqual(([p['username'] for p in card['collaborators']], card['shared_with']), (['pc-owner'], []))
            self.assertEqual(card['location_count'], 1)
            for photo in (card['primary_image'], *card['location_images']):
                self.assertTrue(photo['image'])
                for hidden in ('latitude', 'longitude', 'user', 'source_url', 'immich_id'):
                    self.assertNotIn(hidden, photo)

    def test_photo_locations_follow_the_storys_coordinates(self):
        self.trip.story_groups = {'coordinates': True}
        self.trip.save()
        self.assertAlmostEqual(float(self.card()['location_images'][0]['latitude']), 45.9)

    def test_the_owner_and_members_get_the_whole_card(self):
        for person in (self.owner, self.member):
            card = self.card(person)
            self.assertEqual(card['shared_with'], [str(self.member.uuid)])
            self.assertIn('latitude', card['location_images'][0])
