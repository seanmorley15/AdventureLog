"""
Lists that show travelers, visited flags or the creator fields, and releasing a member, cost a number
of queries that does not grow with the rows they cover.
"""
from django.core.files.base import ContentFile
from django.db import connection, transaction
from django.test.utils import CaptureQueriesContext

from adventures.models import Activity, Collection, ContentAttachment, ContentImage, Location, Notification
from adventures.services import travelers
from adventures.tests.factories import GPX, PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, utc


class QueryCountBase(TravelerTestBase):
    def _queries(self, path):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.content)
        return len(queries)

    def _places(self, count, who=None, prefix='Extra'):
        for n in range(count):
            place = Location.objects.create(user=self.owner, name=f'{prefix} {Location.objects.count()}', is_public=False)
            place.collections.add(self.trip)
            self.visit(who or [self.owner, self.editor], location=place)


class ListQueryCountTests(QueryCountBase):
    def test_locations_list_and_pins_do_not_query_per_row(self):
        def warm_queries(url):
            self.client.get(url)
            return self._queries(url)

        self.as_user(self.editor)
        self._places(2)
        few = {url: warm_queries(url) for url in ('/api/locations/', '/api/locations/pins/')}
        self._places(8)
        for url, count in few.items():
            self.assertEqual(warm_queries(url), count, url)

    def test_visits_list(self):
        self.as_user(self.editor)
        self._places(3)
        few = self._queries('/api/visits/')
        self._places(15)
        many = self._queries('/api/visits/')
        self.assertLessEqual(many, few, f'{few} queries for 3 visits, {many} for 18')

    def test_suggest(self):
        self.as_user(self.owner)
        self._places(3)
        few = self._queries('/api/locations/suggest/')
        self._places(15)
        many = self._queries('/api/locations/suggest/')
        self.assertLessEqual(many, few, f'{few} queries for 4 places, {many} for 19')

    def test_notifications_list(self):
        def notes(count):
            for n in range(count):
                place = Location.objects.create(user=self.owner, name=f'Note {n}', is_public=False)
                place.collections.add(self.trip)
                visit = self.visit([self.owner], location=place)
                Notification.objects.create(
                    user=self.editor, kind=Notification.Kind.VISIT_TRAVELER_ADDED, actor_user=self.owner,
                    actor_name='owner', data={
                        'count': 1, 'locations': 1, 'visit_id': str(visit.pk), 'location_id': str(place.pk),
                        'location_name': place.name, 'collection_id': str(self.trip.pk), 'collection_name': 'Lofoten',
                    },
                )

        self.as_user(self.editor)
        notes(3)
        few = self._queries('/api/notifications/')
        notes(15)
        many = self._queries('/api/notifications/')
        self.assertLessEqual(many, few, f'{few} queries for 3 notifications, {many} for 18')

    def test_hidden_visits_cost_no_queries_per_visit(self):
        self.as_user(self.editor)
        for path in ('/api/visits/', f'/api/locations/{self.hut.id}/', '/api/locations/', f'/api/collections/{self.trip.id}/'):
            with self.subTest(path=path):
                for n in range(2):
                    self.visit([self.owner], utc(2025, 1, 1 + n))
                few = self._queries(path)
                for n in range(12):
                    self.visit([self.owner], utc(2025, 1, 1 + n))
                many = self._queries(path)
                self.assertLessEqual(many, few, f'{few} queries before, {many} after')

    def test_a_public_profiles_locations(self):
        self.owner.public_profile = True
        self.owner.profile_visibility = 'public'
        self.owner.save()
        # A public place in the trip that the editor travelled to and the owner did not.
        self.hut.is_public = True
        self.hut.save()
        self.visit([self.editor], '2026-01-01T00:00:00Z')
        self.as_user(self.editor)
        for path in (f'/api/users/{self.owner.username}/', f'/api/users/{self.owner.username}/locations/'):
            with self.subTest(path=path):
                Location.objects.filter(name__startswith='P ').delete()
                self._public_places(2)
                few = self._queries(path)
                self._public_places(2)
                many = self._queries(path)
                self.assertLessEqual(many, few, f'{few} queries for 3 places, {many} for 5')

    def _public_places(self, count):
        for n in range(count):
            place = Location.objects.create(user=self.owner, created_by=self.editor, name=f'P {n}', is_public=True)
            place.collections.add(self.trip)
            self.visit([self.owner], '2026-01-01T00:00:00Z', location=place)


class CreatorFieldsQueryCountTests(QueryCountBase):
    """
    ``added_by`` and ``can_delete`` cost no queries per row, for the owner and for the collaborator
    who added the places (whose rows each need the ``creator_may_delete`` checks).
    """

    def _added(self, count):
        for n in range(count):
            place = Location.objects.create(user=self.owner, created_by=self.editor, name=f'Added {n}', is_public=False)
            place.collections.add(self.trip)
            self.visit([self.editor], location=place)

    def _flat(self, path, few_count, many_count):
        self._added(few_count)
        few = self._queries(path)
        self._added(many_count - few_count)
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(path)
        return few, len(queries), response.json()

    def test_locations_list_and_collection_detail(self):
        for path, rows in (('/api/locations/', 'results'), (f'/api/collections/{self.trip.id}/', 'locations')):
            for viewer in (self.editor, self.owner):
                with self.subTest(path=path, viewer=viewer.username):
                    Location.objects.filter(name__startswith='Added').delete()
                    self.as_user(viewer)
                    few, many, body = self._flat(path, 2, 4)
                    self.assertLessEqual(many, few, f'{few} queries for 2 places, {many} for 4')
                    row = next(r for r in body[rows] if r['name'].startswith('Added'))
                    self.assertEqual(row['added_by']['username'], 'editor')
                    self.assertIs(row['can_delete'], True)

    def test_dashboard_recent_locations(self):
        # The dashboard shows at most three recent places.
        self.as_user(self.editor)
        few, many, body = self._flat('/api/dashboard/', 1, 3)
        self.assertLessEqual(many, few, f'{few} queries for 1 place, {many} for 3')
        self.assertEqual(len(body['recent_locations']), 3)
        self.assertIs(body['recent_locations'][0]['can_delete'], True)


class _Rollback(Exception):
    pass


class ReleaseQueryCountTests(TempMedia, TravelerTestBase):
    """
    Releasing a member with copies costs a fixed number of queries per place, however many photos,
    attachments and activities each one holds: copies share files and their rows are inserted in bulk.
    """

    def _place(self, n, rows):
        place = Location.objects.create(user=self.owner, name=f'Place {n}', is_public=False)
        place.collections.add(self.trip)
        visit = self.visit([self.owner, self.editor], location=place)
        for i in range(rows):
            ContentImage.objects.create(user=self.owner, image=ContentFile(PNG, name='p.png'), content_object=place)
            ContentImage.objects.create(user=self.editor, image=ContentFile(PNG, name='v.png'), content_object=visit)
            ContentAttachment.objects.create(
                user=self.editor, file=ContentFile(b'x', name='a.txt'), name=f'a{i}', content_object=visit
            )
            run = Activity.objects.create(
                user=self.editor, visit=visit, name=f'Run {i}', gpx_file=ContentFile(GPX, name='r.gpx')
            )
            ContentImage.objects.create(user=self.editor, image=ContentFile(PNG, name='r.png'), content_object=run)

    def _release_queries(self, places, rows):
        """Queries for releasing the editor from ``places`` places of ``rows`` uploads each, then rolled back."""
        try:
            with transaction.atomic():
                for n in range(places):
                    self._place(n, rows)
                with CaptureQueriesContext(connection) as queries:
                    copied = travelers.release_member(self.trip, self.editor, keep_copies=True)
                self.assertEqual(copied, places)
                self.assertEqual(
                    ContentImage.objects.filter(user=self.editor, object_id__in=Location.objects.filter(
                        user=self.editor).values('pk')).count(),
                    places * rows,
                )
                raise _Rollback
        except _Rollback:
            pass
        return len(queries)

    def test_rows_on_a_place_cost_no_extra_queries(self):
        one = self._release_queries(1, 1)
        many = self._release_queries(1, 4)
        self.assertEqual(many, one, f'{one} queries for 1 of each upload, {many} for 4')

    def test_each_place_costs_the_same(self):
        one = self._release_queries(1, 2)
        two = self._release_queries(2, 2)
        five = self._release_queries(5, 2)
        per_place = two - one
        self.assertEqual(five - one, 4 * per_place, f'{one}, {two}, {five} queries for 1, 2, 5 places')

    def test_deleting_a_collection_without_traveled_places_costs_one_select(self):
        folder = Collection.objects.create(user=self.owner, name='Plain')
        for i in range(6):
            Location.objects.create(user=self.owner, name=f'P{i}').collections.add(folder)
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(travelers.release_collection_travelers(folder), 0)
        selects = [q for q in queries.captured_queries if q['sql'].startswith('SELECT')]
        self.assertEqual(len(selects), 1)
