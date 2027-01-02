from datetime import datetime, timezone as dt_timezone

from rest_framework.test import APITestCase

from adventures.models import Activity, Location, Visit
from users.models import CustomUser


class ActivityPagingTests(APITestCase):
    def test_a_part_at_a_time_newest_first(self):
        user = CustomUser.objects.create_user('pager', 'pager@example.com', 'testpassword123')
        visit = Visit.objects.create(location=Location.objects.create(user=user, name='Park'))
        for name, day in (('first', 1), ('undated', None), ('third', 3), ('second', 2)):
            start = datetime(2026, 1, day, tzinfo=dt_timezone.utc) if day else None
            Activity.objects.create(user=user, visit=visit, name=name, start_date=start)
        self.client.force_authenticate(user)

        def names(**params):
            return [row['name'] for row in self.client.get('/api/activities/', params).json()]

        self.assertEqual(names(), ['third', 'second', 'first', 'undated'])
        self.assertEqual(names(limit=3), ['third', 'second', 'first'])
        self.assertEqual(names(limit=3, offset=3), ['undated'])
        self.assertEqual(self.client.get('/api/activities/', {'limit': 0}).status_code, 400)
