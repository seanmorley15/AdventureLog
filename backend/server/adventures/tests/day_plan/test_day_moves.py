"""Day edits say which bookings and visits they moved (``moved``), so the planner can offer Undo."""
from datetime import date
from zoneinfo import ZoneInfo

from adventures.models import CollectionItineraryItem, Lodging, Transportation, Visit
from adventures.services.day_plan import convert_collection
from adventures.tests.day_plan.base import DayPlanTestBase, item_url, plan_request, utc


class DayMovesTests(DayPlanTestBase):
    def dated_trip(self, start, end):
        trip = self.make_trip(start=start, end=end)
        convert_collection(trip)
        return trip

    def place(self, trip, obj, kind, day_index, **extra):
        response = self.client.post(
            item_url(trip), {'content_type': kind, 'object_id': str(obj.id), 'day_index': day_index, **extra},
            format='json',
        )
        self.assertIn(response.status_code, (200, 201), response.content)
        return CollectionItineraryItem.objects.get(pk=response.json()['id'])

    def test_insert_day_reports_moved_flight(self):
        trip = self.dated_trip(date(2027, 1, 31), date(2027, 2, 5))  # Day 5 is Feb 4
        flight = Transportation.objects.create(
            user=self.user, name='Flight home', type='plane', collection=trip,
            date=utc(2027, 2, 4, 15), end_date=utc(2027, 2, 4, 20),
            start_timezone='Europe/Lisbon', end_timezone='America/New_York',
        )
        self.place(trip, flight, 'transportation', 5)

        response = plan_request(self.client, trip, 'days/insert', {'position': 2})

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['moved'], [{
            'kind': 'transportation', 'id': str(flight.id), 'name': 'Flight home',
            'before': '2027-02-04', 'after': '2027-02-05',
        }])

    def test_evening_check_in_west_of_utc_reports_its_local_dates(self):
        # 7 PM Jan 10 in New York is 00:00Z Jan 11: the stay moved from Jan 10, not Jan 11.
        trip = self.dated_trip(date(2027, 1, 10), date(2027, 1, 14))
        inn = Lodging.objects.create(
            user=self.user, name='Inn', collection=trip,
            check_in=utc(2027, 1, 11), check_out=utc(2027, 1, 13, 16), timezone='America/New_York',
        )
        self.place(trip, inn, 'lodging', 1)

        response = plan_request(self.client, trip, 'days/insert', {'position': 1})

        self.assertEqual(response.status_code, 201, response.content)
        moved = response.json()['moved']
        self.assertEqual([(m['kind'], m['name'], m['before'], m['after']) for m in moved],
                         [('lodging', 'Inn', '2027-01-10', '2027-01-11')])

    def test_shift_across_dst_keeps_clock(self):
        # US clocks spring forward on 2027-03-14: 9 AM New York is 14:00Z before it, 13:00Z after.
        trip = self.dated_trip(date(2027, 3, 12), date(2027, 3, 13))
        train = Transportation.objects.create(
            user=self.user, name='Morning train', type='train', collection=trip,
            date=utc(2027, 3, 12, 14), end_date=utc(2027, 3, 12, 17),
            start_timezone='America/New_York', end_timezone='America/New_York',
        )
        self.place(trip, train, 'transportation', 1)

        response = plan_request(self.client, trip, 'shift', {'days': 3})

        self.assertEqual(response.status_code, 200, response.content)
        train.refresh_from_db()
        self.assertEqual((train.date, train.end_date), (utc(2027, 3, 15, 13), utc(2027, 3, 15, 16)))
        ny = ZoneInfo('America/New_York')
        self.assertEqual(train.date.astimezone(ny).hour, 9)
        self.assertEqual(response.json()['moved'], [{
            'kind': 'transportation', 'id': str(train.id), 'name': 'Morning train',
            'before': '2027-03-12', 'after': '2027-03-15',
        }])

    def test_move_day_reports_visit_moved(self):
        trip = self.dated_trip(date(2025, 6, 1), date(2025, 6, 3))
        hut = self.location('Hut', trip)
        visit = Visit.objects.create(location=hut, start_date=utc(2025, 6, 1), end_date=utc(2025, 6, 1), collection=trip)
        visit.travelers.set([self.user])
        stop = self.place(trip, hut, 'location', 1)
        stop.logged_visit = visit
        stop.save()

        response = plan_request(self.client, trip, 'days/move', {'day': str(self.day(trip, 1).id), 'position': 3})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['moved'], [{
            'kind': 'visit', 'id': str(visit.id), 'name': 'Hut', 'before': '2025-06-01', 'after': '2025-06-03',
        }])

    def test_move_day_moves_a_timed_visit_that_starts_at_utc_midnight(self):
        # 5-7 PM June 1 in Los Angeles is 00:00-02:00Z June 2: a timed visit on June 1, not a June 2 date.
        trip = self.dated_trip(date(2025, 6, 1), date(2025, 6, 3))
        hut = self.location('Hut', trip)
        visit = Visit.objects.create(
            location=hut, start_date=utc(2025, 6, 2), end_date=utc(2025, 6, 2, 2),
            timezone='America/Los_Angeles', collection=trip,
        )
        visit.travelers.set([self.user])
        stop = self.place(trip, hut, 'location', 1)
        stop.logged_visit = visit
        stop.save()

        response = plan_request(self.client, trip, 'days/move', {'day': str(self.day(trip, 1).id), 'position': 3})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['moved'], [{
            'kind': 'visit', 'id': str(visit.id), 'name': 'Hut', 'before': '2025-06-01', 'after': '2025-06-03',
        }])
        visit.refresh_from_db()
        self.assertEqual((visit.start_date, visit.end_date), (utc(2025, 6, 4), utc(2025, 6, 4, 2)))

    def test_delete_day_reports_what_moved(self):
        trip = self.dated_trip(date(2027, 1, 10), date(2027, 1, 14))
        inn = Lodging.objects.create(
            user=self.user, name='Inn', collection=trip,
            check_in=utc(2027, 1, 12, 20), check_out=utc(2027, 1, 13, 16), timezone='America/New_York',
        )
        self.place(trip, inn, 'lodging', 3)

        response = plan_request(self.client, trip, 'days/delete', {'day': str(self.day(trip, 1).id)})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([(m['name'], m['before'], m['after']) for m in response.json()['moved']],
                         [('Inn', '2027-01-12', '2027-01-11')])

    def test_undoing_an_insert_restores_the_booking_dates(self):
        # A stay that runs to the trip's last day: the insert pushes it past the end, deleting the day brings
        # it back with its dates unchanged.
        trip = self.dated_trip(date(2027, 1, 10), date(2027, 1, 14))
        inn = Lodging.objects.create(
            user=self.user, name='Inn', collection=trip,
            check_in=utc(2027, 1, 13), check_out=utc(2027, 1, 15, 16), timezone='America/New_York',
        )
        self.place(trip, inn, 'lodging', 3, span_end_index=5)
        inn.refresh_from_db()
        original = (inn.check_in, inn.check_out)

        inserted = plan_request(self.client, trip, 'days/insert', {'position': 1})
        self.assertEqual(inserted.status_code, 201, inserted.content)
        undone = plan_request(self.client, trip, 'days/delete', {'day': inserted.json()['day']})

        self.assertEqual(undone.status_code, 200, undone.content)
        inn.refresh_from_db()
        self.assertEqual((inn.check_in, inn.check_out), original)
        self.assertEqual([(m['before'], m['after']) for m in undone.json()['moved']], [('2027-01-13', '2027-01-12')])
