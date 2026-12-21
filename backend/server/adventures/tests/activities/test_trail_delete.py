"""Deleting a trail unlinks its activities instead of deleting them, recorded files and all."""
from datetime import date

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from django.test.utils import CaptureQueriesContext

from adventures.models import Activity, Collection, CollectionGuestLink, Location, Trail
from adventures.services.day_plan import convert_collection, get_day_by_index
from adventures.tests.base import make_user
from adventures.tests.activities.factories import make_gpx, walk
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase


class TrailDeleteTests(TempMedia, TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.trail = Trail.objects.create(
            user=self.owner, location=self.hut, name='Reinebringen', link='https://example.com/reinebringen'
        )

    def activity(self, user, visit, name):
        return Activity.objects.create(
            user=user, visit=visit, trail=self.trail, name=name,
            gpx_file=ContentFile(make_gpx(walk(30)), name=f'{name}.gpx'),
        )

    def test_deleting_trail_keeps_linked_activities(self):
        mine = self.activity(self.owner, self.visit([self.owner]), 'owner-hike')
        theirs = self.activity(self.editor, self.visit([self.editor]), 'editor-hike')

        self.as_user(self.owner)
        response = self.client.delete(f'/api/trails/{self.trail.id}/')
        self.assertEqual(response.status_code, 204)

        self.assertFalse(Trail.objects.filter(pk=self.trail.pk).exists())
        for activity in (mine, theirs):
            self.assertTrue(Activity.objects.filter(pk=activity.pk).exists(), activity.name)
            activity.refresh_from_db()
            self.assertIsNone(activity.trail_id)
            self.assertTrue(default_storage.exists(activity.gpx_file.name), activity.name)

    def test_trail_reports_how_many_activities_are_linked(self):
        self.activity(self.owner, self.visit([self.owner]), 'owner-hike')
        self.activity(self.editor, self.visit([self.editor]), 'editor-hike')

        self.as_user(self.owner)
        response = self.client.get(f'/api/trails/{self.trail.id}/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['activity_count'], 2)

        location = self.client.get(f'/api/locations/{self.hut.id}/')
        self.assertEqual(location.status_code, 200)
        self.assertEqual([trail['activity_count'] for trail in location.data['trails']], [2])

    def test_deleting_a_day_trail_keeps_the_day_activity_and_its_count_reaches_the_trip(self):
        day = get_day_by_index(self.trip, 1)
        day_trail = Trail.objects.create(user=self.owner, day=day, name='Ridge', link='https://example.com/ridge')
        hike = Activity.objects.create(user=self.editor, day=day, trail=day_trail, name='Ridge hike')

        self.as_user(self.editor)
        trip = self.client.get(f'/api/collections/{self.trip.id}/')
        self.assertEqual(trip.status_code, 200)
        self.assertEqual([t['activity_count'] for t in trip.data['day_trails']], [1])

        response = self.client.delete(f'/api/trails/{day_trail.id}/')
        self.assertEqual(response.status_code, 204)
        hike.refresh_from_db()
        self.assertIsNone(hike.trail_id)
        self.assertEqual(hike.day_id, day.id)

    def count_seen(self, **headers):
        trail = self.client.get(f'/api/trails/{self.trail.id}/', **headers)
        self.assertEqual(trail.status_code, 200)
        location = self.client.get(f'/api/locations/{self.hut.id}/', **headers)
        self.assertEqual(location.status_code, 200)
        return trail.data['activity_count'], [t['activity_count'] for t in location.data['trails']]

    def test_count_leaves_out_activities_on_visits_the_viewer_cannot_see(self):
        # The owner's own visit, with no trip and outside the trip's dates: the editor cannot see it.
        self.activity(self.owner, self.visit([self.owner], start='2025-01-10T00:00:00Z'), 'owner-winter-hike')
        self.activity(self.editor, self.visit([self.editor]), 'editor-hike')

        self.as_user(self.editor)
        self.assertEqual(self.count_seen(), (1, [1]))
        self.as_user(self.owner)
        self.assertEqual(self.count_seen(), (2, [2]))

    def test_guest_link_counts_what_the_guest_view_shows(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Family')
        self.activity(self.owner, self.visit([self.owner], start='2025-01-10T00:00:00Z'), 'owner-winter-hike')
        self.activity(self.editor, self.visit([self.editor]), 'editor-hike')
        day = get_day_by_index(self.trip, 1)
        day_trail = Trail.objects.create(user=self.owner, day=day, name='Ridge', link='https://example.com/ridge')
        Activity.objects.create(user=self.owner, day=day, trail=day_trail, name='Ridge hike')

        self.as_anonymous()
        trip = self.client.get(f'/api/collections/{self.trip.id}/', HTTP_X_GUEST_TOKEN=link.token)
        self.assertEqual(trip.status_code, 200)
        self.assertEqual([t['activity_count'] for t in trip.data['day_trails']], [1])
        hut = next(loc for loc in trip.data['locations'] if loc['id'] == str(self.hut.id))
        self.assertEqual([t['activity_count'] for t in hut['trails']], [1])

    def test_day_activity_counts_only_for_members_of_its_trip(self):
        other = make_user('other-owner')
        other_trip = Collection.objects.create(
            user=other, name='Elsewhere', type='trip', start_date=date(2026, 7, 1), end_date=date(2026, 7, 2),
        )
        convert_collection(other_trip)
        other_trip.shared_with.add(self.owner)
        # A day activity of a trip the editor is not on, linked to the hut trail they can see.
        Activity.objects.create(user=other, day=get_day_by_index(other_trip, 1), trail=self.trail, name='Away')

        self.as_user(self.editor)
        self.assertEqual(self.count_seen(), (0, [0]))
        self.as_user(self.owner)
        self.assertEqual(self.count_seen(), (1, [1]))

    def count_queries(self, queries):
        return [
            q['sql'] for q in queries
            if 'COUNT(' in q['sql'] and '"adventures_activity"' in q['sql'] and '"trail_id"' in q['sql']
        ]

    def test_counts_only_the_trails_in_the_response_in_one_query(self):
        second = Trail.objects.create(
            user=self.owner, location=self.hut, name='Second', link='https://example.com/second'
        )
        visit = self.visit([self.owner])
        Activity.objects.create(user=self.owner, visit=visit, trail=self.trail, name='one')
        Activity.objects.create(user=self.owner, visit=visit, trail=second, name='two')
        Activity.objects.create(user=self.owner, visit=visit, trail=second, name='three')
        # A trail on another location, which the response does not show.
        elsewhere = Location.objects.create(user=self.owner, name='Elsewhere')
        far = Trail.objects.create(user=self.owner, location=elsewhere, name='Far', link='https://example.com/far')
        Activity.objects.create(
            user=self.owner, visit=self.visit([self.owner], location=elsewhere), trail=far, name='far'
        )

        self.as_user(self.owner)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(f'/api/locations/{self.hut.id}/')
        self.assertEqual(response.status_code, 200)
        counts = {str(t['id']): t['activity_count'] for t in response.data['trails']}
        self.assertEqual(counts, {str(self.trail.id): 1, str(second.id): 2})
        [sql] = self.count_queries(queries)
        # Filtered to the response's trails (the SQL shows uuids without dashes).
        self.assertIn(self.trail.id.hex, sql)
        self.assertIn(second.id.hex, sql)
        self.assertNotIn(far.id.hex, sql)

        # A trip whose locations each have trails is still answered by one count query.
        elsewhere.collections.add(self.trip)
        with CaptureQueriesContext(connection) as queries:
            trip = self.client.get(f'/api/collections/{self.trip.id}/')
        self.assertEqual(trip.status_code, 200)
        seen = {str(t['id']): t['activity_count'] for row in trip.data['locations'] for t in row.get('trails', [])}
        self.assertEqual(seen, {str(self.trail.id): 1, str(second.id): 2, str(far.id): 1})
        self.assertEqual(len(self.count_queries(queries)), 1)
