"""A visited stop's times are its visit's times (Q34)."""
from datetime import datetime, time, timezone as dt_timezone
from unittest import mock

from adventures.models import Visit
from adventures.services.day_plan.dates import visit_local_dates
from adventures.tests.travelers.helpers import TravelerTestBase

# The trip runs June 1-3 2026; it is 05:00 UTC on June 2.
NOW = datetime(2026, 6, 2, 5, 0, tzinfo=dt_timezone.utc)


def utc(day, hour=0, minute=0):
    return datetime(2026, 6, day, hour, minute, tzinfo=dt_timezone.utc)


@mock.patch('django.utils.timezone.now', return_value=NOW)
class StopTimesVisitTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.as_user(self.owner)

    def set_times(self, start=None, end=None, zone=None):
        self.stop.start_time, self.stop.end_time, self.stop.timezone = start, end, zone
        self.stop.save()

    def mark(self):
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'
        response = self.client.post(url, {}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return Visit.objects.get(pk=response.data['visit']['id'])

    def edit(self, **times):
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/'
        response = self.client.patch(url, times, format='json')
        self.assertEqual(response.status_code, 200, response.data)

    def dates(self, visit):
        visit.refresh_from_db()
        return visit.start_date, visit.end_date

    def test_mark_timed_stop_visit_gets_stop_times(self, _now):
        # 10:00-12:00 in Paris on June 1 is 08:00-10:00Z.
        self.set_times(time(10), time(12), 'Europe/Paris')
        visit = self.mark()
        self.assertEqual(self.dates(visit), (utc(1, 8), utc(1, 10)))
        self.assertEqual(visit.timezone, 'Europe/Paris')

    def test_mark_with_no_end_time_ends_at_the_start(self, _now):
        self.set_times(time(10), None, 'Europe/Paris')
        self.assertEqual(self.dates(self.mark()), (utc(1, 8), utc(1, 8)))

    def test_mark_before_the_start_time_stays_all_day(self, _now):
        # 10:00 in Paris on June 2 (08:00Z) has not come yet at 05:00Z.
        self.move_stop(2)
        self.stop.refresh_from_db()
        self.set_times(time(10), time(12), 'Europe/Paris')
        self.assertEqual(self.dates(self.mark()), (utc(2), utc(2)))

    def test_edit_stop_times_moves_matching_visit(self, _now):
        self.set_times(time(10), time(12), 'Europe/Paris')
        visit = self.mark()
        self.edit(start_time='14:00', end_time='15:30')
        self.assertEqual(self.dates(visit), (utc(1, 12), utc(1, 13, 30)))

    def test_edit_stop_times_gives_an_all_day_visit_the_times(self, _now):
        visit = self.mark()
        self.assertEqual(self.dates(visit), (utc(1), utc(1)))
        self.edit(start_time='10:00', end_time='12:00', timezone='Europe/Paris')
        self.assertEqual(self.dates(visit), (utc(1, 8), utc(1, 10)))
        self.assertEqual(visit.timezone, 'Europe/Paris')

    def test_edit_stop_times_leaves_a_visit_with_its_own_times(self, _now):
        self.set_times(time(10), time(12), 'Europe/Paris')
        visit = self.mark()
        Visit.objects.filter(pk=visit.pk).update(start_date=utc(1, 7), end_date=utc(1, 11))
        self.edit(start_time='14:00', end_time='15:00')
        self.assertEqual(self.dates(visit), (utc(1, 7), utc(1, 11)))

    def test_edit_stop_times_leaves_a_longer_all_day_visit(self, _now):
        # A June 1-3 all-day visit entered separately, linked to the one-day stop, keeps its days.
        visit = self.visit([self.owner], start=utc(1), end_date=utc(3), collection=self.trip)
        self.stop.logged_visit = visit
        self.stop.save()
        self.edit(start_time='10:00', end_time='12:00', timezone='Europe/Paris')
        self.assertEqual(self.dates(visit), (utc(1), utc(3)))

    def test_edit_stop_times_into_the_future_leaves_the_visit(self, _now):
        self.move_stop(2)
        self.stop.refresh_from_db()
        visit = self.mark()  # all-day June 2
        self.edit(start_time='10:00', end_time='12:00', timezone='Europe/Paris')
        self.stop.refresh_from_db()
        self.assertEqual(self.stop.start_time, time(10))
        self.assertEqual(self.dates(visit), (utc(2), utc(2)))

    def test_clear_stop_times_makes_visit_all_day(self, _now):
        self.set_times(time(10), time(12), 'Europe/Paris')
        visit = self.mark()
        self.edit(start_time=None, end_time=None)
        self.assertEqual(self.dates(visit), (utc(1), utc(1)))

    def test_evening_west_of_utc_keeps_local_date(self, _now):
        # 8 PM on June 1 in New York (EDT; 7 PM in winter) is 00:00Z on June 2.
        self.trip.timezone = 'America/New_York'
        self.trip.save()
        self.set_times(time(20), time(21))
        visit = self.mark()
        self.assertEqual(self.dates(visit), (utc(2, 0), utc(2, 1)))
        self.assertEqual(visit_local_dates(visit.start_date, visit.end_date, visit.timezone)[0].isoformat(), '2026-06-01')

        # With no end it would be 00:00Z to 00:00Z, which reads as all-day June 2: it is all-day June 1.
        self.edit(end_time=None)
        self.assertEqual(self.dates(visit), (utc(1), utc(1)))

    # Task 4.1d: a visited stop's "Ends on" (its span) is its visit's last day.

    def test_extend_stop_end_extends_matching_visit(self, now):
        now.return_value = utc(4, 5)  # the whole trip has begun
        visit = self.mark()
        self.edit(span_end_index=3)
        self.assertEqual(self.dates(visit), (utc(1), utc(3)))

    def test_extend_timed_stop_end_keeps_its_times(self, now):
        now.return_value = utc(4, 5)
        self.set_times(time(10), time(12), 'Europe/Paris')
        visit = self.mark()
        self.edit(span_end_index=2)
        self.assertEqual(self.dates(visit), (utc(1, 8), utc(2, 10)))

    def test_shorten_stop_end_shortens_matching_visit(self, now):
        now.return_value = utc(4, 5)
        self.edit(span_end_index=3)
        visit = self.mark()
        self.assertEqual(self.dates(visit), (utc(1), utc(3)))
        self.edit(span_end_index=None)
        self.assertEqual(self.dates(visit), (utc(1), utc(1)))

    def test_span_change_leaves_hand_set_visit(self, now):
        now.return_value = utc(4, 5)
        visit = self.mark()
        Visit.objects.filter(pk=visit.pk).update(end_date=utc(2))  # June 1-2, set by hand
        self.edit(span_end_index=3)
        self.assertEqual(self.dates(visit), (utc(1), utc(2)))

    def test_extend_stop_end_to_a_day_ahead_leaves_the_visit(self, _now):
        # June 3 has not begun at 05:00Z on June 2: the stop's span saves, the visit stays June 1.
        visit = self.mark()
        self.edit(span_end_index=3)
        self.stop.refresh_from_db()
        self.assertEqual(self.stop.span_end_index, 3)
        self.assertEqual(self.dates(visit), (utc(1), utc(1)))

    def test_moving_a_stop_keeps_its_visit_length(self, now):
        now.return_value = utc(4, 5)
        self.edit(span_end_index=2)
        visit = self.mark()
        self.edit(day_index=2)
        self.assertEqual(self.dates(visit), (utc(2), utc(3)))
