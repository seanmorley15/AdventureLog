"""The .ics download: times in each record's own zone, absolute links, and one trip at a time."""

from datetime import date, datetime, time, timezone as dt_timezone
from zoneinfo import ZoneInfo

from django.test import override_settings
from icalendar import Calendar
from rest_framework.test import APITestCase

from adventures.models import Collection, Location, Lodging, Transportation, Visit
from adventures.services.day_plan import convert_collection, get_day_by_index, place_object
from adventures.tests.base import make_user
from adventures.tests.day_plan.base import ct

NY = 'America/New_York'


def utc(year, month, day, hour=0, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=dt_timezone.utc)


@override_settings(FRONTEND_URL='https://trips.example.com')
class TripCalendarTests(APITestCase):
    def setUp(self):
        self.owner = make_user('icsowner')
        self.stranger = make_user('icsstranger')
        self.trip = Collection.objects.create(
            user=self.owner, name='New York', type='trip', start_date=date(2027, 1, 10), end_date=date(2027, 1, 13),
        )
        self.other = Collection.objects.create(
            user=self.owner, name='Lisbon', type='trip', start_date=date(2027, 3, 1), end_date=date(2027, 3, 3),
        )
        # 7 PM in New York on the 10th is 00:00 UTC on the 11th.
        self.hotel = Lodging.objects.create(
            user=self.owner, collection=self.trip, name='Hotel Chelsea',
            check_in=utc(2027, 1, 11), check_out=utc(2027, 1, 13, 16), timezone=NY,
        )
        self.flight = Transportation.objects.create(
            user=self.owner, collection=self.trip, type='plane', name='LAX to NRT',
            date=utc(2027, 1, 10, 19), end_date=utc(2027, 1, 12, 7),
            start_timezone='America/Los_Angeles', end_timezone='Asia/Tokyo',
        )
        # A date-only stay: UTC midnight with no zone.
        self.inn = Lodging.objects.create(
            user=self.owner, collection=self.other, name='Lisbon Inn',
            check_in=utc(2027, 3, 1), check_out=utc(2027, 3, 3),
        )
        self.client.force_authenticate(self.owner)

    def ics(self, **params):
        response = self.client.get('/api/calendar/ics/', params)
        self.assertEqual(response.status_code, 200, response.content)
        return Calendar.from_ical(response.content)

    def events(self, **params):
        return {str(e['SUMMARY']).split(' ', 1)[-1]: e for e in self.ics(**params).walk('VEVENT')}

    def test_ics_collection_filter_and_absolute_urls(self):
        events = self.events(collection=str(self.trip.id))
        self.assertIn('Hotel Chelsea', events)
        self.assertIn('LAX to NRT', events)
        self.assertIn('New York', events)
        self.assertNotIn('Lisbon Inn', events)
        self.assertNotIn('Lisbon', events)
        for event in events.values():
            self.assertTrue(str(event['URL']).startswith('http'), event['URL'])
        self.assertEqual(str(events['Hotel Chelsea']['URL']), f'https://trips.example.com/lodging/{self.hotel.id}')

        everything = self.events()
        self.assertIn('Lisbon Inn', everything)
        for event in everything.values():
            self.assertTrue(str(event['URL']).startswith('http'), event['URL'])

    def test_a_trip_calendar_needs_read_access(self):
        self.client.force_authenticate(self.stranger)
        response = self.client.get('/api/calendar/ics/', {'collection': str(self.trip.id)})
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b'Hotel Chelsea', response.content)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get('/api/calendar/ics/', {'collection': 'not-a-uuid'}).status_code, 400)

    def test_a_shared_trip_member_gets_the_trip_calendar(self):
        self.trip.shared_with.add(self.stranger)
        self.client.force_authenticate(self.stranger)
        self.assertIn('Hotel Chelsea', self.events(collection=str(self.trip.id)))

    def test_seven_pm_new_york_check_in_is_a_timed_event(self):
        for planned in (False, True):
            with self.subTest(planned=planned):
                if planned:
                    convert_collection(self.trip)
                    place_object(self.trip, ct(Lodging), self.hotel.id, day=get_day_by_index(self.trip, 1))
                    self.hotel.refresh_from_db()
                    self.assertEqual(self.hotel.check_in, utc(2027, 1, 11))
                hotel = self.events(collection=str(self.trip.id))['Hotel Chelsea']
                start, end = hotel['DTSTART'].dt, hotel['DTEND'].dt
                self.assertIsInstance(start, datetime)
                self.assertEqual(start, datetime(2027, 1, 10, 19, tzinfo=ZoneInfo(NY)))
                self.assertEqual((start.hour, str(start.tzinfo)), (19, NY))
                self.assertEqual(end, datetime(2027, 1, 13, 11, tzinfo=ZoneInfo(NY)))
                self.assertEqual(hotel['DTSTART'].params.get('TZID'), NY)

    def test_the_file_names_its_zones(self):
        body = self.client.get('/api/calendar/ics/', {'collection': str(self.trip.id)}).content.decode()
        self.assertIn('DTSTART;TZID=America/New_York:20270110T190000', body)
        self.assertIn('BEGIN:VTIMEZONE', body)
        self.assertIn('TZID:Asia/Tokyo', body)

    def test_an_archived_trip_still_downloads(self):
        self.trip.is_archived = True
        self.trip.save()
        self.assertIn('Hotel Chelsea', self.events(collection=str(self.trip.id)))
        self.assertNotIn('Hotel Chelsea', self.events())

    def test_a_flight_departs_and_lands_in_its_own_zones(self):
        flight = self.events(collection=str(self.trip.id))['LAX to NRT']
        start, end = flight['DTSTART'].dt, flight['DTEND'].dt
        self.assertEqual((start.date(), start.hour, str(start.tzinfo)), (date(2027, 1, 10), 11, 'America/Los_Angeles'))
        self.assertEqual((end.date(), end.hour, str(end.tzinfo)), (date(2027, 1, 12), 16, 'Asia/Tokyo'))

    def test_a_date_only_stay_keeps_its_dates(self):
        inn = self.events(collection=str(self.other.id))['Lisbon Inn']
        self.assertEqual(inn['DTSTART'].dt, date(2027, 3, 1))
        self.assertEqual(inn['DTEND'].dt, date(2027, 3, 3))

    def test_visits_follow_the_visit_all_day_rule(self):
        museum = Location.objects.create(user=self.owner, name='The Met')
        museum.collections.add(self.trip)
        # UTC midnight is a date even with a zone; a timed visit is read in its zone.
        all_day = Visit.objects.create(location=museum, start_date=utc(2027, 1, 12), end_date=utc(2027, 1, 12), timezone=NY)
        timed = Visit.objects.create(
            location=museum, start_date=utc(2027, 1, 12, 23, 30), end_date=utc(2027, 1, 13, 1), timezone=NY,
        )
        for visit in (all_day, timed):
            visit.travelers.set([self.owner])
        visits = [e for e in self.ics(collection=str(self.trip.id)).walk('VEVENT') if 'The Met' in str(e['SUMMARY'])]
        starts = sorted((e['DTSTART'].dt for e in visits), key=lambda value: isinstance(value, datetime))
        self.assertEqual(starts[0], date(2027, 1, 12))
        self.assertEqual((starts[1].date(), starts[1].hour, starts[1].minute, str(starts[1].tzinfo)), (date(2027, 1, 12), 18, 30, NY))

    def test_a_timed_visit_starting_at_utc_midnight_keeps_its_local_date_and_time(self):
        # One all-day rule for a visit (the frontend's ``isVisitAllDay``): start and end both UTC
        # midnight. A timed visit that merely starts at 00:00Z is read in its zone.
        cases = {
            # 4-6 PM Jan 10 in Los Angeles is 00:00-02:00Z on Jan 11.
            'Getty': (utc(2027, 1, 11), utc(2027, 1, 11, 2), 'America/Los_Angeles', date(2027, 1, 10), 16),
            # 7 PM Jan 11 in New York is 00:00Z on Jan 12.
            'Met': (utc(2027, 1, 12), utc(2027, 1, 12, 1), NY, date(2027, 1, 11), 19),
            # 9 AM Jan 12 in Tokyo is 00:00Z on Jan 12.
            'Senso-ji': (utc(2027, 1, 12), utc(2027, 1, 12, 3), 'Asia/Tokyo', date(2027, 1, 12), 9),
        }
        for name, (start, end, zone, _, _) in cases.items():
            place = Location.objects.create(user=self.owner, name=name)
            place.collections.add(self.trip)
            Visit.objects.create(location=place, start_date=start, end_date=end, timezone=zone).travelers.set([self.owner])
        # A real all-day visit: both bounds UTC midnight, whatever its zone.
        park = Location.objects.create(user=self.owner, name='Ueno Park')
        park.collections.add(self.trip)
        Visit.objects.create(
            location=park, start_date=utc(2027, 1, 12), end_date=utc(2027, 1, 13), timezone='Asia/Tokyo',
        ).travelers.set([self.owner])

        events = self.events(collection=str(self.trip.id))
        api = {
            e['title']: e for e in
            self.client.get('/api/calendar/events/', {'collection': str(self.trip.id)}).json()['events']
        }
        for name, (_, _, zone, day, hour) in cases.items():
            with self.subTest(name=name):
                start = events[name]['DTSTART'].dt
                self.assertIsInstance(start, datetime)
                self.assertEqual((start.date(), start.hour, str(start.tzinfo)), (day, hour, zone))
                self.assertIs(api[name]['all_day'], False)
                self.assertEqual(api[name]['timezone'], zone)
        self.assertEqual(events['Ueno Park']['DTSTART'].dt, date(2027, 1, 12))
        self.assertEqual(events['Ueno Park']['DTEND'].dt, date(2027, 1, 14))
        self.assertIs(api['Ueno Park']['all_day'], True)

        # The range filter reads the Los Angeles visit on its own Jan 10.
        def titles(day):
            response = self.client.get('/api/calendar/events/', {'start': day, 'end': day})
            return {e['title'] for e in response.json()['events']}
        self.assertIn('Getty', titles('2027-01-10'))
        self.assertNotIn('Getty', titles('2027-01-11'))

    def test_a_planned_time_with_no_zone_is_floating(self):
        # P2-c: a stop time with no zone on the stop or the trip is the same clock for everyone,
        # so the file carries neither a TZID nor a Z.
        trip = Collection.objects.create(
            user=self.owner, name='Somewhere', type='trip', start_date=date(2027, 5, 3), end_date=date(2027, 5, 4),
            timezone=None,
        )
        convert_collection(trip)
        cafe = Location.objects.create(user=self.owner, name='Corner Cafe')
        cafe.collections.add(trip)
        place_object(trip, ct(Location), cafe.id, day=get_day_by_index(trip, 1), start_time=time(14, 0))

        body = self.client.get('/api/calendar/ics/', {'collection': str(trip.id)}).content.decode()
        self.assertIn('DTSTART:20270503T140000\r\n', body)
        cafe_event = self.events(collection=str(trip.id))['Corner Cafe']
        self.assertEqual(cafe_event['DTSTART'].dt, datetime(2027, 5, 3, 14, 0))
        self.assertIsNone(cafe_event['DTSTART'].params.get('TZID'))

        # The calendar API gives the same clock with no offset, so each viewer reads it as theirs.
        events = self.client.get('/api/calendar/events/', {'collection': str(trip.id)}).json()['events']
        stop = next(e for e in events if e['title'] == 'Corner Cafe')
        self.assertEqual((stop['start'], stop['timezone']), ('2027-05-03T14:00:00', None))
