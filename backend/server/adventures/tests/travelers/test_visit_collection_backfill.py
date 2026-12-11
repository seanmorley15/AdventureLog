"""A visit remembers the trip it was logged from: the migration fills it in from the itinerary links."""
import importlib
from datetime import date

from django.apps import apps as django_apps
from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, Location, Visit
from adventures.services.day_plan import convert_collection, get_day_by_index, place_object
from adventures.tests.travelers.helpers import TravelerTestBase

backfill = importlib.import_module('adventures.migrations.0100_visit_collection').backfill


class VisitCollectionBackfillTests(TravelerTestBase):
    def stop_in(self, trip):
        item, _ = place_object(
            trip, ContentType.objects.get_for_model(Location), self.hut.id, day=get_day_by_index(trip, 1)
        )
        return item

    def test_backfill_sets_the_trip_that_logged_it(self):
        other = Collection.objects.create(
            user=self.owner, name='Later', type='trip', start_date=date(2026, 7, 1), end_date=date(2026, 7, 2)
        )
        convert_collection(other)
        self.hut.collections.add(other)
        later_stop = self.stop_in(other)

        logged_once = self.visit([self.owner])
        logged_twice = self.visit([self.owner], start='2026-06-02T00:00:00Z')
        unlogged = self.visit([self.owner], start='2026-06-03T00:00:00Z')
        self.stop.logged_visit = logged_twice
        self.stop.save()
        later_stop.logged_visit = logged_twice
        later_stop.save()
        extra = self.stop_in(self.trip)
        extra.logged_visit = logged_once
        extra.save()
        Visit.objects.update(collection=None)

        backfill(django_apps, None)

        for visit in (logged_once, logged_twice, unlogged):
            visit.refresh_from_db()
        self.assertEqual(logged_once.collection_id, self.trip.id)
        self.assertEqual(logged_twice.collection_id, self.trip.id)  # the earliest link wins
        self.assertIsNone(unlogged.collection_id)
