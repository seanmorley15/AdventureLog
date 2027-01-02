"""Sorting the collections list: ascending means A to Z, earliest first, oldest first."""

from datetime import date, timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Collection
from users.models import CustomUser


class CollectionSortingTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='sort-user', email='sort-user@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.user)
        now = timezone.now()
        spec = [
            # name, start, end, updated this many days ago
            ('beta', date(2026, 3, 1), date(2026, 3, 5), 3),
            ('Alpha', date(2026, 1, 1), date(2026, 1, 5), 1),
            ('gamma', date(2026, 2, 1), date(2026, 2, 5), 2),
            ('Delta (undated)', None, None, 4),
        ]
        for name, start, end, days_ago in spec:
            collection = Collection.objects.create(
                user=self.user, name=name, start_date=start, end_date=end, type='trip' if start else 'folder'
            )
            Collection.objects.filter(pk=collection.pk).update(updated_at=now - timedelta(days=days_ago))

    def names(self, **params):
        response = self.client.get('/api/collections/', params)
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        return [c['name'] for c in body.get('results', body)]

    def test_name_ascending_is_a_to_z_ignoring_case(self):
        self.assertEqual(self.names(ordering='name'), ['Alpha', 'beta', 'Delta (undated)', 'gamma'])

    def test_name_descending_is_z_to_a(self):
        self.assertEqual(self.names(ordering='-name'), ['gamma', 'Delta (undated)', 'beta', 'Alpha'])

    def test_with_no_parameters_the_list_is_a_to_z(self):
        self.assertEqual(self.names(), ['Alpha', 'beta', 'Delta (undated)', 'gamma'])

    def test_start_date_ascending_is_earliest_first_with_undated_last(self):
        self.assertEqual(self.names(ordering='start_date'), ['Alpha', 'gamma', 'beta', 'Delta (undated)'])

    def test_start_date_descending_is_latest_first_with_undated_last(self):
        self.assertEqual(self.names(ordering='-start_date'), ['beta', 'gamma', 'Alpha', 'Delta (undated)'])

    def test_updated_at_descending_is_most_recent_first(self):
        self.assertEqual(self.names(ordering='-updated_at'), ['Alpha', 'gamma', 'beta', 'Delta (undated)'])

    def test_updated_at_ascending_is_oldest_first(self):
        self.assertEqual(self.names(ordering='updated_at'), ['Delta (undated)', 'beta', 'gamma', 'Alpha'])

    def test_an_unknown_ordering_is_a_validation_error(self):
        response = self.client.get('/api/collections/', {'ordering': 'bogus'})
        self.assertEqual(response.status_code, 400)
        self.assertIn('ordering', response.json()['fields'])

    def test_status_ordering_puts_trips_in_progress_first(self):
        today = date.today()
        for name, start, end in [
            ('done', today - timedelta(days=20), today - timedelta(days=10)),
            ('soon', today + timedelta(days=10), today + timedelta(days=12)),
            ('now', today - timedelta(days=1), today + timedelta(days=1)),
            ('later', today + timedelta(days=30), today + timedelta(days=32)),
            ('undated trip', None, None),
        ]:
            Collection.objects.create(user=self.user, name=name, start_date=start, end_date=end, type='trip')
        names = self.names(type='trip', ordering='status')
        self.assertEqual(names[:3], ['now', 'soon', 'later'])
        self.assertIn('done', names[3:-1])
        self.assertEqual(names[-1], 'undated trip')
