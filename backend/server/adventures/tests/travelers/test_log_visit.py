"""
Log visit (a stop, a day, or a day activity) names the people who were there: exactly the list
sent, or only the person logging it; a guest link credits the place owner. A visit another trip
logged stays that trip's.
"""
from datetime import date

from django.contrib.auth.models import AnonymousUser
from django.contrib.contenttypes.models import ContentType

from adventures.models import Activity, Collection, CollectionGuestLink, Location, Notification, Visit
from adventures.services.day_plan import convert_collection, get_day_by_index, log_day, place_object
from adventures.services.day_plan.files import promote_day_activity
from adventures.tests.travelers.helpers import TravelerTestBase


class LogVisitTravelersTests(TravelerTestBase):
    def _url(self):
        return f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'

    def _log(self, user, people=None):
        self.as_user(user)
        body = {} if people is None else {'traveler_uuids': [str(u.uuid) for u in people]}
        return self.client.post(self._url(), body, format='json')

    def _travelers(self, response):
        return self.names(Visit.objects.get(pk=response.data['visit']['id']))

    def test_log_visit_credits_exactly_the_list_once_each(self):
        response = self._log(self.editor, [self.editor, self.owner, self.owner])
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._travelers(response), ['editor', 'owner'])

    def test_log_visit_list_without_the_actor_leaves_them_off(self):
        response = self._log(self.editor, [self.owner])
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._travelers(response), ['owner'])

    def test_log_visit_omitted_list_credits_only_the_actor(self):
        response = self._log(self.editor)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._travelers(response), ['editor'])

    def test_log_visit_with_an_empty_list_is_traveler_required(self):
        response = self._log(self.editor, [])
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'traveler_required')
        self.assertIn('at least one traveler', str(response.data))
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def test_a_viewer_cannot_log_a_visit(self):
        response = self._log(self.viewer, [self.viewer])
        self.assertEqual(response.status_code, 403, response.data)
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def test_logged_stop_adds_clicker(self):
        first = self._log(self.owner)
        self.assertEqual(first.status_code, 201)
        second = self._log(self.editor)
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data['visit']['id'], first.data['visit']['id'])
        self.assertEqual(self._travelers(second), ['editor', 'owner'])
        self.assertEqual(Visit.objects.filter(location=self.hut).count(), 1)

    def test_logged_stop_with_a_list_without_the_actor(self):
        first = self._log(self.owner)
        second = self._log(self.editor, [self.viewer])
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(self._travelers(second), ['owner', 'viewer'])
        # The person added is told who added them, though that person is not on the visit.
        note = Notification.objects.get(user=self.viewer)
        self.assertEqual((note.actor_user, note.data['visit_id']), (self.editor, first.data['visit']['id']))

    def test_existing_visit_on_same_dates_gains_clicker(self):
        visit = self.visit([self.owner], end_date='2026-06-01T23:59:59Z')
        response = self._log(self.editor)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['visit']['id'], str(visit.id))
        self.assertEqual(self.names(visit), ['editor', 'owner'])

    def test_an_existing_visit_on_the_same_dates_gains_the_list_without_the_actor(self):
        visit = self.visit([self.owner], end_date='2026-06-01T23:59:59Z')
        response = self._log(self.editor, [self.viewer])
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['visit']['id'], str(visit.id))
        self.assertEqual(self.names(visit), ['owner', 'viewer'])
        self.assertEqual(Visit.objects.filter(location=self.hut).count(), 1)
        self.assertTrue(Notification.objects.filter(user=self.viewer).exists())

    def test_log_day_applies_the_list_excluding_the_actor_to_each_stop(self):
        other = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        other.collections.add(self.trip)
        day = get_day_by_index(self.trip, 1)
        place_object(self.trip, ContentType.objects.get_for_model(Location), other.id, day=day)
        self.as_user(self.editor)
        url = f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/'
        empty = self.client.post(url, {'traveler_uuids': []}, format='json')
        self.assertEqual(empty.status_code, 400, empty.data)
        self.assertEqual(empty.data['code'], 'traveler_required')
        response = self.client.post(url, {'traveler_uuids': [str(self.viewer.uuid)]}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(len(response.data['visits']), 2)
        for visit in response.data['visits']:
            self.assertEqual(self.names(Visit.objects.get(pk=visit['id'])), ['viewer'])


class GuestLogVisitTests(TravelerTestBase):
    """A guest link names nobody, so the owner gets the visit; they are told who logged it."""

    def setUp(self):
        super().setUp()
        self.link = CollectionGuestLink.objects.create(collection=self.trip, role='editor', label='Grandma')
        self.as_anonymous()

    def test_guest_logging_a_stop_credits_and_tells_the_owner_once(self):
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'
        response = self.client.post(url, {}, format='json', HTTP_X_GUEST_TOKEN=self.link.token)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.names(Visit.objects.get(pk=response.data['visit']['id'])), ['owner'])
        notes = list(Notification.objects.filter(user=self.owner))
        self.assertEqual(len(notes), 1)
        self.assertEqual((notes[0].actor_name, notes[0].data['visit_id']), ('Grandma', response.data['visit']['id']))
        again = self.client.post(url, {}, format='json', HTTP_X_GUEST_TOKEN=self.link.token)
        self.assertEqual(again.status_code, 200, again.data)
        self.assertEqual(self.names(Visit.objects.get(pk=again.data['visit']['id'])), ['owner'])
        self.assertEqual(Notification.objects.filter(user=self.owner).count(), 1)

    def test_log_day_with_an_anonymous_actor_credits_the_owner(self):
        # The day endpoint itself needs an account, but the service takes whatever actor it is given.
        logged = log_day(self.trip, get_day_by_index(self.trip, 1), None, None, AnonymousUser())
        self.assertEqual(len(logged), 1)
        self.assertEqual(self.names(Visit.objects.get(location=self.hut)), ['owner'])


class PromoteTravelersTests(TravelerTestBase):
    """Logging a day activity as a visit names the people who were there, like logging the stop does."""

    def setUp(self):
        super().setUp()
        self.day = get_day_by_index(self.trip, 1)
        self.run = Activity.objects.create(user=self.owner, day=self.day, name='Ridge run')

    def _travelers(self, visit_id):
        return self.names(Visit.objects.get(pk=visit_id))

    def _promote(self, user, body=None):
        self.as_user(user)
        return self.client.post(f'/api/activities/{self.run.id}/log-visit/', body or {}, format='json')

    def test_the_person_logging_it_is_the_traveler_and_owns_the_copy(self):
        response = self._promote(self.editor)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._travelers(response.data['visit']['id']), ['editor'])
        self.run.refresh_from_db()
        self.assertEqual(self.run.promoted_activity.user, self.editor)

    def test_the_people_named_are_the_travelers(self):
        response = self._promote(self.editor, {'traveler_uuids': [str(self.owner.uuid), str(self.viewer.uuid)]})
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self._travelers(response.data['visit']['id']), ['owner', 'viewer'])

    def test_someone_outside_the_trip_is_refused(self):
        response = self._promote(self.editor, {'traveler_uuids': [str(self.stranger.uuid)]})
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'traveler_not_allowed')
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def test_log_day_gives_the_activitys_visit_the_same_travelers(self):
        self.stop.is_optional = True  # not logged by the day itself, only through its activity
        self.stop.save()
        self.as_user(self.editor)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/days/{self.day.id}/log-visit/',
            {'traveler_uuids': [str(self.viewer.uuid)]}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.run.refresh_from_db()
        self.assertEqual(self._travelers(self.run.promoted_activity.visit_id), ['viewer'])

    def test_without_an_actor_the_owner_default_stays(self):
        visit, copy, created = promote_day_activity(self.run)
        self.assertTrue(created)
        self.assertEqual(self._travelers(visit.pk), ['owner'])
        self.assertEqual(copy.user, self.owner)


class CrossTripVisitTests(TravelerTestBase):
    """A visit another trip logged stays that trip's: logging or adding travelers here never claims it."""

    def setUp(self):
        super().setUp()
        self.other = Collection.objects.create(
            user=self.owner, name='Second', type='trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3),
        )
        convert_collection(self.other)
        self.other.shared_with.add(self.editor)
        self.hut.collections.add(self.other)
        self.other_stop, _ = place_object(
            self.other, ContentType.objects.get_for_model(Location), self.hut.id, day=get_day_by_index(self.other, 1)
        )
        self.as_user(self.owner)
        first = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )
        self.assertEqual(first.status_code, 201, first.data)
        self.trip_visit = Visit.objects.get(pk=first.data['visit']['id'])

    def _log_on_the_other_trip(self):
        self.as_user(self.editor)
        return self.client.post(
            f'/api/collections/{self.other.id}/itinerary-items/{self.other_stop.id}/log-visit/', {}, format='json'
        )

    def test_logging_on_another_trip_does_not_take_this_trips_visit(self):
        response = self._log_on_the_other_trip()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotEqual(response.data['visit']['id'], str(self.trip_visit.id))
        self.assertEqual(self.names(self.trip_visit), ['owner'])
        self.assertEqual(self.names(Visit.objects.get(pk=response.data['visit']['id'])), ['editor'])

    def test_add_travelers_reaches_the_visit_only_from_the_trip_that_logged_it(self):
        self.as_user(self.owner)
        body = {'user_uuids': [str(self.editor.uuid)]}
        response = self.client.post(f'/api/collections/{self.other.id}/add-travelers/', body, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.json(), {'visits': 0, 'locations': 0})
        self.assertEqual(self.names(self.trip_visit), ['owner'])
        response = self.client.post(f'/api/collections/{self.trip.id}/add-travelers/', body, format='json')
        self.assertEqual(response.json(), {'visits': 1, 'locations': 1})
        self.assertEqual(self.names(self.trip_visit), ['editor', 'owner'])

    def test_an_unlogged_visit_on_the_dates_is_still_linked(self):
        loose = self.visit([self.owner], end_date='2026-06-01T23:59:59Z')
        Visit.objects.filter(pk=self.trip_visit.pk).update(start_date='2026-06-02T00:00:00Z')
        response = self._log_on_the_other_trip()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['visit']['id'], str(loose.id))

