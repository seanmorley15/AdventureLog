"""
Add travelers to a trip: the people join the trip's visits (on its dates, or the ones it logged when
undated, or only the ones chosen), and the preview says what that would do without doing it.
"""
from django.core.cache import cache
from django.test import override_settings

from adventures.models import CollectionActivity, CollectionItineraryItem, Location, Visit
from adventures.tests.travelers.helpers import TravelerTestBase, utc


def at(y, m, d, hour=12):
    return utc(y, m, d, hour)


def _counts(response):
    data = response.json()
    return {'visits': data['visits'], 'locations': data['locations']}


class AddToTripTests(TravelerTestBase):
    def _url(self):
        return f'/api/collections/{self.trip.id}/add-travelers/'

    def _post(self, user, who):
        self.as_user(user)
        return self.client.post(self._url(), {'user_uuids': [str(u.uuid) for u in who]}, format='json')

    def _preview(self, user, who):
        self.as_user(user)
        query = '&'.join(f'user_uuids={u.uuid}' for u in who)
        return self.client.get(f'/api/collections/{self.trip.id}/add-travelers-preview/?{query}')

    def test_add_travelers_dated_trip(self):
        june = self.visit([self.owner], at(2026, 6, 2))
        old = self.visit([self.owner], at(2025, 1, 1))
        response = self._post(self.owner, [self.editor])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json(), {'visits': 1, 'locations': 1})
        self.assertEqual(self.names(june), ['editor', 'owner'])
        self.assertEqual(self.names(old), ['owner'])
        self.assertTrue(CollectionActivity.objects.filter(
            collection=self.trip, verb=CollectionActivity.Verb.TRAVELERS_ADDED).exists())

    def test_dated_trip_includes_whole_last_day(self):
        late = self.visit([self.owner], at(2026, 6, 3, 23))
        after = self.visit([self.owner], at(2026, 6, 4, 1))
        self.assertEqual(self._post(self.editor, [self.editor]).json(), {'visits': 1, 'locations': 1})
        self.assertIn('editor', self.names(late))
        self.assertNotIn('editor', self.names(after))

    def test_visit_that_already_has_them_is_not_counted(self):
        self.visit([self.owner, self.editor], at(2026, 6, 2))
        self.assertEqual(self._post(self.owner, [self.editor]).json(), {'visits': 0, 'locations': 0})

    def test_add_travelers_undated_trip_only_logged_visits(self):
        self.trip.start_date = None
        self.trip.end_date = None
        self.trip.save()
        logged = self.visit([self.owner], at(2026, 6, 2))
        unlogged = self.visit([self.owner], at(2026, 6, 2))
        CollectionItineraryItem.objects.filter(pk=self.stop.pk).update(logged_visit=logged)
        Visit.objects.filter(pk=logged.pk).update(collection=self.trip)
        response = self._post(self.owner, [self.editor])
        self.assertEqual(response.json(), {'visits': 1, 'locations': 1})
        self.assertEqual(self.names(logged), ['editor', 'owner'])
        self.assertEqual(self.names(unlogged), ['owner'])

    def test_counts_distinct_locations_and_duplicate_uuids_are_fine(self):
        other = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        other.collections.add(self.trip)
        self.visit([self.owner], at(2026, 6, 1))
        self.visit([self.owner], at(2026, 6, 2))
        self.visit([self.owner], at(2026, 6, 2), location=other)
        self.as_user(self.owner)
        uuid = str(self.editor.uuid)
        response = self.client.post(self._url(), {'user_uuids': [uuid, uuid]}, format='json')
        self.assertEqual(response.json(), {'visits': 3, 'locations': 2})

    def test_preview_changes_nothing(self):
        visit = self.visit([self.owner], at(2026, 6, 2))
        response = self._preview(self.owner, [self.editor])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(_counts(response), {'visits': 1, 'locations': 1})
        self.assertEqual(self.names(visit), ['owner'])
        self.assertFalse(CollectionActivity.objects.filter(verb=CollectionActivity.Verb.TRAVELERS_ADDED).exists())

    def test_preview_counts_several_people_and_follows_the_same_rules(self):
        self.visit([self.owner, self.editor], at(2026, 6, 2))
        self.assertEqual(_counts(self._preview(self.owner, [self.editor])), {'visits': 0, 'locations': 0})
        self.assertEqual(_counts(self._preview(self.editor, [self.editor, self.viewer])), {'visits': 1, 'locations': 1})
        self.assertEqual(self._preview(self.viewer, [self.viewer]).status_code, 403)
        self.assertEqual(self._preview(self.stranger, [self.stranger]).status_code, 404)
        refused = self._preview(self.owner, [self.stranger])
        self.assertEqual((refused.status_code, refused.json()['code']), (400, 'traveler_not_allowed'))

    def test_preview_needs_someone(self):
        self.as_user(self.owner)
        response = self.client.get(f'/api/collections/{self.trip.id}/add-travelers-preview/')
        self.assertEqual(response.status_code, 400)
        self.assertIn('user_uuids', response.json()['fields'])

    def test_a_viewer_is_forbidden_and_a_non_member_is_not_found(self):
        self.assertEqual(self._post(self.viewer, [self.viewer]).status_code, 403)
        self.assertEqual(self._post(self.stranger, [self.stranger]).status_code, 404)

    def test_one_non_member_uuid_refuses_the_whole_request(self):
        visit = self.visit([self.owner], at(2026, 6, 2))
        response = self._post(self.owner, [self.editor, self.stranger])
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(self.names(visit), ['owner'])

    def test_malformed_collection_id_is_404(self):
        self.as_user(self.owner)
        for path in ('add-travelers/', 'leave/'):
            response = self.client.post(f'/api/collections/not-a-uuid/{path}', {}, format='json')
            self.assertEqual(response.status_code, 404, (path, response.content))
        for path in ('add-travelers-preview/', 'leave-preview/'):
            response = self.client.get(f'/api/collections/not-a-uuid/{path}')
            self.assertEqual(response.status_code, 404, (path, response.content))


class ChosenVisitsTests(TravelerTestBase):
    """``visit_ids`` adds people to some of the trip's visits; the preview lists them all to choose from."""

    def setUp(self):
        super().setUp()
        self.pier = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        self.pier.collections.add(self.trip)
        self.first = self.visit([self.owner], at(2026, 6, 1, 0))
        self.second = self.visit([self.owner, self.editor], at(2026, 6, 2, 0), location=self.pier)
        self.third = self.visit([self.owner], at(2026, 6, 3, 0), location=self.pier)
        self.elsewhere = self.visit([self.owner], at(2025, 1, 1))
        self.as_user(self.owner)

    def _url(self):
        return f'/api/collections/{self.trip.id}/add-travelers/'

    def test_the_preview_lists_every_visit_with_who_is_already_on(self):
        response = self.client.get(
            f'/api/collections/{self.trip.id}/add-travelers-preview/?user_uuids={self.editor.uuid}'
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(_counts(response), {'visits': 2, 'locations': 2})
        self.assertEqual(response.json()['candidates'], [
            {'id': str(self.first.id), 'location_id': str(self.hut.id), 'location_name': 'Hut',
             'start_date': '2026-06-01', 'end_date': '2026-06-01', 'already_on': False},
            {'id': str(self.second.id), 'location_id': str(self.pier.id), 'location_name': 'Pier',
             'start_date': '2026-06-02', 'end_date': '2026-06-02', 'already_on': True},
            {'id': str(self.third.id), 'location_id': str(self.pier.id), 'location_name': 'Pier',
             'start_date': '2026-06-03', 'end_date': '2026-06-03', 'already_on': False},
        ])

    def test_only_the_chosen_visits_gain_them(self):
        response = self.client.post(self._url(), {
            'user_uuids': [str(self.editor.uuid)], 'visit_ids': [str(self.third.id)],
        }, format='json')
        self.assertEqual(response.json(), {'visits': 1, 'locations': 1})
        self.assertIn('editor', self.names(self.third))
        self.assertNotIn('editor', self.names(self.first))

    def test_the_preview_counts_the_chosen_ones(self):
        response = self.client.get(
            f'/api/collections/{self.trip.id}/add-travelers-preview/?user_uuids={self.editor.uuid}'
            f'&visit_ids={self.first.id}&visit_ids={self.second.id}'
        )
        self.assertEqual(_counts(response), {'visits': 1, 'locations': 1})
        self.assertEqual(len(response.json()['candidates']), 3)

    def test_a_visit_outside_the_trip_is_refused(self):
        response = self.client.post(self._url(), {
            'user_uuids': [str(self.editor.uuid)], 'visit_ids': [str(self.first.id), str(self.elsewhere.id)],
        }, format='json')
        self.assertEqual((response.status_code, response.json()['code']), (400, 'visit_not_in_trip'))
        self.assertNotIn('editor', self.names(self.first))
        self.assertNotIn('editor', self.names(self.elsewhere))


class AddTravelersThrottleTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    @override_settings(ENABLE_RATE_LIMITS=True, RATE_LIMIT_RATES={'add_travelers': '2/minute'})
    def test_add_travelers_is_rate_limited(self):
        self.as_user(self.owner)
        codes = [
            self.client.post(
                f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [str(self.editor.uuid)]}, format='json'
            ).status_code
            for _ in range(3)
        ]
        self.assertEqual(codes, [200, 200, 429])
