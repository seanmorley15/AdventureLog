"""A trip has at most ``MAX_DAYS`` days, however its days are made. One that is already longer stays usable."""

from datetime import date
from unittest.mock import patch

from adventures.models import Collection, CollectionItineraryDay, CollectionItineraryItem, Visit
from adventures.services.calendar_events import _plan_events
from adventures.services.day_plan import DayPlanError
from adventures.services.day_plan.constants import MAX_DAYS
from adventures.services.exports.pdf.data import group_itinerary_days
from adventures.tests.day_plan.base import DayPlanTestBase, ct, plan_request, utc

HUGE = 100_000_000


class MaxDaysTests(DayPlanTestBase):
    def create(self, **body):
        return self.client.post('/api/collections/', {'name': 'Trip', 'type': 'trip', **body}, format='json')

    def count(self, trip):
        return CollectionItineraryDay.objects.filter(collection=trip).count()

    def trip_of(self, days):
        trip = Collection.objects.get(id=self.create(day_count=1).json()['id'])
        CollectionItineraryDay.objects.bulk_create(
            CollectionItineraryDay(collection=trip, index=index) for index in range(2, days + 1)
        )
        return trip

    def assertRefused(self, response):
        self.assertEqual(response.status_code, 400, response.content[:500])

    def test_creating_a_trip(self):
        self.assertEqual(self.create(day_count=MAX_DAYS).status_code, 201)
        for body in (
            {'day_count': MAX_DAYS + 1}, {'day_count': HUGE}, {'day_count': HUGE, 'start_date': '2026-01-01'},
            {'start_date': '0001-01-01', 'end_date': '9999-12-31'},
        ):
            with self.subTest(body):
                self.assertRefused(self.create(**body))
        self.assertEqual(Collection.objects.count(), 1)

    def test_changing_a_trip(self):
        trip = self.trip_of(3)
        for count in (MAX_DAYS + 1, HUGE):
            self.assertRefused(plan_request(self.client, trip, 'duration', {'day_count': count}))
            self.assertRefused(self.client.patch(f'/api/collections/{trip.id}/', {'day_count': count}, format='json'))
        self.assertEqual(self.count(trip), 3)
        self.assertEqual(plan_request(self.client, trip, 'duration', {'day_count': MAX_DAYS}).status_code, 200)

    def test_a_folder_that_becomes_a_trip(self):
        folder = Collection.objects.create(user=self.user, name='Folder', type='folder')
        self.assertRefused(self.client.patch(
            f'/api/collections/{folder.id}/',
            {'type': 'trip', 'start_date': '0001-01-01', 'end_date': '9999-12-31'}, format='json',
        ))

    def test_a_dated_trip_without_days(self):
        trip = self.make_trip(start=date(1, 1, 1), end=date(9999, 12, 31))
        for action, body in (
            ('plan-by-days', {}), ('plan-by-days', {'day_count': HUGE}), ('duration', {'day_count': HUGE}),
            ('days/insert', {}), ('auto-generate', {}),
        ):
            with self.subTest(action, body=body):
                self.assertRefused(plan_request(self.client, trip, action, body))
        with self.assertRaises(DayPlanError):
            group_itinerary_days(trip)
        self.assertEqual(self.count(trip), 0)

    def test_adding_one_day_at_a_time(self):
        trip = self.trip_of(3)
        day = CollectionItineraryDay.objects.get(collection=trip, index=1)
        with patch('adventures.services.day_plan.errors.MAX_DAYS', 3):
            self.assertRefused(plan_request(self.client, trip, 'days/insert'))
            self.assertRefused(plan_request(self.client, trip, 'days/duplicate', {'day': str(day.pk)}))
        self.assertEqual(self.count(trip), 3)

    def test_a_trip_that_is_already_longer_can_be_edited_and_shortened(self):
        trip = self.trip_of(6)
        with patch('adventures.services.day_plan.errors.MAX_DAYS', 3):
            renamed = self.client.patch(
                f'/api/collections/{trip.id}/', {'name': 'New', 'day_count': 6, 'start_date': '2026-01-01'}, format='json',
            )
            self.assertEqual(renamed.status_code, 200, renamed.content)
            self.assertEqual(renamed.json()['end_date'], '2026-01-06')
            shorter = plan_request(self.client, trip, 'duration', {'day_count': 5})
            self.assertEqual(shorter.status_code, 200, shorter.content)
            self.assertRefused(plan_request(self.client, trip, 'duration', {'day_count': 6}))

    def test_a_very_long_visit_still_hides_its_stops_from_the_calendar(self):
        trip = self.trip_of(1)
        trip.start_date = date(2026, 6, 1)
        trip.save()
        place = self.location('Home', trip)
        day = CollectionItineraryDay.objects.get(collection=trip)
        CollectionItineraryItem.objects.create(
            collection=trip, day=day, date=day.date, content_type=ct(type(place)), object_id=place.id, order=0,
        )
        self.assertEqual(len(_plan_events(self.user, None, None)), 1)
        visit = Visit.objects.create(location=place, start_date=utc(1, 1, 1), end_date=utc(9999, 12, 31))
        visit.travelers.add(self.user)
        self.assertEqual(_plan_events(self.user, None, None), [])
