"""
Marking visited answers with what the planner shows next, so it does not read the trip again: the
location's ``trip_visit`` (the server's count of who went on the trip) and, when the mark put the
location on the plan, the stop it placed. The wrap-up review marks a list of stops in one request,
and each person put on them is told once.
"""
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.test import override_settings

from adventures.models import Collection, Location, Notification, Visit
from adventures.services.day_plan import get_day_by_index, place_object
from adventures.tests.travelers.helpers import TravelerTestBase
from jobs.testing import run_pending_jobs


class _MarkHelpers(TravelerTestBase):
    def _place(self, name, day, trip=None):
        """A location of the trip (``self.trip``) with a stop on day ``day`` (an index; 0 is Ideas)."""
        trip = trip or self.trip
        place = Location.objects.create(user=self.owner, name=name, is_public=False)
        place.collections.add(trip)
        stop, _ = place_object(
            trip, ContentType.objects.get_for_model(Location), place.id,
            day=get_day_by_index(trip, day) if day else None,
        )
        return place, stop

    def _add_visit(self, user, location, **extra):
        self.as_user(user)
        return self.client.post('/api/visits/', {
            'location': str(location.id), 'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z',
            **extra,
        }, format='json')


class MarkResponseTests(_MarkHelpers):
    def test_marking_a_stop_answers_with_the_trip_visit(self):
        self.as_user(self.editor)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['trip_visit'], {
            'you': True, 'others': [], 'dates': ['2026-06-01'], 'visit_ids': [response.data['visit']['id']],
        })

    def test_marking_a_day_answers_with_the_trip_visit_of_each_location(self):
        pier, _ = self._place('Pier', 1)
        self.as_user(self.editor)
        day = get_day_by_index(self.trip, 1)

        response = self.client.post(
            f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/',
            {'traveler_uuids': [str(self.editor.uuid), str(self.viewer.uuid)]}, format='json',
        )

        self.assertEqual(response.status_code, 200, response.data)
        states = response.data['trip_visits']
        self.assertEqual(set(states), {str(self.hut.id), str(pier.id)})
        self.assertTrue(states[str(pier.id)]['you'])
        self.assertEqual([p['uuid'] for p in states[str(pier.id)]['others']], [str(self.viewer.uuid)])

    def test_logging_a_day_activity_answers_with_the_trip_visit(self):
        from adventures.models import Activity

        run = Activity.objects.create(user=self.owner, day=get_day_by_index(self.trip, 1), name='Ridge run')
        self.as_user(self.editor)

        response = self.client.post(f'/api/activities/{run.id}/log-visit/', {}, format='json')

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['trip_visit']['visit_ids'], [response.data['visit']['id']])

    def test_joining_answers_with_the_trip_visit(self):
        self.as_user(self.editor)
        marked = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )
        self.as_user(self.viewer)

        response = self.client.post(f'/api/visits/{marked.data["visit"]["id"]}/join/', {}, format='json')

        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['trip_visit']['you'])
        self.assertEqual([p['uuid'] for p in response.data['trip_visit']['others']], [str(self.editor.uuid)])

    def test_a_visit_marked_from_the_trip_answers_with_the_trip_visit_and_the_stop_it_placed(self):
        cabin = Location.objects.create(user=self.owner, name='Cabin', is_public=False)
        cabin.collections.add(self.trip)

        response = self._add_visit(self.editor, cabin, collection=str(self.trip.id), place_on_day=True)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['trip_visit']['visit_ids'], [response.data['id']])
        self.assertTrue(response.data['trip_visit']['you'])
        placed = response.data['placed_item']
        self.assertEqual((placed['object_id'], placed['day_index']), (str(cabin.id), 2))
        self.assertEqual(placed['logged_visit'], response.data['id'])

    def test_a_visit_that_places_nothing_answers_without_a_stop(self):
        response = self._add_visit(self.editor, self.hut, collection=str(self.trip.id))
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data['placed_item'])
        self.assertTrue(response.data['trip_visit']['you'])

        response = self._add_visit(self.owner, self.hut)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(response.data['placed_item'])
        self.assertIsNone(response.data['trip_visit'])


@override_settings(SMTP_CONFIGURED=True, FRONTEND_URL='https://trips.example.com')
class MarkStopsTests(_MarkHelpers):
    """``POST itinerary-items/log-visits/``: the wrap-up review's Mark visited, for many stops at once."""

    def _mark_stops(self, user, stops, people=None):
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/log-visits/',
            {'items': [str(stop.id) for stop in stops],
             **({'traveler_uuids': [str(p.uuid) for p in people]} if people else {})},
            format='json',
        )

    def test_each_stop_is_marked_on_its_day_and_each_person_is_told_once(self):
        pier, pier_stop = self._place('Pier', 2)
        cabin, cabin_stop = self._place('Cabin', 3)

        response = self._mark_stops(self.editor, [self.stop, pier_stop, cabin_stop], [self.editor, self.viewer])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            [(row['item'], row['result']) for row in response.data['results']],
            [(str(stop.id), 'marked') for stop in (self.stop, pier_stop, cabin_stop)],
        )
        for place, day in ((self.hut, 1), (pier, 2), (cabin, 3)):
            visit = Visit.objects.get(location=place)
            self.assertEqual((visit.start_date.date().day, visit.collection_id), (day, self.trip.id))
            self.assertEqual(self.names(visit), ['editor', 'viewer'])
            self.assertTrue(response.data['trip_visits'][str(place.id)]['you'])
        self.assertEqual(len(response.data['items']), 3)
        self.assertEqual(len(response.data['visits']), 3)
        # One notification and one e-mail for the three, as Log day sends.
        note = Notification.objects.get(user=self.viewer)
        self.assertEqual(note.data['count'], 3)
        run_pending_jobs()
        self.assertEqual([m.to for m in mail.outbox], [['viewer@example.com']])

    def test_each_stop_reports_its_own_result(self):
        _, pier_stop = self._place('Pier', 2)
        _, idea = self._place('Shed', 0)
        elsewhere = Collection.objects.create(user=self.owner, name='Elsewhere', type='trip')
        self.hut.collections.add(elsewhere)
        foreign, _ = place_object(elsewhere, ContentType.objects.get_for_model(Location), self.hut.id)
        self.as_user(self.editor)
        self.client.post(f'/api/collections/{self.trip.id}/itinerary-items/{pier_stop.id}/log-visit/', {}, format='json')

        response = self._mark_stops(self.editor, [self.stop, pier_stop, idea, foreign])

        self.assertEqual(response.status_code, 200, response.data)
        results = {row['item']: row for row in response.data['results']}
        self.assertEqual(results[str(self.stop.id)]['result'], 'marked')
        self.assertEqual(
            (results[str(pier_stop.id)]['result'], results[str(pier_stop.id)]['code']), ('skipped', 'already_logged')
        )
        self.assertEqual((results[str(idea.id)]['result'], results[str(idea.id)]['code']), ('skipped', 'no_day'))
        self.assertEqual((results[str(foreign.id)]['result'], results[str(foreign.id)]['code']), ('failed', 'not_found'))
        self.assertTrue(Visit.objects.filter(location=self.hut, collection=self.trip).exists())
        idea.refresh_from_db()
        self.assertIsNone(idea.logged_visit_id)

    def test_a_stop_that_cannot_be_marked_fails_alone(self):
        _, pier_stop = self._place('Pier', 2)

        response = self._mark_stops(self.editor, [self.stop, pier_stop], [self.editor, self.stranger])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(
            {(row['result'], row['code']) for row in response.data['results']}, {('failed', 'traveler_not_allowed')}
        )
        self.assertFalse(Visit.objects.exists())

    def test_a_viewer_cannot_mark_stops(self):
        response = self._mark_stops(self.viewer, [self.stop])
        self.assertEqual(response.status_code, 403, response.data)
        self.assertFalse(Visit.objects.exists())
