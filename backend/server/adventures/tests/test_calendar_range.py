from datetime import datetime, timezone as dt_timezone

from rest_framework.test import APITestCase

from adventures.models import Lodging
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
