from datetime import date, datetime, timezone as dt_timezone
from unittest import mock

from adventures.models import CollectionItineraryItem, Location, Lodging, Transportation, Visit
from adventures.serializers.logistics import TransportationSerializer
from adventures.services.calendar_events import get_calendar_events_for_user
from adventures.services.day_plan import (
    convert_collection, get_day_by_index, move_placement, place_object, shift_anchor, write_object_dates,
)
from adventures.tests.day_plan.base import DayPlanTestBase, ct, item_url, utc


class TransportAllDayTests(DayPlanTestBase):
    """A timed journey leaving at 00:00 UTC is not all-day (#1327)."""

    def event(self, transportation):
        return next(
            e for e in get_calendar_events_for_user(self.user)
            if e['type'] == 'transportation' and e['id'].endswith(str(transportation.id))
        )

    def test_a_timed_departure_at_midnight_utc_is_not_all_day(self):
        # 8:00 PM in New York on 28 October 2026 is 00:00 UTC on the 29th.
        flight = Transportation.objects.create(
            user=self.user, name='Overnight flight', type='plane',
            date=utc(2026, 10, 29), end_date=utc(2026, 10, 29, 8),
            start_timezone='America/New_York', end_timezone='Europe/London',
        )
        self.assertFalse(self.event(flight)['all_day'])

    def test_a_journey_saved_without_a_time_zone_stays_all_day(self):
        road_trip = Transportation.objects.create(
            user=self.user, name='Road trip', type='car',
            date=utc(2026, 10, 29), end_date=utc(2026, 10, 30),
        )
        self.assertTrue(self.event(road_trip)['all_day'])

    def test_a_timed_departure_at_midnight_utc_on_a_trip_day_is_not_all_day(self):
        trip = self.make_trip(start=date(2026, 10, 28), end=date(2026, 10, 30))
        convert_collection(trip)
        flight = Transportation.objects.create(
            user=self.user, name='Overnight flight', type='plane', collection=trip,
            date=utc(2026, 10, 29), end_date=utc(2026, 10, 29, 8),
            start_timezone='America/New_York', end_timezone='Europe/London',
        )
        response = self.client.post(
            item_url(trip.id),
            {'content_type': 'transportation', 'object_id': str(flight.id), 'day_index': 1},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(CollectionItineraryItem.objects.filter(object_id=flight.id).exists())

        self.assertFalse(self.event(flight)['all_day'])


    def test_travel_duration_follows_the_all_day_rule(self):
        # A zoned 7 PM New York departure (00:00 UTC) is timed and has a duration; with no zone it is all-day.
        duration = TransportationSerializer().get_travel_duration_minutes
        times = {'date': utc(2027, 1, 12), 'end_date': utc(2027, 1, 13)}
        self.assertEqual(duration(Transportation(start_timezone='America/New_York', **times)), 1440)
        self.assertIsNone(duration(Transportation(**times)))

NY = 'America/New_York'


class ZonedBookingAtUtcMidnightTests(DayPlanTestBase):
    """
    A booking with a time zone is never all-day, even when its UTC time is midnight: 7 PM in New York
    is 00:00 UTC the next day. It keeps its local date and clock through place, move and shift.
    """

    def setUp(self):
        super().setUp()
        self.trip = self.make_trip(start=date(2027, 1, 10), end=date(2027, 1, 14), timezone=NY)
        convert_collection(self.trip)

    def lodging(self, check_in, check_out, timezone=NY):
        return Lodging.objects.create(
            user=self.user, name='Inn', collection=self.trip,
            check_in=check_in, check_out=check_out, timezone=timezone,
        )

    def place(self, obj, kind, day_index, span_end_index=None):
        payload = {'content_type': kind, 'object_id': str(obj.id), 'day_index': day_index}
        if span_end_index:
            payload['span_end_index'] = span_end_index
        response = self.client.post(item_url(self.trip.id), payload, format='json')
        self.assertIn(response.status_code, (200, 201), response.content)
        obj.refresh_from_db()
        return CollectionItineraryItem.objects.get(pk=response.data['id'])

    def move(self, item, obj, day_index):
        move_placement(self.trip, item, day=get_day_by_index(self.trip, day_index))
        obj.refresh_from_db()

    def test_ny_7pm_checkin_keeps_time_when_placed(self):
        # Check in 7 PM Jan 10 in New York, check out 11 AM Jan 12: two nights from the Jan 10 day.
        inn = self.lodging(utc(2027, 1, 11), utc(2027, 1, 12, 16))
        self.place(inn, 'lodging', 1, span_end_index=2)
        self.assertEqual(inn.check_in, utc(2027, 1, 11))
        self.assertEqual(inn.check_out, utc(2027, 1, 12, 16))

    def test_ny_7pm_checkin_created_on_a_day_keeps_time(self):
        # As the planner does it: create the lodging, then place it on the day it was made from.
        response = self.client.post('/api/lodgings/', {
            'name': 'Inn', 'collection': str(self.trip.id), 'timezone': NY,
            'check_in': '2027-01-11T00:00:00Z', 'check_out': '2027-01-11T16:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        inn = Lodging.objects.get(pk=response.data['id'])
        self.assertEqual(inn.check_in, utc(2027, 1, 11))
        self.place(inn, 'lodging', 1)
        self.assertEqual(inn.check_in, utc(2027, 1, 11))
        self.assertEqual(inn.check_out, utc(2027, 1, 11, 16))

    def test_ny_7pm_checkin_moves_to_new_day_same_local_time(self):
        inn = self.lodging(utc(2027, 1, 11), utc(2027, 1, 12, 16))
        item = self.place(inn, 'lodging', 1, span_end_index=2)
        self.move(item, inn, 3)  # the Jan 12 day
        self.assertEqual(inn.check_in, utc(2027, 1, 13))
        self.assertEqual(inn.check_out, utc(2027, 1, 14, 16))

    def test_ny_7pm_departure_keeps_arrival_gap(self):
        # Leaves 7 PM, lands 10 PM on Jan 11 in New York.
        flight = Transportation.objects.create(
            user=self.user, name='Shuttle', type='plane', collection=self.trip,
            date=utc(2027, 1, 12), end_date=utc(2027, 1, 12, 3),
            start_timezone=NY, end_timezone=NY,
        )
        item = self.place(flight, 'transportation', 2)
        self.assertEqual((flight.date, flight.end_date), (utc(2027, 1, 12), utc(2027, 1, 12, 3)))
        self.move(item, flight, 3)
        self.assertEqual((flight.date, flight.end_date), (utc(2027, 1, 13), utc(2027, 1, 13, 3)))

    def test_utc_midnight_without_zone_is_still_all_day(self):
        inn = self.lodging(utc(2027, 1, 10), utc(2027, 1, 11), timezone=None)
        item = self.place(inn, 'lodging', 1)
        self.move(item, inn, 2)
        self.assertEqual(inn.check_in, utc(2027, 1, 11))
        self.assertEqual(inn.check_out, utc(2027, 1, 12))

    def test_dst_boundary_keeps_local_clock(self):
        # US clocks go forward on 2027-03-14: 2:05 PM is 19:05 UTC on the 13th, 18:05 UTC on the 14th.
        trip = self.make_trip(start=date(2027, 3, 12), end=date(2027, 3, 15), timezone=NY)
        convert_collection(trip)
        flight = Transportation.objects.create(
            user=self.user, name='Afternoon flight', type='plane', collection=trip,
            date=utc(2027, 3, 13, 19, 5), start_timezone=NY,
        )
        place_object(trip, ct(Transportation), flight.id, day=get_day_by_index(trip, 2))
        shift_anchor(trip, days=1)
        flight.refresh_from_db()
        self.assertEqual(flight.date, utc(2027, 3, 14, 18, 5))

    def test_ny_7pm_booking_across_dst_keeps_local_clock(self):
        # 7 PM on 2027-03-13 (EST) is 00:00 UTC; a day later 7 PM (EDT) is 23:00 UTC on the 14th.
        trip = self.make_trip(start=date(2027, 3, 12), end=date(2027, 3, 15), timezone=NY)
        convert_collection(trip)
        inn = Lodging.objects.create(
            user=self.user, name='Inn', collection=trip,
            check_in=utc(2027, 3, 14), check_out=utc(2027, 3, 14, 16), timezone=NY,  # noon EDT
        )
        place_object(trip, ct(Lodging), inn.id, day=get_day_by_index(trip, 2))
        shift_anchor(trip, days=1)
        inn.refresh_from_db()
        self.assertEqual(inn.check_in, utc(2027, 3, 14, 23))
        self.assertEqual(inn.check_out, utc(2027, 3, 15, 16))


    def test_conversion_reads_arrival_in_start_zone_when_no_end_zone(self):
        # 6 PM to 7 PM Jan 10 in New York; the arrival has no zone of its own, so it is read in the
        # departure's (7 PM NY is 00:00 UTC on Jan 11, which is not an all-day date here).
        trip = self.make_trip(start=date(2027, 1, 10), end=date(2027, 1, 13), timezone=NY)
        leg = Transportation.objects.create(
            user=self.user, name='Ferry', type='boat', collection=trip,
            date=utc(2027, 1, 10, 23), end_date=utc(2027, 1, 11), start_timezone=NY, end_timezone=None,
        )
        convert_collection(trip)
        item = CollectionItineraryItem.objects.select_related('day').get(collection=trip, object_id=leg.id)
        self.assertEqual((item.day.index, item.span_end_index), (1, None))  # a one-day leg

        write_object_dates(item, trip.start_date)  # rewriting in place (an insert or resize) keeps it
        leg.refresh_from_db()
        self.assertEqual((leg.date, leg.end_date), (utc(2027, 1, 10, 23), utc(2027, 1, 11)))

        move_placement(trip, item, day=get_day_by_index(trip, 2))
        leg.refresh_from_db()
        self.assertEqual((leg.date, leg.end_date), (utc(2027, 1, 11, 23), utc(2027, 1, 12)))

@mock.patch('django.utils.timezone.now', return_value=datetime(2027, 1, 20, 12, tzinfo=dt_timezone.utc))
class ZonedAllDayVisitTests(DayPlanTestBase):
    """Visits keep their own rule: a visit starting at UTC midnight is an all-day date, whatever its zone."""

    def test_zoned_all_day_visit_still_moves_as_a_date(self, _now):
        trip = self.make_trip(start=date(2027, 1, 10), end=date(2027, 1, 12), timezone=NY)
        convert_collection(trip)
        hut = self.location('Hut', collection=trip)
        stop, _ = place_object(trip, ct(Location), hut.id, day=get_day_by_index(trip, 1))
        visit = Visit.objects.create(
            location=hut, collection=trip, timezone=NY,
            start_date=utc(2027, 1, 10), end_date=utc(2027, 1, 10),
        )
        stop.logged_visit = visit
        stop.save(update_fields=['logged_visit'])
        move_placement(trip, stop, day=get_day_by_index(trip, 2))
        visit.refresh_from_db()
        self.assertEqual((visit.start_date, visit.end_date), (utc(2027, 1, 11), utc(2027, 1, 11)))
