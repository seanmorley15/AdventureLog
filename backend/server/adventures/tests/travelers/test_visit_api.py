"""
Naming a visit's travelers through ``/api/visits/`` (and a location's nested visits), joining and
leaving it, and the ``TravelerError`` codes the traveler rules refuse with.
"""
import inspect
import uuid

from adventures.models import CollectionMember, Location, Notification, Visit
from adventures.services import travelers
from adventures.services.travelers import TravelerError
from adventures.tests.travelers.helpers import TravelerTestBase, usernames
from core.errors import ServiceError


class VisitTravelersApiTests(TravelerTestBase):
    def _payload(self, **extra):
        return {'location': str(self.hut.id), 'start_date': '2026-06-01T00:00:00Z', **extra}

    def test_create_visit_defaults_to_requester(self):
        self.as_user(self.editor)
        response = self.client.post('/api/visits/', self._payload(), format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(usernames(response.data['travelers']), ['editor'])
        self.assertEqual(self.names(Visit.objects.get(pk=response.data['id'])), ['editor'])

    def test_editor_sets_candidates(self):
        visit = self.visit([self.owner])
        self.as_user(self.editor)
        response = self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(self.owner.uuid), str(self.viewer.uuid)]},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(usernames(response.data['travelers']), ['owner', 'viewer'])
        self.assertNotIn('traveler_uuids', response.data)

    def test_lists_over_100_people_are_400(self):
        visit = self.visit([self.owner])
        self.as_user(self.owner)
        many = [str(uuid.uuid4()) for _ in range(101)]
        for field, send in (
            ('traveler_uuids', lambda: self.client.patch(
                f'/api/visits/{visit.id}/', {'traveler_uuids': many}, format='json')),
            ('traveler_uuids', lambda: self.client.post(
                f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/',
                {'traveler_uuids': many}, format='json')),
            ('user_uuids', lambda: self.client.post(
                f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': many}, format='json')),
        ):
            response = send()
            self.assertEqual(response.status_code, 400)
            self.assertIn('no more than 100', str(response.data['fields'][field]))

    def test_viewer_cannot_set_travelers_403(self):
        visit = self.visit([self.owner])
        self.as_user(self.viewer)
        response = self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(self.viewer.uuid)]}, format='json'
        )
        self.assertEqual(response.status_code, 403)
        response = self.client.post(
            '/api/visits/', self._payload(traveler_uuids=[str(self.viewer.uuid)]), format='json'
        )
        self.assertEqual(response.status_code, 403)

    def test_viewer_join_and_leave(self):
        visit = self.visit([self.owner])
        self.as_user(self.viewer)
        response = self.client.post(f'/api/visits/{visit.id}/join/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(usernames(response.data['travelers']), ['owner', 'viewer'])
        response = self.client.post(f'/api/visits/{visit.id}/leave/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(usernames(response.data['travelers']), ['owner'])

    def test_stranger_join_404(self):
        visit = self.visit([self.owner])
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/join/').status_code, 404)
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/leave/').status_code, 404)
        self.as_anonymous()
        self.assertIn(self.client.post(f'/api/visits/{visit.id}/join/').status_code, (401, 403))

    def test_last_traveler_leave_deletes_visit(self):
        visit = self.visit([self.viewer])
        self.as_user(self.viewer)
        response = self.client.post(f'/api/visits/{visit.id}/leave/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())

    def test_leave_by_non_traveler_is_a_no_op(self):
        visit = self.visit([self.owner])
        self.as_user(self.viewer)
        response = self.client.post(f'/api/visits/{visit.id}/leave/')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(list(visit.travelers.all()), [self.owner])

    def test_a_former_member_stays_on_until_they_leave_and_reads_nothing_else(self):
        visit = self.visit([self.owner, self.editor], notes='secret')
        # Off the trip without being released (as data from before the release rules could be).
        self.trip.shared_with.remove(self.editor)
        CollectionMember.objects.filter(collection=self.trip, user=self.editor).delete()
        self.as_user(self.owner)
        response = self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(self.owner.uuid)]}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.data)
        # They share no trip any more, so the owner no longer sees them, but they stay on it.
        self.assertEqual(usernames(response.data['travelers']), ['owner'])
        self.assertEqual(self.names(visit), ['editor', 'owner'])
        # The visit is no longer theirs to read...
        self.as_user(self.editor)
        listed = self.client.get('/api/visits/').data
        rows = listed['results'] if isinstance(listed, dict) else listed
        self.assertNotIn(str(visit.id), [row['id'] for row in rows])
        self.assertEqual(self.client.get(f'/api/visits/{visit.id}/').status_code, 404)
        # ...but only they can take themselves off, and get no body back.
        response = self.client.post(f'/api/visits/{visit.id}/leave/')
        self.assertEqual(response.status_code, 204, response.data)
        self.assertEqual(list(visit.travelers.all()), [self.owner])


class NestedVisitTravelerTests(TravelerTestBase):
    """Visits saved inside a location name the person saving them, like POST /api/visits/ does."""

    def test_an_editor_adding_a_visit_through_the_location_is_its_traveler(self):
        kept = self.visit([self.owner], '2026-05-01T00:00:00Z')
        self.as_user(self.editor)
        response = self.client.patch(
            f'/api/locations/{self.hut.id}/',
            {'visits': [{'id': str(kept.id), 'start_date': '2026-05-01T00:00:00Z'},
                        {'start_date': '2026-06-01T00:00:00Z'}]},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.names(Visit.objects.filter(location=self.hut).exclude(pk=kept.pk).get()), ['editor'])
        self.assertEqual(self.names(kept), ['owner'])
        self.assertFalse(Notification.objects.exists())

    def test_the_owner_creating_a_location_with_visits_is_their_traveler(self):
        self.as_user(self.owner)
        response = self.client.post(
            '/api/locations/', {'name': 'Pier', 'visits': [{'start_date': '2026-06-01T00:00:00Z'}]}, format='json'
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.names(Location.objects.get(pk=response.data['id']).visits.get()), ['owner'])


class TravelerErrorTests(TravelerTestBase):
    """The traveler rules refuse with ``TravelerError`` codes, and the service never imports DRF."""

    def _refused_through_the_api(self, visit, people, code):
        """Neither a change nor a create with ``people`` goes through, and neither leaves anything behind."""
        self.as_user(self.editor)
        uuids = [str(p.uuid) for p in people]
        response = self.client.patch(f'/api/visits/{visit.id}/', {'traveler_uuids': uuids}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data['code'], code)
        self.assertEqual(list(visit.travelers.all()), [self.owner])
        before = Visit.objects.count()
        response = self.client.post(
            '/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-06-01T00:00:00Z', 'traveler_uuids': uuids},
            format='json',
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Visit.objects.count(), before)

    def test_the_service_raises_service_errors_and_does_not_import_drf(self):
        self.assertNotIn('rest_framework', inspect.getsource(travelers))
        self.assertTrue(issubclass(TravelerError, ServiceError))

    def test_non_candidate_is_traveler_not_allowed(self):
        visit = self.visit([self.owner])
        with self.assertRaises(TravelerError) as ctx:
            travelers.set_travelers(visit, [self.stranger], self.editor)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ('traveler_not_allowed', 400))
        self._refused_through_the_api(visit, [self.stranger], 'traveler_not_allowed')

    def test_nobody_left_is_traveler_required(self):
        visit = self.visit([self.owner])
        with self.assertRaises(TravelerError) as ctx:
            travelers.set_travelers(visit, [], self.owner)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ('traveler_required', 400))
        self._refused_through_the_api(visit, [], 'traveler_required')

    def test_join_by_non_candidate_is_403(self):
        visit = self.visit([self.owner])
        with self.assertRaises(TravelerError) as ctx:
            travelers.join(visit, self.stranger)
        self.assertEqual(ctx.exception.status, 403)

    def test_take_my_visits_without_visits_is_400_and_copies_nothing(self):
        self.visit([self.owner])
        before = Location.objects.count()
        self.as_user(self.editor)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {'take_my_visits': True}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'no_visits_to_take')
        self.assertEqual(Location.objects.count(), before)
