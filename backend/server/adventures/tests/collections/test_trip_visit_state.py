"""
A trip's visit state per location (``trip_visit`` in the collection payload): who went on a counted
visit of this trip (``trip_visits_q`` and ``counts_for``) and on which local dates.
"""
from adventures.models import Location, Visit
from adventures.services.travelers import trip_visits
from adventures.services.visit_access import visible_visits_q
from adventures.tests.travelers.helpers import TravelerTestBase


class TripVisitStateTests(TravelerTestBase):
    def _state(self, user, location=None):
        self.as_user(user)
        response = self.client.get(f'/api/collections/{self.trip.id}/')
        self.assertEqual(response.status_code, 200, response.content)
        place = location or self.hut
        row = next(r for r in response.json()['locations'] if r['id'] == str(place.id))
        return row['trip_visit']

    def test_trip_visit_state_you_vs_others(self):
        self.visit([self.editor], start='2026-06-02T00:00:00Z', collection=self.trip)

        self.assertEqual(self._state(self.editor), {'you': True, 'others': [], 'dates': ['2026-06-02']})
        self.assertEqual(
            self._state(self.owner),
            {'you': False, 'others': [{'uuid': str(self.editor.uuid), 'name': 'editor'}], 'dates': ['2026-06-02']},
        )

    def test_visit_from_other_year_not_counted_for_trip(self):
        # The same days a year earlier, with no trip: not this trip's visit, though the owner went.
        self.visit([self.owner], start='2025-06-02T00:00:00Z')

        self.assertEqual(self._state(self.owner), {'you': False, 'others': [], 'dates': []})

    def test_trip_visits_exclude_unlinked_locations(self):
        # Marked from the trip, then its location was taken out of the trip.
        cabin = Location.objects.create(user=self.owner, name='Cabin', is_public=False)
        visit = self.visit([self.owner], location=cabin, collection=self.trip)

        self.assertNotIn(visit, trip_visits(self.trip))

    def test_legacy_evening_visit_west_of_utc_counts_on_its_local_day(self):
        # 7 PM to 9:30 PM in New York on the trip's last day (June 3) is 00:00Z-01:30Z on June 4.
        visit = self.visit(
            [self.editor], start='2026-06-04T00:00:00Z', end_date='2026-06-04T01:30:00Z', timezone='America/New_York',
        )
        # 1 AM on June 4 in Auckland is still June 3 in UTC: after the trip.
        late = self.visit(
            [self.editor], start='2026-06-03T13:00:00Z', end_date='2026-06-03T14:00:00Z', timezone='Pacific/Auckland',
        )

        self.assertIn(visit, trip_visits(self.trip))
        self.assertNotIn(late, trip_visits(self.trip))
        # The viewer sees it only as one of the trip's visits.
        seen = set(Visit.objects.filter(visible_visits_q(self.viewer)).values_list('pk', flat=True))
        self.assertIn(visit.pk, seen)
        self.assertNotIn(late.pk, seen)
        self.assertEqual(self._state(self.viewer)['dates'], ['2026-06-03'])

    def test_a_locations_visit_names_the_trip_it_was_marked_from(self):
        self.visit([self.editor], collection=self.trip)
        self.visit([self.owner], start='2025-06-02T00:00:00Z')

        self.as_user(self.owner)
        visits = self.client.get(f'/api/locations/{self.hut.id}/').json()['visits']
        self.assertEqual(sorted((v['collection_name'] or '') for v in visits), ['', 'Lofoten'])

        # Out of the trip, it no longer names it: the trip does not hold the location.
        self.hut.collections.remove(self.trip)
        self.as_user(self.owner)
        visits = self.client.get(f'/api/locations/{self.hut.id}/').json()['visits']
        self.assertEqual([v['collection_name'] for v in visits], [None, None])
