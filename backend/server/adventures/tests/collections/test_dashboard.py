from datetime import date, datetime, timedelta, timezone as dt_timezone
from unittest import mock

from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Collection, Location, Note, Visit
from users.models import CustomUser
from worldtravel.models import City, Country, Region


class DashboardAPITestCase(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='dashboard-user',
            email='dashboard-user@example.com',
            password='testpassword123',
        )
        self.country = Country.objects.create(name='France', country_code='FR')
        self.region = Region.objects.create(id='FR-75', name='Paris Region', country=self.country)
        self.city = City.objects.create(id='FR-75-paris', name='Paris City', region=self.region)

    def test_dashboard_requires_authentication(self):
        response = self.client.get('/api/dashboard/')
        self.assertIn(response.status_code, [401, 403])

    def test_dashboard_returns_expected_shape_for_empty_user(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get('/api/dashboard/')

        self.assertEqual(response.status_code, 200)
        data = response.json()

        self.assertIn('stats', data)
        self.assertIn('recent_locations', data)
        self.assertIn('upcoming_trips', data)
        self.assertIn('active_trip', data)
        self.assertIn('upcoming_events', data)
        self.assertIn('invite_count', data)

        self.assertEqual(data['stats']['location_count'], 0)
        self.assertEqual(data['recent_locations'], [])
        self.assertEqual(data['upcoming_trips'], [])
        self.assertIsNone(data['active_trip'])
        self.assertEqual(data['invite_count'], 0)

    def test_dashboard_includes_recent_visited_locations(self):
        location = Location.objects.create(
            user=self.user,
            name='Eiffel Tower',
            location='Paris, France',
            country=self.country,
            region=self.region,
            city=self.city,
        )
        Visit.objects.create(
            location=location,
            start_date=timezone.now() - timedelta(days=7),
        )

        self.client.force_authenticate(user=self.user)
        response = self.client.get('/api/dashboard/')

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data['recent_locations']), 1)
        self.assertEqual(data['recent_locations'][0]['name'], 'Eiffel Tower')
        self.assertEqual(data['stats']['visited_location_count'], 1)

    def test_dashboard_includes_upcoming_trip(self):
        Collection.objects.create(
            user=self.user,
            name='Summer Trip',
            start_date=date.today() + timedelta(days=14),
            end_date=date.today() + timedelta(days=21),
        )

        self.client.force_authenticate(user=self.user)
        response = self.client.get('/api/dashboard/')

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data['upcoming_trips']), 1)
        self.assertEqual(data['upcoming_trips'][0]['name'], 'Summer Trip')
        self.assertEqual(data['stats']['trips_count'], 1)

    def test_dashboard_omits_activities_by_category(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get('/api/dashboard/')

        self.assertEqual(response.status_code, 200)
        self.assertNotIn('activities_by_category', response.json()['stats'])

    def test_counts_endpoint_still_includes_activities_by_category(self):
        self.client.force_authenticate(user=self.user)
        response = self.client.get(f'/api/users/{self.user.username}/stats/')

        self.assertEqual(response.status_code, 200)
        self.assertIn('activities_by_category', response.json())


class DashboardTripZoneTestCase(DashboardAPITestCase):
    def test_active_trip_uses_trip_zone(self):
        # 16:00Z on Jan 10 is already Jan 11 in Tokyo, where the trip has started.
        trip = Collection.objects.create(
            user=self.user, name='Tokyo', type='trip', timezone='Asia/Tokyo',
            start_date=date(2027, 1, 11), end_date=date(2027, 1, 13),
        )
        now = datetime(2027, 1, 10, 16, 0, tzinfo=dt_timezone.utc)
        self.client.force_authenticate(user=self.user)
        with mock.patch('adventures.services.visited.timezone.now', return_value=now):
            data = self.client.get('/api/dashboard/').json()
        self.assertEqual(data['active_trip']['id'], str(trip.id))
        self.assertEqual(data['upcoming_trips'], [])

    def test_today_lists_only_the_active_trips_plan_for_its_own_day(self):
        trip = Collection.objects.create(
            user=self.user, name='Tokyo', type='trip', timezone='Asia/Tokyo',
            start_date=date(2027, 1, 11), end_date=date(2027, 1, 13),
        )
        Note.objects.create(user=self.user, collection=trip, name='First day', date=date(2027, 1, 11))
        Note.objects.create(user=self.user, collection=trip, name='Second day', date=date(2027, 1, 12))
        Note.objects.create(user=self.user, name='Not in the trip', date=date(2027, 1, 11))
        now = datetime(2027, 1, 10, 16, 0, tzinfo=dt_timezone.utc)
        self.client.force_authenticate(user=self.user)
        with mock.patch('adventures.services.visited.timezone.now', return_value=now):
            data = self.client.get('/api/dashboard/').json()
        self.assertEqual([event['title'] for event in data['today_events']], ['First day'])

    def test_recent_trip_ends_two_weeks_after_the_trip_in_its_zone(self):
        # Honolulu is still on the last day when UTC is on the next.
        trip = Collection.objects.create(
            user=self.user, name='Oahu', type='trip', timezone='Pacific/Honolulu',
            start_date=date(2027, 1, 5), end_date=date(2027, 1, 9),
        )
        self.client.force_authenticate(user=self.user)
        for now, expected in (
            (datetime(2027, 1, 10, 5, 0, tzinfo=dt_timezone.utc), None),
            (datetime(2027, 1, 10, 12, 0, tzinfo=dt_timezone.utc), str(trip.id)),
            (datetime(2027, 1, 24, 5, 0, tzinfo=dt_timezone.utc), str(trip.id)),
            (datetime(2027, 1, 24, 12, 0, tzinfo=dt_timezone.utc), None),
        ):
            with self.subTest(now=now), mock.patch(
                'adventures.services.visited.timezone.now', return_value=now
            ):
                recent = self.client.get('/api/dashboard/').json()['recent_trip']
                self.assertEqual(recent and recent['id'], expected)
