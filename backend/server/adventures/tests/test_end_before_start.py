"""
A visit, lodging or journey cannot end before it starts (D12). The ends are compared as instants,
so a flight that lands at an earlier local clock time in another zone is still fine.
"""
from datetime import datetime, timezone as dt_timezone

from rest_framework.test import APITestCase

from adventures.models import Location, Lodging, Transportation, Visit
from users.models import CustomUser


def utc(*args):
    return datetime(*args, tzinfo=dt_timezone.utc)


class EndBeforeStartTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='end-before-start', email='end-before-start@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        self.location = Location.objects.create(user=self.user, name='Harbour')

    def flight(self, departure, arrival, start_timezone, end_timezone):
        return self.client.post('/api/transportations/', {
            'type': 'plane', 'name': 'Flight', 'date': departure, 'end_date': arrival,
            'start_timezone': start_timezone, 'end_timezone': end_timezone,
        }, format='json')

    def test_visit_end_before_start_rejected(self):
        response = self.client.post('/api/visits/', {
            'location': str(self.location.id),
            'start_date': '2026-06-02T10:00:00Z', 'end_date': '2026-06-01T10:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('end_date', response.data['fields'])
        self.assertFalse(Visit.objects.exists())

    def test_all_day_visit_ending_the_day_before_it_starts_is_rejected(self):
        # A legacy end-of-day end is normalized to its day's midnight first, then compared.
        response = self.client.post('/api/visits/', {
            'location': str(self.location.id),
            'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-01T23:59:59.999999Z',
        }, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('end_date', response.data['fields'])

    def test_location_form_visit_end_before_start_rejected(self):
        response = self.client.patch(f'/api/locations/{self.location.id}/', {'visits': [
            {'start_date': '2026-06-02T10:00:00Z', 'end_date': '2026-06-01T10:00:00Z'},
        ]}, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertFalse(Visit.objects.exists())

    def test_lodging_checkout_before_checkin_rejected(self):
        response = self.client.post('/api/lodgings/', {
            'name': 'Harbour Inn', 'timezone': 'Europe/Lisbon',
            'check_in': '2026-06-03T15:00:00Z', 'check_out': '2026-06-01T11:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('check_out', response.data['fields'])
        self.assertFalse(Lodging.objects.exists())

    def test_transport_arrival_before_departure_rejected(self):
        response = self.flight('2026-06-02T10:00:00Z', '2026-06-02T09:00:00Z', 'Europe/Lisbon', 'Europe/Lisbon')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('end_date', response.data['fields'])
        self.assertFalse(Transportation.objects.exists())

    def test_overnight_flight_lax_to_nrt_is_valid(self):
        # 11:00 in Los Angeles on 1 June, landing 15:00 in Tokyo on 2 June (18:00Z to 06:00Z).
        response = self.flight(
            '2026-06-01T11:00:00-07:00', '2026-06-02T15:00:00+09:00', 'America/Los_Angeles', 'Asia/Tokyo'
        )
        self.assertEqual(response.status_code, 201, response.content)
        flight = Transportation.objects.get()
        self.assertEqual(flight.date, utc(2026, 6, 1, 18))
        self.assertEqual(flight.end_date, utc(2026, 6, 2, 6))

    def test_westbound_flight_landing_at_an_earlier_local_clock_time_is_valid(self):
        # Tokyo 17:00 to Los Angeles 11:00 the same day: the arrival clock is earlier, the instant later
        # (08:00Z to 18:00Z).
        response = self.flight(
            '2026-06-02T17:00:00+09:00', '2026-06-02T11:00:00-07:00', 'Asia/Tokyo', 'America/Los_Angeles'
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_equal_start_and_end_is_allowed(self):
        same = '2026-06-02T10:00:00Z'
        self.assertEqual(self.flight(same, same, 'Europe/Lisbon', 'Europe/Lisbon').status_code, 201)
        lodging = self.client.post(
            '/api/lodgings/', {'name': 'Day room', 'check_in': same, 'check_out': same}, format='json'
        )
        self.assertEqual(lodging.status_code, 201, lodging.content)
        visit = self.client.post(
            '/api/visits/', {'location': str(self.location.id), 'start_date': same, 'end_date': same},
            format='json',
        )
        self.assertEqual(visit.status_code, 201, visit.content)

    def test_patch_with_only_an_end_before_the_stored_start_rejected(self):
        start, later = utc(2026, 6, 2, 10), utc(2026, 6, 3, 10)
        early = '2026-06-01T10:00:00Z'
        lodging = Lodging.objects.create(user=self.user, name='Inn', check_in=start, check_out=later)
        transport = Transportation.objects.create(
            user=self.user, type='train', name='Train', date=start, end_date=later,
        )
        visit = Visit.objects.create(location=self.location, start_date=start, end_date=later)
        for url, field in (
            (f'/api/lodgings/{lodging.id}/', 'check_out'),
            (f'/api/transportations/{transport.id}/', 'end_date'),
            (f'/api/visits/{visit.id}/', 'end_date'),
        ):
            with self.subTest(url=url):
                response = self.client.patch(url, {field: early}, format='json')
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.data['fields'])

    def test_patch_with_only_a_start_after_the_stored_end_rejected_on_the_end_field(self):
        lodging = Lodging.objects.create(
            user=self.user, name='Inn', check_in=utc(2026, 6, 2, 15), check_out=utc(2026, 6, 3, 11),
        )
        response = self.client.patch(
            f'/api/lodgings/{lodging.id}/', {'check_in': '2026-06-04T15:00:00Z'}, format='json'
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('check_out', response.data['fields'])

    def test_patch_clearing_the_end_is_allowed(self):
        transport = Transportation.objects.create(
            user=self.user, type='train', name='Train', date=utc(2026, 6, 2, 10), end_date=utc(2026, 6, 3, 10),
        )
        response = self.client.patch(
            f'/api/transportations/{transport.id}/', {'end_date': None}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.content)

    def test_patch_without_dates_on_a_row_already_ending_before_it_starts_is_allowed(self):
        # Rows saved before this check can still be edited without touching their dates.
        start, early = utc(2026, 6, 2, 10), utc(2026, 6, 1, 10)
        lodging = Lodging.objects.create(user=self.user, name='Inn', check_in=start, check_out=early)
        transport = Transportation.objects.create(
            user=self.user, type='train', name='Train', date=start, end_date=early,
        )
        visit = Visit.objects.create(location=self.location, start_date=start, end_date=early)
        for url, change in (
            (f'/api/lodgings/{lodging.id}/', {'name': 'Renamed'}),
            (f'/api/transportations/{transport.id}/', {'name': 'Renamed'}),
            (f'/api/visits/{visit.id}/', {'notes': 'Renamed'}),
        ):
            with self.subTest(url=url):
                response = self.client.patch(url, change, format='json')
                self.assertEqual(response.status_code, 200, response.content)
