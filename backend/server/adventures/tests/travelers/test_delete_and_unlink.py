"""
Deleting a visit, a stop, a place, a collection or an account, and unlinking a place from a trip:
a shared visit only loses the person deleting it, and everyone else who travelled to a place they
can no longer reach gets their own copy first. Who added a place may delete it while it is theirs alone.
"""
from datetime import timedelta

from django.core.files.base import ContentFile
from django.db import transaction

from adventures.models import (
    Activity, Collection, CollectionMember, ContentImage, Location, Trail, Visit,
)
from adventures.services import travelers
from adventures.services.location_collections import unlink_location
from adventures.services.place_creator import creator_deletable_ids, creator_may_delete
from adventures.services.travelers import TravelerError
from adventures.services.user_stats import UserStatsService
from adventures.tests.base import make_user
from adventures.tests.factories import PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june, usernames
from users.services.account_deletion import delete_user_account


class DeleteSharedVisitTests(TravelerTestBase):
    def test_a_traveler_deleting_a_shared_visit_is_only_taken_off(self):
        for user, left in ((self.editor, ['owner']), (self.owner, ['editor'])):
            with self.subTest(user=user.username):
                visit = self.visit([self.owner, self.editor])
                self.as_user(user)
                response = self.client.delete(f'/api/visits/{visit.id}/')
                # The visit stays for the others: a 200 that says so, not a 204 that reads as deleted.
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response.json(), {'result': 'detached'})
                self.assertEqual(self.names(visit), left)

    def test_editor_for_everyone_forbidden_403(self):
        visit = self.visit([self.owner, self.editor])
        self.as_user(self.editor)
        response = self.client.delete(f'/api/visits/{visit.id}/?for_everyone=1')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(visit.travelers.count(), 2)

    def test_delete_sole_traveler_deletes(self):
        visit = self.visit([self.editor])
        self.as_user(self.editor)
        response = self.client.delete(f'/api/visits/{visit.id}/')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b'')
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())

    def test_non_traveler_editor_delete_is_403(self):
        visit = self.visit([self.owner])
        self.as_user(self.editor)
        response = self.client.delete(f'/api/visits/{visit.id}/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data['code'], 'not_a_traveler')
        self.assertEqual(self.names(visit), ['owner'])
        with self.assertRaises(TravelerError):
            travelers.remove_or_delete(visit, self.editor)
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())

    def test_owner_not_on_a_visit_others_travelled_on_gets_409_unless_for_everyone(self):
        visit = self.visit([self.editor])
        self.as_user(self.owner)
        response = self.client.delete(f'/api/visits/{visit.id}/')
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data['code'], 'visit_has_travelers')
        self.assertEqual(self.names(visit), ['editor'])
        self.assertEqual(self.client.delete(f'/api/visits/{visit.id}/?for_everyone=1').status_code, 204)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())

    def test_owner_delete_removes_a_visit_nobody_travelled_on(self):
        visit = self.visit([])
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/visits/{visit.id}/').status_code, 204)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())

    def test_detach_keeps_the_visit_activities(self):
        visit = self.visit([self.owner, self.editor])
        activity = Activity.objects.create(visit=visit, user=self.owner, name='Hike')
        self.as_user(self.editor)
        self.client.delete(f'/api/visits/{visit.id}/')
        self.assertTrue(Activity.objects.filter(pk=activity.pk).exists())

    def test_service_results(self):
        shared = self.visit([self.owner, self.editor])
        self.assertEqual(travelers.remove_or_delete(shared, self.editor), 'detached')
        self.assertEqual(travelers.remove_or_delete(shared, self.owner), 'deleted')
        again = self.visit([self.owner, self.editor])
        with self.assertRaises(TravelerError):
            travelers.remove_or_delete(again, self.editor, for_everyone=True)
        self.assertEqual(travelers.remove_or_delete(again, self.owner, for_everyone=True), 'deleted')

    def test_saving_a_location_without_its_visits_only_takes_the_editor_off(self):
        shared = self.visit([self.owner, self.editor])
        not_mine = self.visit([self.owner], '2026-06-02T00:00:00Z')
        self.as_user(self.editor)
        response = self.client.patch(f'/api/locations/{self.hut.id}/', {'visits': []}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.names(shared), ['owner'])
        self.assertEqual(self.names(not_mine), ['owner'])

    def test_account_deletion_takes_only_the_visits_nobody_else_was_on(self):
        alone = self.visit([self.editor])
        shared = self.visit([self.owner, self.editor], '2026-06-02T00:00:00Z')
        delete_user_account(self.editor)
        self.assertFalse(Visit.objects.filter(pk=alone.pk).exists())
        self.assertEqual(self.names(Visit.objects.get(pk=shared.pk)), ['owner'])


class UnlinkReleasesTravelersTests(TravelerTestBase):
    """A place that leaves the last collection a traveler can reach it through is theirs to keep, as a copy."""

    def setUp(self):
        super().setUp()
        self.shared = self.visit(
            [self.owner, self.editor], june(1), end_date=june(1) + timedelta(hours=20), timezone='Europe/Oslo',
        )

    def _copies(self, user=None):
        return Location.objects.filter(user=user or self.editor).exclude(pk=self.hut.pk)

    def _assert_released(self):
        self.assertEqual(self.names(self.shared), ['owner'])
        copy = self._copies().get()
        self.assertEqual(copy.name, 'Hut')
        self.assertEqual(copy.visits.count(), 1)
        self.assertEqual(self.names(copy.visits.get()), ['editor'])

    def _member_owned_place_both_travelled_to(self):
        place = Location.objects.create(user=self.editor, name='Mine')
        place.collections.add(self.trip)
        return place, self.visit([self.editor, self.owner], june(1), location=place)

    def test_delete_membership_releases_member_with_a_copy(self):
        self.as_user(self.owner)
        r = self.client.delete(f'/api/locations/{self.hut.id}/collections/{self.trip.id}/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.json()), {'linked', 'removed_placements'})
        self._assert_released()

    def test_patch_collections_releases_member_with_a_copy(self):
        self.as_user(self.owner)
        r = self.client.patch(f'/api/locations/{self.hut.id}/', {'collections': []}, format='json')
        self.assertEqual(r.status_code, 200, r.content)
        self._assert_released()

    def test_traveler_in_another_collection_is_kept(self):
        other = Collection.objects.create(user=self.owner, name='Other')
        other.shared_with.add(self.editor)
        self.hut.collections.add(other)
        unlink_location(self.hut, self.trip)
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])
        self.assertFalse(self._copies().exists())

    def test_traveler_who_owns_another_collection_holding_it_is_kept(self):
        self.hut.collections.add(Collection.objects.create(user=self.editor, name='Mine'))
        unlink_location(self.hut, self.trip)
        self.assertEqual(self.shared.travelers.count(), 2)
        self.assertFalse(self._copies().exists())

    def test_viewer_member_traveler_in_another_collection_is_kept(self):
        self.shared.travelers.add(self.viewer)
        other = Collection.objects.create(user=self.owner, name='Other')
        other.shared_with.add(self.viewer)
        CollectionMember.objects.filter(collection=other, user=self.viewer).update(role='viewer')
        self.hut.collections.add(other)
        unlink_location(self.hut, self.trip)
        self.assertIn(self.viewer, self.shared.travelers.all())
        self.assertFalse(self._copies(self.viewer).exists())

    def test_owner_who_travelled_is_unaffected(self):
        unlink_location(self.hut, self.trip)
        self.assertIn(self.owner, self.shared.travelers.all())
        self.assertFalse(self._copies(self.owner).exists())

    def test_member_owned_place_stays_theirs_and_the_other_traveler_is_released(self):
        place, visit = self._member_owned_place_both_travelled_to()
        unlink_location(place, self.trip)
        # the editor owns it and stays on it; the collection owner, now without access, gets a copy
        self.assertEqual(self.names(visit), ['editor'])
        self.assertEqual(Location.objects.filter(user=self.owner, name='Mine').count(), 1)
        self.assertEqual(Location.objects.filter(user=self.editor, name='Mine').count(), 1)

    def test_second_run_is_a_no_op(self):
        unlink_location(self.hut, self.trip)
        unlink_location(self.hut, self.trip)
        self.assertEqual(self._copies().count(), 1)
        self.assertEqual(travelers.release_lost_access(self.hut), 0)
        self.assertEqual(self._copies().count(), 1)

    def test_stats_and_lists_after_release(self):
        self.assertEqual(UserStatsService().get_visited_locations_count(self.editor), 1)
        unlink_location(self.hut, self.trip)
        self.assertEqual(UserStatsService().get_visited_locations_count(self.editor), 1)
        self.assertFalse(Location.objects.filter(travelers.where_ive_been_q(self.editor), pk=self.hut.pk).exists())
        self.assertTrue(
            Location.objects.filter(travelers.where_ive_been_q(self.editor), pk=self._copies().get().pk).exists()
        )

    def test_deleting_the_collection_releases_members(self):
        self.as_user(self.owner)
        r = self.client.delete(f'/api/collections/{self.trip.id}/')
        self.assertEqual(r.status_code, 204, r.content)
        self.assertTrue(Location.objects.filter(pk=self.hut.pk).exists())
        self._assert_released()

    def test_deleting_the_collection_keeps_travelers_in_another_collection(self):
        other = Collection.objects.create(user=self.owner, name='Other')
        other.shared_with.add(self.editor)
        self.hut.collections.add(other)
        self.trip.delete()
        self.assertEqual(self.shared.travelers.count(), 2)
        self.assertFalse(self._copies().exists())

    def test_collection_owner_who_travelled_to_member_place_gets_a_copy_on_delete(self):
        _, visit = self._member_owned_place_both_travelled_to()
        self.trip.delete()
        self.assertEqual(self.names(visit), ['editor'])
        self.assertEqual(Location.objects.filter(user=self.owner, name='Mine').count(), 1)

    def test_removing_a_member_copies_exactly_once(self):
        self.as_user(self.owner)
        r = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(r.status_code, 204, r.content)
        self.assertEqual(self._copies().count(), 1)
        # unlinking afterwards finds nobody left to release
        unlink_location(self.hut, self.trip)
        self.assertEqual(self._copies().count(), 1)


class PlaceDeleteReleaseTests(TravelerTestBase):
    """
    Deleting a place, or the account that owns it, never takes other people's visits with it: everyone
    else who travelled there gets their own copy first, as when the place leaves its trips. Deleting the
    account first leaves each trip it was a member of a copy of the place, as leaving does (Q35).

    Ulf is a member of Vera's trip and links his own Cabin to it; Wendy, also on the trip, logs a visit there.
    """

    def setUp(self):
        super().setUp()
        self.vera = make_user('vera')
        self.ulf = make_user('ulf')
        self.wendy = make_user('wendy')
        self.vtrip = Collection.objects.create(user=self.vera, name='Vera trip')
        self.vtrip.shared_with.add(self.ulf, self.wendy)
        self.cabin = Location.objects.create(user=self.ulf, name='Cabin', is_public=False)
        self.cabin.collections.add(self.vtrip)
        self.visit([self.wendy], '2026-06-01T00:00:00Z', location=self.cabin, notes='Sauna')
        self.visit([self.ulf, self.wendy], '2026-07-01T00:00:00Z', location=self.cabin)
        self.visit([self.ulf], '2026-08-01T00:00:00Z', location=self.cabin)

    def _delete_preview(self):
        return self.client.get(f'/api/locations/{self.cabin.id}/delete-preview/')

    def _assert_wendy_kept_her_visits(self):
        copy = Location.objects.get(user=self.wendy, name='Cabin')
        visits = list(copy.visits.order_by('start_date'))
        self.assertEqual([v.notes for v in visits], ['Sauna', None])
        for visit in visits:
            self.assertEqual(list(visit.travelers.all()), [self.wendy])
        self.assertFalse(Location.objects.filter(user=self.vera).exists())

    def test_deleting_the_place_gives_the_other_travelers_their_copy(self):
        self.as_user(self.ulf)
        response = self.client.delete(f'/api/locations/{self.cabin.id}/')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(Location.objects.filter(pk=self.cabin.pk).exists())
        self._assert_wendy_kept_her_visits()

    def test_deleting_the_account_leaves_the_trip_a_copy_with_the_other_travelers_visits(self):
        # Q35: as when Ulf leaves, Vera's trip keeps its copy of his Cabin, and Wendy's visits move to it.
        delete_user_account(self.ulf)
        self.assertFalse(Location.objects.filter(pk=self.cabin.pk).exists())
        copy = Location.objects.get(user=self.vera, name='Cabin', collections=self.vtrip)
        visits = list(copy.visits.order_by('start_date'))
        self.assertEqual([v.notes for v in visits], ['Sauna', None])
        for visit in visits:
            self.assertEqual(list(visit.travelers.all()), [self.wendy])
        self.assertFalse(Location.objects.filter(user=self.wendy).exists())

    def test_a_place_in_no_collection_still_releases_its_travelers(self):
        self.cabin.collections.clear()
        self.as_user(self.ulf)
        self.assertEqual(self.client.delete(f'/api/locations/{self.cabin.id}/').status_code, 204)
        self._assert_wendy_kept_her_visits()

    def test_the_account_deletion_preview_says_the_trip_keeps_a_copy(self):
        # Q35: Wendy stays on Vera's copy of the Cabin, so nobody gets their own copy.
        self.as_user(self.ulf)
        body = self.client.get('/api/account/deletion-preview/').json()
        self.assertEqual(body['people_released'], [])
        self.assertEqual((body['places_copied'], body['collection_copies']), (0, 1))

    def test_the_account_deletion_preview_names_who_still_gets_a_copy(self):
        # A visit of Wendy's that another trip marked stays with the Cabin, so she still gets her own copy.
        other = Collection.objects.create(user=self.ulf, name='Ulf trip')
        other.shared_with.add(self.wendy)
        self.cabin.collections.add(other)
        self.visit([self.wendy], '2026-09-01T00:00:00Z', location=self.cabin, collection=other)
        self.as_user(self.ulf)
        body = self.client.get('/api/account/deletion-preview/').json()
        self.assertEqual(usernames(body['people_released']), ['wendy'])
        self.assertEqual((body['places_copied'], body['collection_copies']), (1, 1))
        delete_user_account(self.ulf)
        [copy] = Location.objects.filter(user=self.wendy)
        self.assertEqual([v.start_date.month for v in copy.visits.all()], [9])

    def test_delete_preview(self):
        before = (Location.objects.count(), Visit.objects.count())
        self.as_user(self.ulf)
        response = self._delete_preview()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        body = response.json()
        self.assertEqual(usernames(body['people_released']), ['wendy'])
        self.assertEqual(
            {k: v for k, v in body.items() if k != 'people_released'},
            {'includes_you': False, 'visits_deleted': 1, 'others_uploads': 0, 'removed_placements': 0},
        )
        self.assertEqual((Location.objects.count(), Visit.objects.count()), before)

    def test_delete_preview_is_for_the_owner(self):
        for user, status in ((self.wendy, 403), (self.stranger, 404), (None, 401)):
            with self.subTest(user=user and user.username):
                if user:
                    self.as_user(user)
                else:
                    self.as_anonymous()
                self.assertEqual(self._delete_preview().status_code, status)

    def test_the_account_deletion_preview_never_names_people_from_a_trip_they_left(self):
        # Ulf leaves Vera's trip; his Cabin stays in it. Nora joins later and logs a visit there.
        nora = make_user('nora')
        self.as_user(self.ulf)
        self.assertEqual(
            self.client.post(f'/api/collections/{self.vtrip.id}/leave/', {'keep_copies': True}, format='json')
            .status_code, 204,
        )
        self.vtrip.shared_with.add(nora)
        self.visit([nora], '2026-09-01T00:00:00Z', location=self.cabin)
        body = self.client.get('/api/account/deletion-preview/').json()
        # Wendy and Nora would still get their copies, counted, but Ulf shares no trip with them now.
        self.assertEqual(body['people_released'], [])
        self.assertEqual(body['places_copied'], 1)
        self.assertNotIn('nora', str(body))
        self.assertNotIn('wendy', str(body))


class CreatorMayDeleteTests(TempMedia, TravelerTestBase):
    """
    Who added a place to someone else's trip may delete it only while it is theirs alone
    (``creator_may_delete``): each thing that makes it someone else's too refuses, and the API agrees.
    """

    def setUp(self):
        super().setUp()
        self.place = Location.objects.create(user=self.owner, created_by=self.editor, name='Added', is_public=False)
        self.place.collections.add(self.trip)
        self.added_visit = self.visit([self.editor], location=self.place)
        # Their own photo and file change nothing.
        self.photo(self.editor, self.place, 'mine.png')
        self.attachment(self.editor, self.added_visit, 'mine', b'x')

    def _refused(self):
        self.assertFalse(creator_may_delete(self.place, self.editor))
        self.assertEqual(creator_deletable_ids([self.place], self.editor), set())
        self.as_user(self.editor)
        body = self.client.get(f'/api/locations/{self.place.id}/')
        if body.status_code == 200:
            self.assertIs(body.json()['can_delete'], False)
        self.assertIn(self.client.delete(f'/api/locations/{self.place.id}/').status_code, (403, 404))
        self.assertTrue(Location.objects.filter(pk=self.place.pk).exists())

    def _their_activity(self):
        """An activity the creator adds through the API, as the app does."""
        self.as_user(self.editor)
        response = self.client.post('/api/activities/', {'name': 'Run', 'visit': str(self.added_visit.id)}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return Activity.objects.get(pk=response.data['id'])

    def test_theirs_alone_may_go(self):
        self.assertTrue(creator_may_delete(self.place, self.editor))
        self.as_user(self.editor)
        self.assertIs(self.client.get(f'/api/locations/{self.place.id}/').json()['can_delete'], True)
        before = Location.objects.exclude(pk=self.place.pk).count()
        self.assertEqual(self.client.delete(f'/api/locations/{self.place.id}/').status_code, 204)
        # Deleting it is their choice: they get no copy of it back, and nobody else does either.
        self.assertFalse(Location.objects.filter(pk=self.place.pk).exists())
        self.assertFalse(Location.objects.filter(user=self.editor).exists())
        self.assertEqual(Location.objects.count(), before)

    def test_their_own_activity_changes_nothing(self):
        self._their_activity()
        self.assertTrue(creator_may_delete(self.place, self.editor))

    def test_someone_who_did_not_add_it(self):
        self.assertFalse(creator_may_delete(self.place, self.viewer))
        self.assertFalse(creator_may_delete(self.place, self.owner))  # owning it is not adding it

    def test_anything_that_makes_it_someone_elses_too_refuses(self):
        def other_collection():
            other = Collection.objects.create(user=self.owner, name='Other')
            other.shared_with.add(self.editor)
            self.place.collections.add(other)

        def image(user, target):
            ContentImage.objects.create(user=user, image=ContentFile(PNG, name='o.png'), content_object=target)

        cases = {
            'someone elses photo on the place': lambda: image(self.viewer, self.place),
            'someone elses photo on a visit': lambda: image(self.owner, self.added_visit),
            'someone elses attachment on the place': lambda: self.attachment(self.owner, self.place, 'o', b'x'),
            'someone elses attachment on a visit': lambda: self.attachment(self.owner, self.added_visit, 'o', b'x'),
            'someone elses activity': lambda: Activity.objects.create(user=self.owner, visit=self.added_visit, name='Run'),
            'someone elses photo on their own activity': lambda: image(self.owner, self._their_activity()),
            'any trail, even their own': lambda: Trail.objects.create(
                user=self.editor, location=self.place, name='Loop', link='https://example.com/loop'),
            'another traveler': lambda: self.added_visit.travelers.add(self.viewer),
            'demoted to viewer': lambda: CollectionMember.objects.filter(
                collection=self.trip, user=self.editor).update(role='viewer'),
            'removed from the trip': lambda: self.trip.shared_with.remove(self.editor),
            'in a second collection': other_collection,
        }
        for name, make_it_shared in cases.items():
            with self.subTest(name):
                # Each case is undone before the next one.
                savepoint = transaction.savepoint()
                try:
                    make_it_shared()
                    self._refused()
                finally:
                    transaction.savepoint_rollback(savepoint)

    def test_their_delete_preview_releases_nobody(self):
        self.as_user(self.editor)
        before = (Location.objects.count(), Visit.objects.count())
        response = self.client.get(f'/api/locations/{self.place.id}/delete-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(body['people_released'], [])
        self.assertIs(body['includes_you'], False)
        self.assertEqual(body['visits_deleted'], 0)
        self.assertEqual((Location.objects.count(), Visit.objects.count()), before)

    def test_delete_preview_refused_like_the_delete(self):
        self.added_visit.travelers.add(self.viewer)
        for user in (self.editor, self.viewer):
            self.as_user(user)
            self.assertEqual(self.client.get(f'/api/locations/{self.place.id}/delete-preview/').status_code, 403)



class BulkUnlinkTravelersTests(TravelerTestBase):
    """Unlinking several places at once: the preview sums them, the unlink does what it said."""

    def setUp(self):
        super().setUp()
        self.lake = Location.objects.create(user=self.owner, name='Lake')
        self.lake.collections.add(self.trip)
        self.visit([self.owner, self.editor], june(1))
        self.visit([self.owner, self.editor, self.viewer], june(2), location=self.lake)
        self.url = f'/api/collections/{self.trip.id}/locations/unlink/'
        self.ids = [str(self.hut.id), str(self.lake.id)]
        self.as_user(self.owner)

    def test_preview_sums_people_and_visits_across_the_places(self):
        body = self.client.post(self.url, {'location_ids': self.ids, 'preview': True}, format='json').json()
        self.assertEqual(usernames(body['travelers_losing_access']), ['editor', 'viewer'])
        self.assertEqual(body['places'], 2)
        self.assertEqual(body['removed_placements'], 1)

    def test_unlinking_gives_the_previewed_people_their_copies(self):
        response = self.client.post(self.url, {'location_ids': self.ids}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        copies = Location.objects.filter(name__in=['Hut', 'Lake']).exclude(user=self.owner)
        self.assertEqual(sorted((c.name, c.user.username) for c in copies), [
            ('Hut', 'editor'), ('Lake', 'editor'), ('Lake', 'viewer'),
        ])
        self.assertEqual(self.trip.locations.count(), 0)
