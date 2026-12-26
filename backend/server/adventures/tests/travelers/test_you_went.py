"""``you_went``: the server's one answer to "does this visit count as visited for me?"."""
from datetime import datetime, timezone as dt_timezone
from unittest import mock

from adventures.tests.travelers.helpers import TravelerTestBase

NOW = datetime(2026, 6, 2, 12, 0, tzinfo=dt_timezone.utc)


@mock.patch('django.utils.timezone.now', return_value=NOW)
class YouWentTests(TravelerTestBase):
    def you_went(self, visit, user):
        self.as_user(user)
        response = self.client.get(f'/api/visits/{visit.id}/')
        self.assertEqual(response.status_code, 200, response.data)
        return response.data['you_went']

    def test_you_went_is_true_only_for_a_started_visit_you_were_on(self, _now):
        visit = self.visit([self.owner], collection=self.trip)
        self.assertTrue(self.you_went(visit, self.owner))
        # A trip member who was not on it sees it, but did not go.
        self.assertFalse(self.you_went(visit, self.editor))

    def test_a_visit_that_has_not_started_is_not_yet_visited(self, _now):
        # Older data can still hold a future date.
        visit = self.visit([self.owner], start='2026-07-01T00:00:00Z', collection=self.trip)
        self.assertFalse(self.you_went(visit, self.owner))

    def test_a_visit_inside_a_location_carries_it_too(self, _now):
        self.visit([self.owner], collection=self.trip)
        self.as_user(self.owner)
        response = self.client.get(f'/api/locations/{self.hut.id}/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual([v['you_went'] for v in response.data['visits']], [True])
