"""Marking visited from a trip records the trip on the visit, also for a trip location not on the plan."""
from datetime import date

from adventures.models import Collection, Location, Visit
from adventures.services.day_plan import get_day_by_index
from adventures.tests.travelers.helpers import TravelerTestBase


class MarkVisitedTripTests(TravelerTestBase):
    def log_stop(self, user):
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )

    def add_visit(self, user, location, collection, start='2026-06-02T00:00:00Z'):
        self.as_user(user)
        return self.client.post('/api/visits/', {
            'location': str(location.id), 'collection': str(collection.id), 'start_date': start, 'end_date': start,
        }, format='json')

    def test_mark_visited_on_a_stop_sets_the_trip(self):
        response = self.log_stop(self.editor)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Visit.objects.get(pk=response.data['visit']['id']).collection_id, self.trip.id)
        self.assertEqual(str(response.data['visit']['collection']), str(self.trip.id))

    def test_mark_day_visited_sets_the_trip(self):
        self.as_user(self.editor)
        day = get_day_by_index(self.trip, 1)
        response = self.client.post(f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/', {}, format='json')
        self.assertIn(response.status_code, (200, 201), response.data)
        self.assertEqual(set(Visit.objects.filter(location=self.hut).values_list('collection_id', flat=True)),
                         {self.trip.id})

    def test_reusing_a_visit_with_no_trip_gives_it_this_trip(self):
        visit = self.visit([self.owner], end_date='2026-06-01T23:59:59Z')
        response = self.log_stop(self.editor)
        self.assertEqual(response.data['visit']['id'], str(visit.id))
        visit.refresh_from_db()
        self.assertEqual(visit.collection_id, self.trip.id)

    def test_another_trips_visit_on_the_same_dates_is_not_reused(self):
        other = Collection.objects.create(
            user=self.owner, name='Other', type='trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3)
        )
        self.hut.collections.add(other)
        theirs = self.visit([self.owner], end_date='2026-06-01T23:59:59Z', collection=other)

        response = self.log_stop(self.owner)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotEqual(response.data['visit']['id'], str(theirs.id))

    def test_mark_visited_on_a_location_not_on_the_plan(self):
        cabin = Location.objects.create(user=self.owner, name='Cabin')
        cabin.collections.add(self.trip)

        response = self.add_visit(self.editor, cabin, self.trip)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Visit.objects.get(pk=response.data['id']).collection_id, self.trip.id)

    def test_collection_must_be_editable_and_hold_the_location(self):
        self.assertEqual(self.add_visit(self.viewer, self.hut, self.trip).status_code, 403)
        elsewhere = Collection.objects.create(user=self.owner, name='Elsewhere', type='trip')
        self.assertEqual(self.add_visit(self.owner, self.hut, elsewhere).status_code, 403)
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def mark_ideas_stop(self, user, day):
        from adventures.services.day_plan import move_placement

        move_placement(self.trip, self.stop, day=None)
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {'date': day}, format='json'
        )

    def test_marking_from_a_dated_trip_keeps_the_visit_within_its_dates_for_the_owner_too(self):
        response = self.mark_ideas_stop(self.owner, '2026-05-15')
        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_outside_trip'))
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def test_an_older_visit_outside_the_trip_dates_is_not_claimed(self):
        older = self.visit([self.owner], start='2026-05-15T00:00:00Z', end_date='2026-05-15T00:00:00Z')
        response = self.mark_ideas_stop(self.owner, '2026-05-15')
        self.assertEqual(response.status_code, 400, response.data)
        older.refresh_from_db()
        self.assertIsNone(older.collection_id)
