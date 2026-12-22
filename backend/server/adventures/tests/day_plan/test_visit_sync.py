"""A visited stop always sits on the day of its visit: moving one moves the other."""
from datetime import date, datetime, timezone as dt_timezone
from unittest import mock

from adventures.models import Visit
from adventures.services.day_plan import (
    DayPlanError, delete_day, get_day_by_index, move_day, move_placement, shift_anchor,
)
from adventures.services.day_plan.dates import local_date
from adventures.tests.travelers.helpers import TravelerTestBase

# The trip runs June 1-3 2026; it is 05:00 UTC on June 2, so June 3 has not begun anywhere yet.
NOW = datetime(2026, 6, 2, 5, 0, tzinfo=dt_timezone.utc)


@mock.patch('django.utils.timezone.now', return_value=NOW)
class VisitSyncTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.as_user(self.owner)

    def mark(self, start='2026-06-01T00:00:00Z', end='2026-06-01T00:00:00Z', timezone=None):
        visit = self.visit([self.owner], start=start, end_date=end, timezone=timezone, collection=self.trip)
        self.stop.logged_visit = visit
        self.stop.save()
        return visit

    def visit_day(self, visit):
        visit.refresh_from_db()
        return local_date(visit.start_date, visit.timezone).isoformat()

    def stop_day(self):
        self.stop.refresh_from_db()
        return self.stop.day.index if self.stop.day_id else None

    def test_moving_a_visited_stop_to_another_past_day_moves_its_visit(self, _now):
        visit = self.mark()
        self.assertEqual(self.move_stop(2).status_code, 200)
        self.assertEqual(self.visit_day(visit), '2026-06-02')
        self.assertEqual(visit.start_date, datetime(2026, 6, 2, tzinfo=dt_timezone.utc))  # still all-day

    def test_a_timed_visit_keeps_its_clock_time(self, _now):
        # 14:30 in Oslo.
        visit = self.mark(start='2026-06-01T12:30:00Z', end='2026-06-01T13:30:00Z', timezone='Europe/Oslo')
        self.move_stop(2)
        visit.refresh_from_db()
        self.assertEqual(visit.start_date, datetime(2026, 6, 2, 12, 30, tzinfo=dt_timezone.utc))
        self.assertEqual(visit.end_date, datetime(2026, 6, 2, 13, 30, tzinfo=dt_timezone.utc))

    def test_moving_a_visited_stop_to_a_future_day_is_refused_and_nothing_moves(self, _now):
        visit = self.mark()
        response = self.move_stop(3)
        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_in_future'))
        self.assertIn('Hut', response.data['detail'])
        self.assertEqual((self.stop_day(), self.visit_day(visit)), (1, '2026-06-01'))

    def test_moving_a_visited_stop_to_ideas_keeps_the_visit_date(self, _now):
        visit = self.mark()
        move_placement(self.trip, self.stop, day=None)
        self.assertEqual((self.stop_day(), self.visit_day(visit)), (None, '2026-06-01'))

    def test_shifting_the_trip_moves_its_visits(self, _now):
        visit = self.mark()
        shift_anchor(self.trip, days=-3)
        self.assertEqual(self.visit_day(visit), '2026-05-29')

    def test_a_shift_that_would_put_a_visit_in_the_future_is_refused(self, _now):
        visit = self.mark()
        with self.assertRaises(DayPlanError) as raised:
            shift_anchor(self.trip, days=5)
        self.assertEqual(raised.exception.code, 'visit_in_future')
        self.trip.refresh_from_db()
        self.assertEqual((str(self.trip.start_date), self.visit_day(visit)), ('2026-06-01', '2026-06-01'))

    def test_reordering_days_moves_the_visits_on_them(self, _now):
        visit = self.mark()
        move_day(self.trip, get_day_by_index(self.trip, 1).pk, 2)
        self.assertEqual(self.visit_day(visit), '2026-06-02')

    def test_a_visit_that_was_not_on_its_stops_day_is_left_alone(self, _now):
        # Logged for May 20 although the stop is on June 1 (older data): shifting the trip leaves it.
        visit = self.mark(start='2026-05-20T00:00:00Z', end='2026-05-20T00:00:00Z')
        shift_anchor(self.trip, days=-3)
        self.assertEqual(self.visit_day(visit), '2026-05-20')

    def test_changing_a_trip_visits_date_moves_its_stop(self, _now):
        visit = self.mark()
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.stop_day(), 2)

    def test_the_owner_cannot_move_a_trip_visit_outside_the_trip(self, _now):
        visit = self.mark()
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'start_date': '2026-05-01T00:00:00Z', 'end_date': '2026-05-01T00:00:00Z',
        }, format='json')
        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_outside_trip'))
        self.assertEqual(Visit.objects.get(pk=visit.pk).start_date.date().isoformat(), '2026-06-01')

    def test_deleting_a_day_moves_its_visited_stops_visit_to_the_day_they_go_to(self, _now):
        move_placement(self.trip, self.stop, day=get_day_by_index(self.trip, 2))
        visit = self.mark(start='2026-06-02T00:00:00Z', end='2026-06-02T00:00:00Z')
        delete_day(self.trip, get_day_by_index(self.trip, 2).pk, destination='day',
                   target_day_id=get_day_by_index(self.trip, 1).pk)
        self.assertEqual((self.stop_day(), self.visit_day(visit)), (1, '2026-06-01'))

    def test_a_visit_saved_in_the_future_before_this_rule_does_not_block_rescheduling(self, _now):
        # Saved for June 3 before visits had to be in the past: moving the trip still works.
        move_placement(self.trip, self.stop, day=get_day_by_index(self.trip, 3))
        visit = self.mark(start='2026-06-03T00:00:00Z', end='2026-06-03T00:00:00Z')
        shift_anchor(self.trip, days=1)
        self.assertEqual(self.visit_day(visit), '2026-06-04')

    def test_someone_who_cannot_edit_the_trip_cannot_move_its_visits_dates(self, _now):
        # A viewer of this trip who edits another trip holding the same place.
        from datetime import date
        from adventures.models import Collection

        other = Collection.objects.create(user=self.viewer, name='Other', type='trip',
                                          start_date=date(2026, 5, 1), end_date=date(2026, 6, 30))
        self.hut.collections.add(other)
        visit = self.mark()
        visit.travelers.add(self.viewer)
        self.as_user(self.viewer)
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z',
        }, format='json')
        self.assertEqual((response.status_code, response.data.get('code')), (403, 'visit_not_editable'))
        self.assertEqual((self.stop_day(), self.visit_day(visit)), (1, '2026-06-01'))


class TripDayOnTests(TravelerTestBase):
    """``trip_day_on``: the day of a dated trip a date falls on, or None."""

    def test_a_date_of_the_trip_is_its_day(self):
        from adventures.services.day_plan.registry import trip_day_on

        self.assertEqual(trip_day_on(self.trip, date(2026, 6, 2)), get_day_by_index(self.trip, 2))

    def test_no_day_outside_the_trip_an_undated_trip_or_no_date(self):
        from adventures.models import Collection
        from adventures.services.day_plan import plan_by_days
        from adventures.services.day_plan.registry import trip_day_on

        someday = Collection.objects.create(user=self.owner, name='Someday', type='trip')
        plan_by_days(someday, count=3)
        self.assertIsNone(trip_day_on(self.trip, date(2026, 5, 31)))
        self.assertIsNone(trip_day_on(self.trip, date(2026, 6, 4)))
        self.assertIsNone(trip_day_on(self.trip, None))
        self.assertIsNone(trip_day_on(someday, date(2026, 6, 2)))
