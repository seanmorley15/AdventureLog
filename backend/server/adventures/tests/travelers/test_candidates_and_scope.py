"""
Who can be named, and who is shown, is relative to the person asking: the location's owner, plus
the people they share a collection holding the location with. A trip they are not on stays hidden,
and "I was there too" (join) and Log visit reach only visits of trips you are on.
"""
from datetime import date

from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, CollectionItineraryItem, Location, Notification, Visit
from adventures.services import travelers
from adventures.services.day_plan import convert_collection, get_day_by_index, place_object
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TravelerTestBase, usernames, utc


class TravelerScopeTests(TravelerTestBase):
    """Alice (owner) has Hut in two trips: Lofoten with editor and viewer, Offsite with Carol and Dan."""

    def setUp(self):
        super().setUp()
        self.carol = make_user('carol')
        self.dan = make_user('dan')
        self.offsite = Collection.objects.create(user=self.owner, name='Offsite')
        self.offsite.shared_with.add(self.carol, self.dan)
        self.hut.collections.add(self.offsite)

    def _candidates(self, user, query=''):
        self.as_user(user)
        response = self.client.get(f'/api/locations/{self.hut.id}/traveler-candidates/{query}')
        self.assertEqual(response.status_code, 200, response.data)
        return usernames(response.data)

    def test_candidates_are_people_the_requester_shares_a_trip_with(self):
        self.assertEqual(self._candidates(self.editor), ['editor', 'owner', 'viewer'])
        self.assertEqual(self._candidates(self.viewer), ['editor', 'owner', 'viewer'])
        self.assertEqual(self._candidates(self.carol), ['carol', 'dan', 'owner'])
        # The location owner sees every candidate.
        self.assertEqual(self._candidates(self.owner), ['carol', 'dan', 'editor', 'owner', 'viewer'])
        response = self.client.get(f'/api/locations/{self.hut.id}/traveler-candidates/')
        self.assertEqual(set(response.data[0]), {'uuid', 'username', 'first_name', 'last_name', 'profile_pic'})
        self.as_user(self.stranger)
        self.assertEqual(self.client.get(f'/api/locations/{self.hut.id}/traveler-candidates/').status_code, 404)

    def test_candidates_scoped_to_one_trip(self):
        self.assertEqual(
            self._candidates(self.owner, f'?collection={self.offsite.id}'), ['carol', 'dan', 'owner']
        )
        self.assertEqual(self._candidates(self.editor, f'?collection={self.trip.id}'), ['editor', 'owner', 'viewer'])
        # A trip they are not on, or one that does not hold the location, is not found.
        self.as_user(self.editor)
        url = f'/api/locations/{self.hut.id}/traveler-candidates/'
        self.assertEqual(self.client.get(f'{url}?collection={self.offsite.id}').status_code, 404)
        elsewhere = Collection.objects.create(user=self.editor, name='Mine')
        self.assertEqual(self.client.get(f'{url}?collection={elsewhere.id}').status_code, 404)
        self.assertEqual(self.client.get(f'{url}?collection=nope').status_code, 400)

    def test_service_candidates(self):
        def names(**kwargs):
            return sorted(travelers.candidates(self.hut, **kwargs).values_list('username', flat=True))

        self.assertEqual(names(requester=self.editor), ['editor', 'owner', 'viewer'])
        self.assertEqual(names(requester=self.owner), ['carol', 'dan', 'editor', 'owner', 'viewer'])
        self.assertEqual(names(requester=self.stranger), ['owner'])
        self.assertEqual(names(collection=self.offsite), ['carol', 'dan', 'owner'])

    def test_naming_someone_from_another_trip_is_refused(self):
        visit = self.visit([self.owner])
        self.as_user(self.editor)
        response = self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(self.owner.uuid), str(self.carol.uuid)]},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'traveler_not_allowed')
        self.assertEqual(list(visit.travelers.all()), [self.owner])
        self.assertFalse(Notification.objects.filter(user=self.carol).exists())
        response = self.client.post(
            '/api/visits/',
            {'location': str(self.hut.id), 'start_date': '2026-06-02T00:00:00Z', 'traveler_uuids': [str(self.carol.uuid)]},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.data)

    def test_log_visit_names_only_people_on_that_trip(self):
        self.as_user(self.owner)
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'
        response = self.client.post(url, {'traveler_uuids': [str(self.carol.uuid)]}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())
        response = self.client.post(url, {'traveler_uuids': [str(self.editor.uuid)]}, format='json')
        self.assertEqual(response.status_code, 201, response.data)

    def test_travelers_from_another_trip_are_hidden(self):
        self.visit([self.owner, self.carol])
        for user, shown in ((self.editor, ['owner']), (self.carol, ['carol', 'owner']), (self.owner, ['carol', 'owner'])):
            with self.subTest(user=user.username):
                self.as_user(user)
                visit = self.client.get(f'/api/locations/{self.hut.id}/').data['visits'][0]
                self.assertEqual(usernames(visit['travelers']), shown)

    def test_a_hidden_traveler_is_kept_when_an_editor_replaces_the_list(self):
        visit = self.visit([self.owner, self.carol])
        self.as_user(self.editor)
        # Only the location owner takes someone else off, so the editor keeps the owner and adds themself.
        response = self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)]},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(usernames(response.data['travelers']), ['editor', 'owner'])
        self.assertEqual(self.names(visit), ['carol', 'editor', 'owner'])

    def test_hidden_travelers_still_get_their_credit(self):
        self.visit([self.owner, self.carol])
        self.assertTrue(Location.objects.annotate(v=travelers.visited_by(self.carol)).get(pk=self.hut.pk).v)
        self.as_user(self.carol)
        self.assertTrue(self.client.get(f'/api/locations/{self.hut.id}/').data['is_visited'])

    def test_join_is_for_people_who_reach_the_location(self):
        visit = self.visit([self.owner])
        self.as_user(self.carol)
        # A visit of Lofoten (on its dates) is not Carol's to join; one marked from Offsite is.
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/join/').status_code, 404)
        item, _ = place_object(self.offsite, ContentType.objects.get_for_model(Location), self.hut.pk)
        CollectionItineraryItem.objects.filter(pk=item.pk).update(logged_visit=visit)
        Visit.objects.filter(pk=visit.pk).update(collection=self.offsite)
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/join/').status_code, 200)


class JoinScopeTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        # The owner's 2019 solo visit; the hut was added to the trip later.
        self.solo = self.visit([self.owner], utc(2019, 8, 1))

    def test_a_member_cannot_join_the_owners_old_visit(self):
        for member in (self.editor, self.viewer):
            with self.subTest(member=member.username):
                self.as_user(member)
                self.assertEqual(self.client.post(f'/api/visits/{self.solo.id}/join/').status_code, 404)
        self.assertEqual(self.names(self.solo), ['owner'])

    def test_a_viewer_still_joins_a_visit_of_the_trip(self):
        trip_visit = self.visit([self.owner], utc(2026, 6, 2))
        self.as_user(self.viewer)
        self.assertEqual(self.client.post(f'/api/visits/{trip_visit.id}/join/').status_code, 200)

    def test_log_visit_on_an_undated_trip_never_reuses_it(self):
        undated = Collection.objects.create(user=self.owner, name='Someday', type='trip')
        convert_collection(undated)
        undated.shared_with.add(self.editor)
        self.hut.collections.add(undated)
        stop, _ = place_object(undated, ContentType.objects.get_for_model(Location), self.hut.id)
        self.as_user(self.editor)
        response = self.client.post(
            f'/api/collections/{undated.id}/itinerary-items/{stop.id}/log-visit/', {'date': '2019-08-01'},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertNotEqual(response.data['visit']['id'], str(self.solo.id))
        self.assertEqual(self.names(self.solo), ['owner'])

    def test_the_owner_logging_still_links_their_own_visit(self):
        dated = Collection.objects.create(
            user=self.owner, name='Return', type='trip', start_date=date(2019, 8, 1), end_date=date(2019, 8, 2),
        )
        convert_collection(dated)
        self.hut.collections.add(dated)
        stop, _ = place_object(
            dated, ContentType.objects.get_for_model(Location), self.hut.id, day=get_day_by_index(dated, 1)
        )
        self.as_user(self.owner)
        response = self.client.post(f'/api/collections/{dated.id}/itinerary-items/{stop.id}/log-visit/', {}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['visit']['id'], str(self.solo.id))
