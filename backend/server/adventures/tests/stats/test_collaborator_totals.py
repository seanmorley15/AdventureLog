"""
A collaborator's totals count the same places as their visited count: the places they own plus
every place they travelled to, so visited never exceeds the total.
"""
from adventures.models import Location, Visit
from adventures.tests.base import AudienceTestBase


class CollaboratorTotalsTests(AudienceTestBase):
    def setUp(self):
        super().setUp()
        # The editor owns two places (one visited) and travelled to ten of the owner's on the trip.
        for n in range(2):
            Location.objects.create(user=self.editor, name=f'Own {n}')
        own = Location.objects.get(name='Own 0')
        Visit.objects.create(location=own, start_date='2026-01-01T00:00:00Z').travelers.set([self.editor])
        for n in range(10):
            place = Location.objects.create(user=self.owner, name=f'Trip {n}')
            place.collections.add(self.trip)
            Visit.objects.create(location=place, start_date='2026-01-01T00:00:00Z').travelers.set([self.editor])
        # A planned visit to one more of the owner's trip places.
        later = Location.objects.create(user=self.owner, name='Later')
        later.collections.add(self.trip)
        Visit.objects.create(location=later, start_date='2099-01-01T00:00:00Z').travelers.set([self.editor])
        self.as_user(self.editor)

    def test_stats_count_the_same_places_as_visited(self):
        stats = self.client.get(f'/api/users/{self.editor.username}/stats/').json()
        self.assertEqual(stats['visited_location_count'], 11)
        self.assertEqual(stats['location_count'], 13)
        dashboard = self.client.get('/api/dashboard/').json()['stats']
        self.assertEqual((dashboard['visited_location_count'], dashboard['location_count']), (11, 13))

    def test_the_list_counts_agree(self):
        body = self.client.get('/api/locations/').json()
        self.assertEqual(body['count'], 13)
        self.assertEqual((body['visited_count'], body['planned_count']), (11, 2))

    def test_a_place_they_no_longer_reach_still_counts_in_both(self):
        # Their history survives: travelled on, but no collection holding it reaches them any more.
        gone = Location.objects.create(user=self.owner, name='Gone')
        Visit.objects.create(location=gone, start_date='2026-01-01T00:00:00Z').travelers.set([self.editor])
        stats = self.client.get(f'/api/users/{self.editor.username}/stats/').json()
        self.assertEqual((stats['visited_location_count'], stats['location_count']), (12, 14))
        self.assertLessEqual(stats['visited_location_count'], stats['location_count'])

    def test_someone_with_no_places_still_has_zero(self):
        self.as_user(self.stranger)
        stats = self.client.get(f'/api/users/{self.stranger.username}/stats/').json()
        self.assertEqual((stats['visited_location_count'], stats['location_count']), (0, 0))
