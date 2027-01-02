"""A trip's visits: the ones marked from it, plus older visits with no trip that started on its dates."""
from datetime import date

from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, Location
from adventures.services.day_plan import convert_collection, place_object
from adventures.services.travelers import trip_visits
from adventures.tests.travelers.helpers import TravelerTestBase


class TripVisitsTests(TravelerTestBase):
    def test_undated_trip_keeps_a_visit_after_its_stop_is_removed(self):
        ideas = Collection.objects.create(user=self.owner, name='Weekend ideas', type='trip')
        convert_collection(ideas)
        ideas.shared_with.add(self.editor, self.viewer)
        self.hut.collections.remove(self.trip)
        self.hut.collections.add(ideas)
        stop, _ = place_object(ideas, ContentType.objects.get_for_model(Location), self.hut.id)
        visit = self.visit([self.editor], collection=ideas)
        stop.logged_visit = visit
        stop.save()

        stop.delete()

        self.as_user(self.viewer)
        self.assertEqual(self.client.get(f'/api/visits/{visit.id}/').status_code, 200)
        listed = self.client.get(f'/api/locations/{self.hut.id}/').json()['visits']
        self.assertEqual([v['id'] for v in listed], [str(visit.id)])

    def test_a_visit_of_another_trip_is_not_this_trips(self):
        other = Collection.objects.create(
            user=self.owner, name='Other', type='trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3)
        )
        self.hut.collections.add(other)
        visit = self.visit([self.owner], collection=other)

        self.assertNotIn(visit, trip_visits(self.trip))
        self.assertIn(visit, trip_visits(other))

    def test_an_older_visit_with_no_trip_still_follows_the_dates(self):
        inside = self.visit([self.owner], start='2026-06-02T00:00:00Z')
        outside = self.visit([self.owner], start='2026-05-01T00:00:00Z')

        visits = list(trip_visits(self.trip))
        self.assertIn(inside, visits)
        self.assertNotIn(outside, visits)
