"""
Leaving a trip, being removed from it, going private, or taking your visits with a duplicate: you keep
your history as your own copy of each place you no longer reach (the same rule as unlinking a place),
and once you are back in the trip you can merge a copy into the original.
"""
from datetime import timedelta
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from djmoney.money import Money

from adventures.models import (
    Activity, Collection, CollectionActivity, CollectionMember, ContentImage, Location, Notification, Visit,
)
from adventures.services import traveler_previews, travelers
from adventures.services.locations import copy as copy_module
from adventures.services.user_stats import UserStatsService
from adventures.tests.factories import GPX, PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june
from core.geo import make_point
from jobs.testing import run_pending_jobs
from worldtravel.models import Country, Region, VisitedRegion


def _count(user):
    return UserStatsService().get_visited_locations_count(user)


class LeaveKeepsHistoryTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        country = Country.objects.create(name='Norway', country_code='NO', coordinates=make_point(8, 61))
        self.region = Region.objects.create(id='NO-18', name='Nordland', country=country)
        self.hut.region = self.region
        self.hut.save()
        self.shared = self.visit(
            [self.owner, self.editor], june(1), end_date=june(1) + timedelta(hours=20),
            timezone='Europe/Oslo', notes='Windy night',
        )
        travelers.mark_regions_for_travelers(self.hut)

    def _leave(self, user=None, **body):
        self.as_user(user or self.editor)
        return self.client.post(f'/api/collections/{self.trip.id}/leave/', body, format='json')

    def _copies(self, user=None):
        return Location.objects.filter(user=user or self.editor).exclude(pk=self.hut.pk)

    def _assert_copy_of_hut(self, visits=1):
        copies = self._copies()
        self.assertEqual(copies.count(), 1)
        copy = copies.get()
        self.assertEqual(copy.name, 'Hut')
        self.assertFalse(copy.is_public)
        self.assertEqual(list(copy.collections.all()), [])
        self.assertEqual(copy.visits.count(), visits)
        for visit in copy.visits.all():
            self.assertEqual(self.names(visit), ['editor'])
        return copy

    def test_leave_with_copies(self):
        response = self._leave()
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(self.trip.shared_with.filter(pk=self.editor.pk).exists())

        copy = self._assert_copy_of_hut()
        visit = copy.visits.get()
        self.assertEqual(
            (visit.start_date, visit.end_date, visit.timezone, visit.notes),
            (self.shared.start_date, self.shared.end_date, 'Europe/Oslo', 'Windy night'),
        )
        self.assertEqual(copy.region_id, self.region.id)
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertEqual(_count(self.editor), 1)
        self.assertEqual(_count(self.owner), 1)
        # Their copy's visit still explains the region after the re-sync.
        run_pending_jobs()
        self.assertTrue(VisitedRegion.objects.filter(user=self.editor, region=self.region).exists())

    def test_leave_without_copies_detaches(self):
        response = self._leave(keep_copies=False)
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        self.assertFalse(self._copies().exists())
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertEqual(_count(self.editor), 0)
        # Q6: the region only their visit marked goes with it; the owner's stays.
        run_pending_jobs()
        self.assertFalse(VisitedRegion.objects.filter(user=self.editor, region=self.region).exists())
        self.assertTrue(VisitedRegion.objects.filter(user=self.owner, region=self.region).exists())

    def test_leave_with_no_body_at_all_keeps_copies(self):
        self.as_user(self.editor)
        response = self.client.post(f'/api/collections/{self.trip.id}/leave/')
        self.assertEqual(response.status_code, 204, response.content)
        self._assert_copy_of_hut()

    def test_owner_removal_always_copies(self):
        self.as_user(self.owner)
        response = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        self._assert_copy_of_hut()
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertEqual(_count(self.editor), 1)
        self.assertTrue(CollectionActivity.objects.filter(
            collection=self.trip, verb=CollectionActivity.Verb.MEMBER_REMOVED,
        ).exists())

    def test_own_linked_location_stays_theirs_and_the_trip_keeps_a_copy(self):
        # Q33 final (test_leaver_owned_locations has the details): the Cabin stays the editor's and
        # leaves the trip, which keeps a copy; their shared visit splits.
        cabin = Location.objects.create(user=self.editor, name='Cabin')
        cabin.collections.add(self.trip)
        cabin_visit = self.visit([self.editor, self.owner], june(2), location=cabin)

        self.assertEqual(self._leave().status_code, 204)
        cabin.refresh_from_db()
        self.assertEqual((cabin.name, cabin.user), ('Cabin', self.editor))
        self.assertFalse(cabin.collections.filter(pk=self.trip.pk).exists())
        copy = Location.objects.get(user=self.owner, name='Cabin', collections=self.trip)
        cabin_visit.refresh_from_db()
        self.assertEqual((cabin_visit.location_id, self.names(cabin_visit)), (copy.pk, ['owner']))
        self.assertEqual(self.names(cabin.visits.get()), ['editor'])
        # Only the hut was copied for them.
        self.assertEqual(Location.objects.filter(user=self.editor).count(), 2)
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), 1)

    def test_no_access_after_leave(self):
        self.assertEqual(self._leave().status_code, 204)
        self.as_user(self.editor)
        self.assertEqual(self.client.get(f'/api/locations/{self.hut.id}/').status_code, 404)

    def test_leaver_last_traveler_visit_is_deleted_and_copied(self):
        alone = self.visit([self.editor], june(2), notes='Solo swim')
        self.assertEqual(self._leave().status_code, 204)
        self.assertFalse(Visit.objects.filter(pk=alone.pk).exists())
        self.assertEqual(self.names(self.shared), ['owner'])
        copy = self._assert_copy_of_hut(visits=2)
        self.assertEqual(sorted(v.notes for v in copy.visits.all()), ['Solo swim', 'Windy night'])
        self.assertEqual(_count(self.editor), 1)

    def test_location_in_two_collections(self):
        other = Collection.objects.create(user=self.owner, name='Nordland highlights')
        self.hut.collections.add(other)
        earlier = self.visit([self.owner, self.editor], june(1) - timedelta(days=300))

        self.assertEqual(self._leave().status_code, 204)
        # Every visit of theirs at the location moves, whichever trip it was part of.
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertEqual(self.names(earlier), ['owner'])
        self._assert_copy_of_hut(visits=2)
        self.assertEqual(set(self.hut.collections.values_list('pk', flat=True)), {self.trip.pk, other.pk})
        self.assertEqual(_count(self.editor), 1)

    def test_failed_copy_rolls_back_the_whole_leave(self):
        lake = Location.objects.create(user=self.owner, name='Lake')
        lake.collections.add(self.trip)
        lake_visit = self.visit([self.editor], june(2), location=lake)
        real = copy_module.copy_location
        calls = []

        def flaky(*args, **kwargs):
            calls.append(1)
            if len(calls) > 1:
                raise RuntimeError('disk full')
            return real(*args, **kwargs)

        with mock.patch.object(copy_module, 'copy_location', side_effect=flaky):
            with self.assertRaises(RuntimeError):
                self._leave()
        self.assertEqual(len(calls), 2)
        self.assertTrue(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        self.assertFalse(self._copies().exists())
        self.assertIn('editor', self.names(self.shared))
        self.assertTrue(Visit.objects.filter(pk=lake_visit.pk, travelers=self.editor).exists())

    def test_owner_cannot_leave(self):
        self.assertEqual(self._leave(self.owner).status_code, 400)
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])

    def test_duplicate_take_my_visits(self):
        self.as_user(self.editor)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {'take_my_visits': True}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        copy = self._assert_copy_of_hut()
        self.assertEqual(response.json()['id'], str(copy.id))
        self.assertEqual(self.names(self.shared), ['owner'])
        # Still a member: duplicating is not leaving.
        self.assertTrue(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        self.assertEqual(_count(self.editor), 1)

    def test_duplicate_without_take_my_visits_unchanged(self):
        self.as_user(self.editor)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        copy = self._copies().get()
        self.assertEqual(copy.name, 'Copy of Hut')
        self.assertEqual(copy.visits.count(), 0)
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])

    def test_duplicate_take_my_visits_refused_for_own_location(self):
        self.as_user(self.owner)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {'take_my_visits': True}, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.data['code'], 'location_already_yours')
        self.assertEqual(Location.objects.filter(user=self.owner).count(), 1)
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])


class LeaveKeepsPlacesStillReachedTests(TravelerTestBase):
    """
    Leaving a trip only takes the places you no longer reach. Hut is in Lofoten and in a second trip,
    Weekend; the editor is a member of both, so they keep their visits there.
    """

    def setUp(self):
        super().setUp()
        self.weekend = Collection.objects.create(user=self.owner, name='Weekend')
        self.weekend.shared_with.add(self.editor)
        self.hut.collections.add(self.weekend)
        self.shared = self.visit([self.owner, self.editor], '2026-06-01T00:00:00Z')
        self.alone = self.visit([self.editor], '2026-07-01T00:00:00Z')

    def _untouched(self):
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])
        self.assertTrue(Visit.objects.filter(pk=self.alone.pk, travelers=self.editor).exists())
        self.assertFalse(Location.objects.filter(user=self.editor, name='Hut').exists())

    def test_leaving_one_trip_keeps_visits_at_a_place_another_trip_still_holds(self):
        self.as_user(self.editor)
        preview = self.client.get(f'/api/collections/{self.trip.id}/leave-preview/')
        self.assertEqual(preview.json(), {'locations': 0, 'others_uploads': 0, 'my_uploads': 0})
        response = self.client.post(f'/api/collections/{self.trip.id}/leave/', {'keep_copies': True}, format='json')
        self.assertEqual(response.status_code, 204)
        self._untouched()
        # Leaving the second trip too now takes the place.
        preview = self.client.get(f'/api/collections/{self.weekend.id}/leave-preview/')
        self.assertEqual(preview.json()['locations'], 1)
        self.client.post(f'/api/collections/{self.weekend.id}/leave/', {'keep_copies': True}, format='json')
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), 1)
        self.assertEqual(self.names(self.shared), ['owner'])

    def test_owner_removal_keeps_visits_at_a_place_another_trip_still_holds(self):
        self.as_user(self.owner)
        url = f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/'
        self.assertEqual(self.client.get(f'{url}removal-preview/').json(), {'locations': 0, 'others_uploads': 0})
        self.assertEqual(self.client.delete(url).status_code, 204)
        self._untouched()

    def test_a_place_in_a_collection_they_own_is_kept_too(self):
        self.weekend.shared_with.remove(self.editor)
        CollectionMember.objects.filter(collection=self.weekend, user=self.editor).delete()
        self.hut.collections.add(Collection.objects.create(user=self.editor, name='Mine'))
        self.assertEqual(list(travelers.member_locations(self.trip, self.editor)), [])
        self.assertEqual(travelers.release_member(self.trip, self.editor, keep_copies=True), 0)
        self._untouched()

    def test_going_private_judges_all_shared_trips_at_once(self):
        self.as_user(self.editor)
        preview = self.client.get('/api/account/privacy-preview/').json()
        self.assertEqual((preview['copies'], preview['visits_deleted']), (1, 1))
        body = self.client.patch('/api/account/', {'profile_visibility': 'private'}, format='json').json()
        self.assertEqual(body['kept_copies'], 1)
        self.assertFalse(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), 1)
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())

    def test_kept_copies_is_what_the_release_returned(self):
        self.as_user(self.editor)
        with mock.patch('users.serializers.travelers.release_member_all', return_value=7):
            body = self.client.patch('/api/account/', {'profile_visibility': 'private'}, format='json').json()
        self.assertEqual(body['kept_copies'], 7)

    def test_going_private_keeps_a_place_held_by_a_collection_they_own(self):
        self.hut.collections.add(Collection.objects.create(user=self.editor, name='Mine'))
        self.as_user(self.editor)
        preview = self.client.get('/api/account/privacy-preview/').json()
        self.assertEqual((preview['copies'], preview['visits_deleted']), (0, 0))
        body = self.client.patch('/api/account/', {'profile_visibility': 'private'}, format='json').json()
        self.assertEqual(body['kept_copies'], 0)
        self._untouched()

    def test_preview_matches_lost_access_users(self):
        # One source of rules: what leaving takes is what lost_access_users finds with the trip ignored.
        self.assertNotIn(self.editor, travelers.lost_access_users(self.hut, ignoring=[self.trip]))
        self.assertEqual(traveler_previews.leave_preview(self.trip, self.editor)['locations'], 0)
        self.assertIn(self.editor, travelers.lost_access_users(self.hut, ignoring=[self.trip, self.weekend]))
        self.assertEqual(traveler_previews.leave_preview_all([self.trip, self.weekend], self.editor)['locations'], 1)


class RejoinMergeTests(TempMedia, TravelerTestBase):
    """
    A copy made when someone loses a place remembers it (``copied_from``), and when they are back in
    its trip they can merge the copy into the original: they rejoin its visits on the same dates, their
    uploads move back, the copy goes. Nothing is lost: a copy that cannot go back whole is skipped.
    """

    def setUp(self):
        super().setUp()
        self.shared = self.visit([self.owner, self.editor], june(1), timezone='Europe/Oslo')
        self.my_photo = self.photo(self.editor, self.shared, 'mine.png')
        Activity.objects.create(user=self.editor, visit=self.shared, name='Run', gpx_file=ContentFile(GPX, name='run.gpx'))
        self.as_user(self.editor)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/leave/', {}, format='json').status_code, 204)
        self.copy = Location.objects.get(user=self.editor, name='Hut')

    def _rejoin(self):
        self.trip.shared_with.add(self.editor)

    def _url(self, name):
        return f'/api/collections/{self.trip.id}/{name}/'

    def _merge(self, copy_ids, dry_run=False, user=None):
        self.as_user(user or self.editor)
        url = self._url('merge-duplicates') + ('?dry_run=1' if dry_run else '')
        return self.client.post(url, {'copy_ids': [str(i) for i in copy_ids]}, format='json')

    def _skipped(self, reason):
        return {'merged': [], 'skipped': [{'copy_id': str(self.copy.pk), 'reason': reason}]}

    def test_the_copy_remembers_where_it_came_from(self):
        self.assertEqual(self.copy.copied_from_id, self.hut.pk)
        # A plain duplicate does not.
        self.as_user(self.owner)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIsNone(Location.objects.get(pk=response.data['id']).copied_from_id)

    def test_list_and_merge_back(self):
        self._rejoin()
        response = self.client.get(self._url('my-duplicates'))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), [{
            'copy_id': str(self.copy.pk), 'original_id': str(self.hut.pk), 'name': 'Hut',
            'my_visits': 1, 'original_visits_matching': 1, 'unmatched_visits': 0, 'hidden_visits': 0,
        }])
        notes = Notification.objects.count()

        response = self._merge([self.copy.pk])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {
            'merged': [{'copy_id': str(self.copy.pk), 'original_id': str(self.hut.pk), 'visits_joined': 1}],
            'skipped': [],
        })
        self.assertFalse(Location.objects.filter(pk=self.copy.pk).exists())
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])
        # The uploads that left with the copy are back on the original, with their files.
        self.assertEqual([p.user for p in self.shared.images.all()], [self.editor])
        [run] = self.shared.activities.all()
        self.assertEqual((run.user, run.name), (self.editor, 'Run'))
        run_pending_jobs('adventures.delete_stored_file')
        self.assertTrue(default_storage.exists(self.my_photo.image.name))
        self.assertTrue(default_storage.exists(run.gpx_file.name))
        self.assertEqual(Notification.objects.count(), notes)
        self.assertEqual(self.client.get(self._url('my-duplicates')).json(), [])

    def test_uploads_left_on_the_original_are_not_doubled(self):
        self._rejoin()
        copy_visit = self.copy.visits.get()
        # As if they had left with take_uploads off: the original still has the same rows.
        ContentImage.objects.create(user=self.editor, image=self.my_photo.image.name, content_object=self.shared)
        Activity.objects.create(
            user=self.editor, visit=self.shared, name='Run', gpx_file=copy_visit.activities.get().gpx_file.name
        )
        self.assertEqual(self._merge([self.copy.pk]).status_code, 200)
        self.assertEqual(self.shared.images.count(), 1)
        self.assertEqual(self.shared.activities.count(), 1)
        run_pending_jobs('adventures.delete_stored_file')
        self.assertTrue(default_storage.exists(self.my_photo.image.name))

    def test_dry_run_changes_nothing(self):
        self._rejoin()
        response = self._merge([self.copy.pk], dry_run=True)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['merged'][0]['visits_joined'], 1)
        self.assertTrue(Location.objects.filter(pk=self.copy.pk).exists())
        self.assertFalse(self.shared.travelers.filter(pk=self.editor.pk).exists())

    def test_a_copy_visit_with_no_match_is_never_lost(self):
        self._rejoin()
        self.visit([self.editor], june(20), location=self.copy)
        listed = self.client.get(self._url('my-duplicates')).json()
        self.assertEqual((listed[0]['my_visits'], listed[0]['unmatched_visits']), (2, 1))
        self.assertEqual(self._merge([self.copy.pk]).json(), self._skipped('unmatched_visits'))
        self.assertEqual(Location.objects.get(pk=self.copy.pk).visits.count(), 2)
        self.assertFalse(self.shared.travelers.filter(pk=self.editor.pk).exists())

    def test_a_copy_whose_original_visit_is_hidden_says_so(self):
        # The owner's visit on the copy's dates sits outside the trip's dates and the editor is not a
        # traveler on it, so it is hidden from them: not "unmatched", but never merged either.
        self.shared.delete()
        original = self.visit([self.owner], june(1), timezone='Europe/Oslo')
        self.trip.start_date, self.trip.end_date = june(10).date(), june(12).date()
        self.trip.save()
        self._rejoin()
        listed = self.client.get(self._url('my-duplicates')).json()
        self.assertEqual(
            (listed[0]['my_visits'], listed[0]['original_visits_matching'], listed[0]['unmatched_visits'],
             listed[0]['hidden_visits']),
            (1, 0, 0, 1),
        )
        self.assertEqual(self._merge([self.copy.pk]).json(), self._skipped('hidden_visits'))
        self.assertTrue(Location.objects.filter(pk=self.copy.pk).exists())
        self.assertFalse(original.travelers.filter(pk=self.editor.pk).exists())

    def test_a_copy_with_hidden_and_missing_visits_is_unmatched(self):
        self.shared.delete()
        self.visit([self.owner], june(1), timezone='Europe/Oslo')
        self.visit([self.editor], june(20), location=self.copy)
        self.trip.start_date, self.trip.end_date = june(10).date(), june(12).date()
        self.trip.save()
        self._rejoin()
        listed = self.client.get(self._url('my-duplicates')).json()
        self.assertEqual((listed[0]['unmatched_visits'], listed[0]['hidden_visits']), (1, 1))
        self.assertEqual(self._merge([self.copy.pk]).json(), self._skipped('unmatched_visits'))

    def test_only_your_own_copies(self):
        self._rejoin()
        self.assertEqual(self._merge([self.copy.pk], user=self.viewer).json(), self._skipped('not_found'))
        self.assertTrue(Location.objects.filter(pk=self.copy.pk).exists())
        self.as_user(self.viewer)
        self.assertEqual(self.client.get(self._url('my-duplicates')).json(), [])

    def test_a_former_member_is_refused(self):
        self.assertEqual(self.client.get(self._url('my-duplicates')).status_code, 404)
        self.assertEqual(self._merge([self.copy.pk]).status_code, 404)
        self.assertTrue(Location.objects.filter(pk=self.copy.pk).exists())
        self.as_anonymous()
        self.assertEqual(self.client.get(self._url('my-duplicates')).status_code, 404)

    def test_a_copy_that_would_lose_something_is_skipped(self):
        self._rejoin()
        copy_visit = self.copy.visits.get()
        copy_visit.notes = 'My own notes'
        copy_visit.save()
        self.assertEqual(self._merge([self.copy.pk]).json()['skipped'][0]['reason'], 'changed_notes')
        copy_visit.notes = ''
        copy_visit.rating = 4
        copy_visit.save()
        self.assertEqual(self._merge([self.copy.pk]).json()['skipped'][0]['reason'], 'changed_rating')
        copy_visit.rating = None
        copy_visit.cost = Money(12, 'EUR')
        copy_visit.save()
        self.assertEqual(self._merge([self.copy.pk]).json()['skipped'][0]['reason'], 'changed_cost')
        copy_visit.cost = None
        copy_visit.save()
        ContentImage.objects.create(user=self.editor, image=ContentFile(PNG, name='new.png'), content_object=self.copy)
        self.assertEqual(self._merge([self.copy.pk]).json()['skipped'][0]['reason'], 'own_files')
        ContentImage.objects.filter(object_id=self.copy.pk).delete()
        copy_visit.travelers.add(self.owner)
        self.assertEqual(self._merge([self.copy.pk]).json()['skipped'][0]['reason'], 'other_travelers')
        self.assertTrue(Location.objects.filter(pk=self.copy.pk).exists())
