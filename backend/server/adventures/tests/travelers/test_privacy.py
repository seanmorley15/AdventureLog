"""
Who travelled is never told to people outside the trip: guest links and the public see no travelers
and no names, a former member no longer learns who is on the trip, public profiles and stats show only
what is public, and an unknown uuid is refused exactly like someone who may not be named.
"""
import uuid

from adventures.models import Collection, CollectionActivity, CollectionGuestLink, Location, Notification, Visit
from adventures.services import travelers
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TravelerTestBase, june, usernames


class GuestLinkTests(TravelerTestBase):
    """An editor guest link can add places and visits to its collection; it has no account to name, and learns no names."""

    def setUp(self):
        super().setUp()
        self.link = CollectionGuestLink.objects.create(collection=self.trip, role='editor', label='Grandma')
        self.viewer_link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Aunt')
        self.as_anonymous()

    def _create_place(self, token, **body):
        return self.client.post(
            '/api/locations/', {'name': 'Bakery', 'collections': [str(self.trip.id)], **body}, format='json',
            HTTP_X_GUEST_TOKEN=token,
        )

    def _create_visit(self, token):
        return self.client.post(
            '/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-06-01T00:00:00Z'}, format='json',
            HTTP_X_GUEST_TOKEN=token,
        )

    def test_editor_link_creates_a_place_in_the_collection_with_the_owners_category(self):
        response = self._create_place(self.link.token, category={'name': 'Food'})
        self.assertEqual(response.status_code, 201, response.content)
        place = Location.objects.get(pk=response.data['id'])
        self.assertEqual(place.user_id, self.owner.pk)
        self.assertIsNone(place.created_by_id)
        self.assertEqual(list(place.collections.all()), [self.trip])
        self.assertEqual(place.category.user_id, self.owner.pk)

    def test_editor_link_cannot_create_a_place_outside_its_collection(self):
        response = self.client.post(
            '/api/locations/', {'name': 'Bakery', 'category': {'name': 'food'}}, format='json',
            HTTP_X_GUEST_TOKEN=self.link.token,
        )
        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(Location.objects.filter(name='Bakery').exists())

    def test_editor_link_creates_a_visit_for_the_owner_and_tells_them(self):
        response = self._create_visit(self.link.token)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.names(Visit.objects.get(pk=response.data['id'])), ['owner'])
        notes = Notification.objects.filter(user=self.owner)
        self.assertEqual([(n.actor_name, n.data['visit_id']) for n in notes], [('Grandma', response.data['id'])])

    def test_viewer_link_is_refused(self):
        self.assertIn(self._create_place(self.viewer_link.token).status_code, (401, 403))
        self.assertIn(self._create_visit(self.viewer_link.token).status_code, (401, 403))
        self.assertFalse(Location.objects.filter(name='Bakery').exists())
        self.assertFalse(Visit.objects.exists())

    def test_travelers_added_activity_holds_counts_not_names(self):
        visit = self.visit([self.owner])
        self.stop.logged_visit = visit
        self.stop.save()
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/',
            {'user_uuids': [str(self.editor.uuid), str(self.viewer.uuid)]}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        event = CollectionActivity.objects.get(verb=CollectionActivity.Verb.TRAVELERS_ADDED)
        self.assertEqual(event.data, {'people': 2, 'visits': 1, 'locations': 1})
        # What an editor guest link reads.
        self.as_anonymous()
        feed = self.client.get(f'/api/collections/{self.trip.id}/activity/', HTTP_X_GUEST_TOKEN=self.link.token)
        self.assertEqual(feed.status_code, 200, feed.content)
        self.assertNotIn('editor', str(feed.content))
        self.assertNotIn('viewer', str(feed.content))

    def test_legacy_rows_with_usernames_are_read_without_them(self):
        CollectionActivity.objects.create(
            collection=self.trip, verb=CollectionActivity.Verb.TRAVELERS_ADDED, actor_user=self.owner,
            actor_name='owner', data={'usernames': ['editor', 'viewer'], 'visits': 2, 'locations': 1},
        )
        feed = self.client.get(f'/api/collections/{self.trip.id}/activity/', HTTP_X_GUEST_TOKEN=self.link.token)
        self.assertEqual(feed.status_code, 200, feed.content)
        event = next(e for e in feed.json() if e['verb'] == 'travelers_added')
        self.assertEqual(event['data'], {'visits': 2, 'locations': 1, 'people': 2})

    def test_travelers_and_candidates_hidden_from_guest_links_and_the_public(self):
        self.visit([self.owner])
        self.hut.is_public = True
        self.hut.save()
        url = f'/api/locations/{self.hut.id}/'
        public = self.client.get(url)
        self.assertEqual(public.status_code, 200)
        self.assertNotIn('travelers', public.data['visits'][0])
        guest = self.client.get(url, HTTP_X_GUEST_TOKEN=self.viewer_link.token)
        self.assertEqual(guest.status_code, 200)
        self.assertNotIn('travelers', guest.data['visits'][0])
        self.assertEqual(self.client.get(f'{url}traveler-candidates/', HTTP_X_GUEST_TOKEN=self.viewer_link.token).status_code, 404)
        # A stranger who is signed in sees none either.
        self.as_user(self.stranger)
        self.assertNotIn('travelers', self.client.get(url).data['visits'][0])
        # A member does.
        self.as_user(self.viewer)
        self.assertEqual(usernames(self.client.get(url).data['visits'][0]['travelers']), ['owner'])


class FormerMemberTests(TravelerTestBase):
    """
    A place owner who leaves a trip holding their place no longer learns who is on that trip: not as
    candidates, not as travelers. The place leaves the trip, which keeps its own copy (Q33 final).

    Olga links her Cabin to Xavier's trip (with Mia), and also has her own trip with Fred. Then she leaves.
    """

    def setUp(self):
        super().setUp()
        self.olga = make_user('olga')
        self.mia = make_user('mia')
        self.fred = make_user('fred')
        self.xavier = make_user('xavier')
        self.xtrip = Collection.objects.create(user=self.xavier, name='Xavier trip', visibility='public')
        self.xtrip.shared_with.add(self.olga, self.mia)
        self.mine = Collection.objects.create(user=self.olga, name='Olga trip')
        self.mine.shared_with.add(self.fred)
        self.cabin = Location.objects.create(user=self.olga, name='Cabin', is_public=False)
        self.cabin.collections.add(self.xtrip, self.mine)
        self.cabin_visit = self.visit([self.olga, self.mia], location=self.cabin)
        self.as_user(self.olga)
        response = self.client.post(f'/api/collections/{self.xtrip.id}/leave/', {'keep_copies': True}, format='json')
        self.assertEqual(response.status_code, 204, response.content)
        # The Cabin leaves Xavier's trip, which keeps a copy; the visit she shared with Mia split.
        self.assertFalse(self.cabin.collections.filter(pk=self.xtrip.pk).exists())
        self.assertTrue(Location.objects.filter(user=self.xavier, name='Cabin', collections=self.xtrip).exists())
        self.own_visit = self.cabin.visits.get()

    def test_candidates_are_only_her_own_trips_people(self):
        response = self.client.get(f'/api/locations/{self.cabin.id}/traveler-candidates/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(usernames(response.data), ['fred', 'olga'])
        self.assertEqual(
            sorted(travelers.candidates(self.cabin, self.olga).values_list('username', flat=True)), ['fred', 'olga']
        )

    def test_naming_a_former_trip_mate_is_refused(self):
        response = self.client.patch(
            f'/api/visits/{self.own_visit.id}/', {'traveler_uuids': [str(self.olga.uuid), str(self.xavier.uuid)]},
            format='json',
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data['code'], 'traveler_not_allowed')

    def test_former_trip_mates_are_not_on_her_visits(self):
        body = self.client.get(f'/api/locations/{self.cabin.id}/').json()
        self.assertEqual([v['id'] for v in body['visits']], [str(self.own_visit.id)])
        self.assertEqual(usernames(body['visits'][0]['travelers']), ['olga'])
        self.assertNotIn('mia', str(body))
        # Mia's half of the visit went with Xavier's copy, out of Olga's reach.
        self.assertEqual(self.names(self.cabin_visit), ['mia'])
        self.assertEqual(self.client.get(f'/api/visits/{self.cabin_visit.id}/').status_code, 404)


class FormerMemberStillLinkedTests(TravelerTestBase):
    """
    A place owner who is no longer a member of a trip that still holds their place: the state migration
    0107's job clears, and a race can leave for a moment. She learns nobody's name through the unlink
    preview; the trip's owner does.
    """

    def test_unlink_preview_does_not_name_the_trips_people(self):
        olga, mia, xavier = make_user('olga'), make_user('mia'), make_user('xavier')
        xtrip = Collection.objects.create(user=xavier, name='Xavier trip', visibility='public')
        xtrip.shared_with.add(olga, mia)
        cabin = Location.objects.create(user=olga, name='Cabin', is_public=False)
        cabin.collections.add(xtrip)
        self.visit([olga, mia], location=cabin)
        # Built directly: she is gone, and the Cabin is still linked.
        xtrip.shared_with.remove(olga)

        self.as_user(olga)
        url = f'/api/locations/{cabin.id}/collections/{xtrip.id}/unlink-preview/'
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['people_released'], [])
        self.assertIs(response.data['includes_you'], False)
        self.assertNotIn('mia', str(response.content))
        # Xavier, who owns the trip, is told.
        self.as_user(xavier)
        self.assertEqual(usernames(self.client.get(url).data['people_released']), ['mia'])


class PublicProfileTests(TravelerTestBase):
    def test_a_profiles_locations_show_the_profile_owners_visited_status(self):
        self.owner.public_profile = True
        self.owner.profile_visibility = 'public'
        self.owner.save()
        # A public place in the trip that the editor travelled to and the owner did not.
        self.hut.is_public = True
        self.hut.save()
        self.visit([self.editor], '2026-01-01T00:00:00Z')
        self.as_user(self.editor)
        detail = self.client.get(f'/api/users/{self.owner.username}/').json()
        paged = self.client.get(f'/api/users/{self.owner.username}/locations/').json()
        for rows in (detail['locations'], paged['results']):
            self.assertIs(next(row for row in rows if row['name'] == 'Hut')['is_visited'], False)

    def test_a_place_travelled_to_is_not_on_the_travelers_public_profile(self):
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)
        self.visit([self.owner, self.editor], june(1))
        self.as_user(self.stranger)
        body = self.client.get(f'/api/users/{self.editor.username}/locations/')
        self.assertEqual(body.status_code, 200)
        self.assertEqual(body.json()['results'], [])

    def test_visited_never_exceeds_the_listed_places(self):
        public = Location.objects.create(user=self.editor, name='Public cafe', is_public=True)
        private = Location.objects.create(user=self.editor, name='Private flat', is_public=False)
        for place in (public, private, self.hut):
            self.visit([self.editor], june(1), location=place)
        self.as_user(self.stranger)
        body = self.client.get(f'/api/users/{self.editor.username}/stats/').json()
        self.assertEqual((body['location_count'], body['visited_location_count']), (1, 1))
        self.as_user(self.editor)
        mine = self.client.get(f'/api/users/{self.editor.username}/stats/').json()
        self.assertEqual(mine['visited_location_count'], 3)
        self.assertLessEqual(mine['visited_location_count'], mine['location_count'])

    def test_a_public_place_not_yet_visited_is_listed_but_not_visited(self):
        Location.objects.create(user=self.editor, name='Someday', is_public=True)
        hidden = Location.objects.create(user=self.editor, name='Hidden', is_public=False)
        self.visit([self.editor], june(1), location=hidden)
        self.as_user(self.stranger)
        body = self.client.get(f'/api/users/{self.editor.username}/stats/').json()
        self.assertEqual((body['location_count'], body['visited_location_count']), (1, 0))


class UnknownPeopleTests(TravelerTestBase):
    """An unknown uuid is refused exactly like someone who may not be named, so it tells nothing about who exists."""

    def setUp(self):
        super().setUp()
        self.named = self.visit([self.owner])
        self.as_user(self.editor)

    def _both(self, send):
        unknown = send(str(uuid.uuid4()))
        stranger = send(str(self.stranger.uuid))
        for response in (unknown, stranger):
            self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(unknown.json(), stranger.json())
        self.assertEqual(unknown.json()['code'], 'traveler_not_allowed')

    def test_visits(self):
        self._both(lambda who: self.client.post(
            '/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-06-02T00:00:00Z', 'traveler_uuids': [who]},
            format='json',
        ))
        self._both(lambda who: self.client.patch(
            f'/api/visits/{self.named.id}/', {'traveler_uuids': [str(self.owner.uuid), who]}, format='json'
        ))

    def test_log_visit(self):
        self._both(lambda who: self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {'traveler_uuids': [who]},
            format='json',
        ))

    def test_add_travelers(self):
        self._both(lambda who: self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [who]}, format='json'
        ))
        self._both(lambda who: self.client.get(
            f'/api/collections/{self.trip.id}/add-travelers-preview/?user_uuids={who}'
        ))
