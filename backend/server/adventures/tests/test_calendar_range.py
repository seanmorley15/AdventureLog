from datetime import datetime, timezone as dt_timezone

from rest_framework.test import APITestCase

from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, CollectionItineraryDay, CollectionItineraryItem, Lodging, Transportation
from users.models import CustomUser


class CalendarRangeLocalDateTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='range-user', email='range@example.com', password='testpassword123'
        )
        # 7 PM to 10 PM in New York on Jan 10 is 00:00Z to 03:00Z on Jan 11.
        self.stay = Lodging.objects.create(
            user=self.user, name='Evening stay', timezone='America/New_York',
            check_in=datetime(2027, 1, 11, 0, tzinfo=dt_timezone.utc),
            check_out=datetime(2027, 1, 11, 3, tzinfo=dt_timezone.utc),
        )
        self.client.force_authenticate(self.user)

    def ids(self, day):
        response = self.client.get('/api/calendar/events/', {'start': day, 'end': day})
        self.assertEqual(response.status_code, 200, response.content)
        return [e['id'] for e in response.json()['events']]

    def test_evening_booking_west_of_utc_filters_by_local_date(self):
        self.assertIn(f'lodging-{self.stay.id}', self.ids('2027-01-10'))
        self.assertNotIn(f'lodging-{self.stay.id}', self.ids('2027-01-11'))

    def test_a_booking_outside_its_trips_dates_is_found(self):
        trip = Collection.objects.create(
            user=self.user, name='June trip', type='trip', start_date='2027-06-01', end_date='2027-06-05',
        )
        stay = Lodging.objects.create(
            user=self.user, name='The night before', collection=trip, timezone='UTC',
            check_in=datetime(2027, 3, 10, 15, tzinfo=dt_timezone.utc),
            check_out=datetime(2027, 3, 14, 10, tzinfo=dt_timezone.utc),
        )
        self.assertIn(f'lodging-{stay.id}', self.ids('2027-03-12'))
        self.assertNotIn(f'lodging-{stay.id}', self.ids('2027-06-03'))

    def test_a_planned_journey_with_only_an_arrival_lasts_until_it(self):
        trip = Collection.objects.create(
            user=self.user, name='June trip', type='trip', start_date='2027-06-01', end_date='2027-06-01',
        )
        day, _ = CollectionItineraryDay.objects.get_or_create(collection=trip, index=1, defaults={'date': '2027-06-01'})
        ride = Transportation.objects.create(
            user=self.user, name='Slow boat', type='boat', collection=trip,
            end_date=datetime(2027, 7, 20, 10, tzinfo=dt_timezone.utc),
        )
        CollectionItineraryItem.objects.create(
            collection=trip, day=day, order=0, object_id=ride.id,
            content_type=ContentType.objects.get_for_model(Transportation),
        )
        self.assertIn(f'transportation-{ride.id}', self.ids('2027-06-25'))
