"""
The GET previews that say who would get a copy, and what would go, before a place, a collection, a
membership or an account goes: they change nothing, are refused exactly as their action is, are never
cached, are rate limited, and give the numbers the real action then does.
"""
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import override_settings

from adventures.models import (
    Activity, Collection, CollectionGuestLink, ContentAttachment, ContentImage, Location, Visit,
)
from adventures.tests.factories import GPX, PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june, usernames
from users.services.account_deletion import delete_user_account


class PreviewBase(TempMedia, TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.shared = self.visit([self.owner, self.editor], june(1))

    def _alone_with_a_photo_from_the_owner(self):
        alone = self.visit([self.editor], june(2))
        ContentImage.objects.create(user=self.owner, image=ContentFile(PNG, name='x.png'), content_object=alone)
        return alone

    def _state(self):
        return (
            Location.objects.count(), Visit.objects.count(), ContentImage.objects.count(),
            sorted(t.pk for v in Visit.objects.all() for t in v.travelers.all()),
            self.hut.collections.count(), Collection.objects.count(),
        )


class UnlinkPreviewTests(PreviewBase):
    def _preview(self, user=None, location=None, collection=None):
        self.as_user(user or self.owner)
        location = location or self.hut
        return self.client.get(f'/api/locations/{location.id}/collections/{(collection or self.trip).id}/unlink-preview/')

    def test_lists_who_would_get_a_copy_and_changes_nothing(self):
        before = self._state()
        response = self._preview()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(usernames(body['people_released']), ['editor'])
        self.assertEqual(set(body['people_released'][0]), {'uuid', 'username', 'first_name', 'last_name', 'profile_pic'})
        self.assertEqual(
            {k: v for k, v in body.items() if k != 'people_released'},
            {'includes_you': False, 'visits_deleted': 0, 'others_uploads': 0, 'removed_placements': 1},
        )
        self.assertEqual(self._state(), before)

    def test_counts_visits_that_would_go_and_uploads_of_others_on_them(self):
        self._alone_with_a_photo_from_the_owner()
        body = self._preview().json()
        self.assertEqual((body['visits_deleted'], body['others_uploads']), (1, 1))

    def test_a_traveler_who_reaches_the_place_another_way_is_not_listed(self):
        other = Collection.objects.create(user=self.owner, name='Other')
        other.shared_with.add(self.editor)
        self.hut.collections.add(other)
        body = self._preview().json()
        self.assertEqual((body['people_released'], body['visits_deleted']), ([], 0))

    def test_a_members_place_on_the_owners_trip(self):
        place = Location.objects.create(user=self.editor, name='Mine')
        place.collections.add(self.trip)
        self.visit([self.editor, self.owner], june(1), location=place)
        # The collection owner who travelled there is released, and told so.
        body = self._preview(location=place).json()
        self.assertEqual(usernames(body['people_released']), ['owner'])
        self.assertTrue(body['includes_you'])
        # The place owner, unlinking it from someone else's trip, gets a preview too.
        self.assertEqual(self._preview(user=self.editor, location=place).status_code, 200)

    def test_who_may_ask(self):
        self.assertEqual(self._preview(user=self.editor).status_code, 403)
        self.assertEqual(self._preview(user=self.viewer).status_code, 403)
        self.assertEqual(self._preview(user=self.stranger).status_code, 404)
        theirs = Collection.objects.create(user=self.stranger, name='Theirs')
        self.assertEqual(self._preview(collection=theirs).status_code, 404)


class CollectionDeletePreviewTests(PreviewBase):
    def _preview(self, user=None):
        self.as_user(user or self.owner)
        return self.client.get(f'/api/collections/{self.trip.id}/deletion-preview/')

    def test_aggregates_over_its_places_and_changes_nothing(self):
        lake = Location.objects.create(user=self.owner, name='Lake')
        lake.collections.add(self.trip)
        self.visit([self.owner, self.editor, self.viewer], june(1), location=lake)
        self._alone_with_a_photo_from_the_owner()
        before = self._state()
        response = self._preview()
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(usernames(body['people_released']), ['editor', 'viewer'])
        self.assertEqual((body['places'], body['visits_deleted'], body['others_uploads']), (2, 1, 1))
        self.assertEqual(self._state(), before)
        self.assertTrue(Collection.objects.filter(pk=self.trip.pk).exists())

    def test_a_place_in_another_collection_of_theirs_releases_nobody(self):
        other = Collection.objects.create(user=self.owner, name='Other')
        other.shared_with.add(self.editor)
        self.hut.collections.add(other)
        body = self._preview().json()
        self.assertEqual((body['people_released'], body['places']), ([], 0))

    def test_only_the_owner_may_ask(self):
        # As for the real DELETE, the collection is not found for anyone but its owner.
        for user in (self.editor, self.viewer, self.stranger):
            self.assertEqual(self._preview(user=user).status_code, 404, user.username)
            self.assertEqual(self.client.delete(f'/api/collections/{self.trip.id}/').status_code, 404)
        self.assertTrue(Collection.objects.filter(pk=self.trip.pk).exists())

    def test_an_archived_collection_can_be_previewed(self):
        Collection.objects.filter(pk=self.trip.pk).update(is_archived=True)
        self.assertEqual(self._preview().status_code, 200)


class LeaveAndRemovalPreviewTests(PreviewBase):
    def _rows(self):
        return (
            ContentImage.objects.count(), ContentAttachment.objects.count(), Activity.objects.count(),
            Visit.objects.count(), Location.objects.count(), self.trip.shared_with.count(),
        )

    def _leave_preview(self):
        self.as_user(self.editor)
        response = self.client.get(f'/api/collections/{self.trip.id}/leave-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_leave_preview_counts_the_places_that_would_be_copied(self):
        lake = Location.objects.create(user=self.owner, name='Lake')
        lake.collections.add(self.trip)
        self.visit([self.editor], june(2), location=lake)
        quay = Location.objects.create(user=self.owner, name='Quay')
        quay.collections.add(self.trip)
        self.visit([self.owner], june(2), location=quay)
        before = self._rows()
        self.assertEqual(self._leave_preview(), {'locations': 2, 'others_uploads': 0, 'my_uploads': 0})
        self.assertEqual(self._rows(), before)
        self.assertEqual(self.names(self.shared), ['editor', 'owner'])
        self.assertTrue(lake.visits.filter(travelers=self.editor).exists())

    def test_leave_preview_counts_others_uploads_on_visits_that_would_go(self):
        alone = self.visit([self.editor])
        self.photo(self.editor, alone, name='mine.png')
        self.photo(self.owner, alone, name='theirs.png')
        self.attachment(self.viewer, alone, name='viewers')
        Activity.objects.create(user=self.owner, visit=alone, name="Owner's run")
        my_run = Activity.objects.create(
            user=self.editor, visit=alone, name='My run', gpx_file=ContentFile(GPX, name='ridge.gpx')
        )
        self.photo(self.owner, my_run, name='cheer.png')
        # A visit the owner was also on survives, so nothing on it counts.
        self.photo(self.owner, self.shared, name='shared.png')
        before = self._rows()
        self.assertEqual(self._leave_preview(), {'locations': 1, 'others_uploads': 4, 'my_uploads': 0})
        self.assertEqual(self._rows(), before)

    def test_member_removal_preview(self):
        self._alone_with_a_photo_from_the_owner()
        before = self._rows()
        self.as_user(self.owner)
        response = self.client.get(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/removal-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {'locations': 1, 'others_uploads': 1})
        self.assertEqual(self._rows(), before)


class AccountPreviewTests(PreviewBase):
    def test_deletion_preview_says_what_goes_and_who_gets_copies(self):
        # The owner's own place, travelled on by the editor; a shared trip the owner is a member of.
        theirs = Collection.objects.create(user=self.stranger, name='Theirs')
        theirs.shared_with.add(self.owner)
        spot = Location.objects.create(user=self.stranger, name='Spot')
        spot.collections.add(theirs)
        self.visit([self.owner], june(1), location=spot)
        self.visit([self.owner, self.stranger], june(2), location=spot)
        before = self._state()

        self.as_user(self.owner)
        response = self.client.get('/api/account/deletion-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        self.assertEqual(usernames(body['people_released']), ['editor'])
        self.assertEqual(
            {k: v for k, v in body.items() if k != 'people_released'},
            {
                'locations': 1, 'collections': 1, 'shared_collections_left': 1, 'places_copied': 1,
                'collection_copies': 0, 'visits_detached': 1, 'visits_deleted': 1, 'others_uploads': 0,
            },
        )
        self.assertEqual(self._state(), before)

    def test_needs_a_session(self):
        self.as_anonymous()
        self.assertIn(self.client.get('/api/account/deletion-preview/').status_code, (401, 403))

    def test_privacy_preview_counts_trips_left_and_copies_kept(self):
        self.as_user(self.editor)
        before = self._state()
        body = self.client.get('/api/account/privacy-preview/').json()
        self.assertEqual(
            body,
            {'left_shared_collections': 1, 'revoked_collection_invites': 0, 'copies': 1,
             'visits_deleted': 0, 'others_uploads': 0},
        )
        self.assertEqual(self._state(), before)


class SignedOutPreviewTests(PreviewBase):
    """Signed out, with or without an editor guest link, each preview is refused exactly as its action is."""

    # (name, real method, real path, preview path, status signed out, status with a guest link)
    def _pairs(self):
        trip = f'/api/collections/{self.trip.id}'
        unlink = f'/api/locations/{self.hut.id}/collections/{self.trip.id}/'
        member = f'{trip}/members/{self.editor.uuid}/'
        return [
            ('unlink', 'delete', unlink, f'{unlink}unlink-preview/', 401, 404),
            ('delete', 'delete', f'{trip}/', f'{trip}/deletion-preview/', 401, 401),
            ('leave', 'post', f'{trip}/leave/', f'{trip}/leave-preview/', 401, 401),
            ('removal', 'delete', member, f'{member}removal-preview/', 401, 401),
            ('add', 'post', f'{trip}/add-travelers/', f'{trip}/add-travelers-preview/?user_uuids={self.editor.uuid}',
             401, 401),
        ]

    def _check(self, headers, column):
        self.hut.is_public = True
        self.hut.save()
        before = (self._state(), self.trip.shared_with.count())
        self.as_anonymous()
        for name, method, real, preview, *expected in self._pairs():
            with self.subTest(name=name):
                answer = self.client.get(preview, **headers)
                self.assertEqual(answer.status_code, expected[column], answer.content)
                for key in ('people_released', 'locations', 'visits', 'others_uploads'):
                    self.assertNotIn(key, answer.json())
                body = {'user_uuids': [str(self.editor.uuid)]} if name == 'add' else None
                acted = getattr(self.client, method)(real, body, format='json', **headers)
                self.assertEqual(acted.status_code, expected[column], acted.content)
        self.assertEqual((self._state(), self.trip.shared_with.count()), before)

    def test_signed_out(self):
        self._check({}, 0)

    def test_with_an_editor_guest_link(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='editor')
        self.as_anonymous()
        self.assertEqual(self.client.get(f'/api/collections/{self.trip.id}/', HTTP_X_GUEST_TOKEN=link.token).status_code, 200)
        self._check({'HTTP_X_GUEST_TOKEN': link.token}, 1)


class PreviewCacheAndThrottleTests(PreviewBase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def _sharing_previews(self):
        trip = f'/api/collections/{self.trip.id}'
        return [
            (self.owner, f'/api/locations/{self.hut.id}/collections/{self.trip.id}/unlink-preview/'),
            (self.owner, f'{trip}/deletion-preview/'),
            (self.owner, f'{trip}/members/{self.editor.uuid}/removal-preview/'),
            (self.owner, f'{trip}/add-travelers-preview/?user_uuids={self.editor.uuid}'),
            (self.editor, f'{trip}/leave-preview/'),
        ]

    def _account_previews(self):
        return [(self.owner, '/api/account/deletion-preview/'), (self.owner, '/api/account/privacy-preview/')]

    def test_no_preview_may_be_cached(self):
        for user, url in self._sharing_previews() + self._account_previews():
            with self.subTest(url=url):
                self.as_user(user)
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, response.content)
                self.assertEqual(response['Cache-Control'], 'private, no-store')

    @override_settings(ENABLE_RATE_LIMITS=True, RATE_LIMIT_RATES={'sharing_preview': '2/minute', 'user': '1000/minute'})
    def test_each_sharing_preview_is_rate_limited(self):
        for user, url in self._sharing_previews():
            with self.subTest(url=url):
                cache.clear()
                self.as_user(user)
                self.assertEqual([self.client.get(url).status_code for _ in range(3)], [200, 200, 429])

    @override_settings(ENABLE_RATE_LIMITS=True, RATE_LIMIT_RATES={'account_preview': '2/minute'})
    def test_account_previews_are_rate_limited_and_the_account_is_not(self):
        self.as_user(self.editor)
        for path in ('/api/account/deletion-preview/', '/api/account/privacy-preview/'):
            cache.clear()
            codes = [self.client.get(path).status_code for _ in range(3)]
            self.assertEqual(codes, [200, 200, 429], path)
        cache.clear()
        self.assertEqual({self.client.get('/api/account/').status_code for _ in range(4)}, {200})

    def test_no_limit_unless_rate_limits_are_on(self):
        for user, url in self._sharing_previews() + [(self.editor, '/api/account/privacy-preview/')]:
            self.as_user(user)
            self.assertEqual({self.client.get(url).status_code for _ in range(5)}, {200}, url)


class PreviewMatchesRealOutcomeTests(PreviewBase):
    """The numbers a preview gives are what the real action then does."""

    def setUp(self):
        super().setUp()
        self.alone = self._alone_with_a_photo_from_the_owner()
        self.hut_visits = Visit.objects.filter(location=self.hut).count()
        self.images = ContentImage.objects.count()

    def _assert_matches(self, preview, copier_names):
        self.assertEqual(preview['visits_deleted'], 1)
        self.assertEqual(preview['others_uploads'], 1)
        self.assertEqual(Visit.objects.filter(location=self.hut).count(), self.hut_visits - preview['visits_deleted'])
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())
        self.assertEqual(ContentImage.objects.count(), self.images - preview['others_uploads'])
        got = sorted(Location.objects.filter(name='Hut').exclude(pk=self.hut.pk).values_list('user__username', flat=True))
        self.assertEqual(got, sorted(copier_names))
        self.assertEqual(usernames(preview['people_released']), sorted(copier_names))

    def test_unlink(self):
        self.as_user(self.owner)
        url = f'/api/locations/{self.hut.id}/collections/{self.trip.id}/'
        preview = self.client.get(url + 'unlink-preview/').json()
        self.client.delete(url)
        self._assert_matches(preview, ['editor'])

    def test_collection_delete(self):
        self.as_user(self.owner)
        url = f'/api/collections/{self.trip.id}/'
        preview = self.client.get(url + 'deletion-preview/').json()
        self.assertEqual(self.client.delete(url).status_code, 204)
        self._assert_matches(preview, ['editor'])
        self.assertEqual(preview['places'], 1)

    def _assert_leave_matches(self, preview):
        self.assertEqual({k: preview[k] for k in ('locations', 'others_uploads')}, {'locations': 1, 'others_uploads': 1})
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())
        self.assertEqual(ContentImage.objects.count(), self.images - preview['others_uploads'])
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), preview['locations'])

    def test_leave(self):
        self.as_user(self.editor)
        url = f'/api/collections/{self.trip.id}/'
        preview = self.client.get(url + 'leave-preview/').json()
        self.assertEqual(preview['my_uploads'], 0)
        self.assertEqual(self.client.post(url + 'leave/', {'keep_copies': True}, format='json').status_code, 204)
        self._assert_leave_matches(preview)

    def test_member_removal(self):
        self.as_user(self.owner)
        url = f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/'
        preview = self.client.get(url + 'removal-preview/').json()
        self.assertEqual(self.client.delete(url).status_code, 204)
        self._assert_leave_matches(preview)

    def test_add_travelers(self):
        self.as_user(self.owner)
        url = f'/api/collections/{self.trip.id}/'
        self.visit([self.owner], june(3))
        preview = self.client.get(url + f'add-travelers-preview/?user_uuids={self.viewer.uuid}').json()
        body = self.client.post(url + 'add-travelers/', {'user_uuids': [str(self.viewer.uuid)]}, format='json').json()
        self.assertEqual({'visits': preview['visits'], 'locations': preview['locations']}, body)
        self.assertEqual(Visit.objects.filter(travelers=self.viewer).count(), preview['visits'])

    def test_account_deletion(self):
        theirs = Collection.objects.create(user=self.stranger, name='Theirs')
        theirs.shared_with.add(self.owner)
        spot = Location.objects.create(user=self.stranger, name='Spot')
        spot.collections.add(theirs)
        solo = self.visit([self.owner], june(1), location=spot)
        ContentImage.objects.create(user=self.stranger, image=ContentFile(PNG, name='s.png'), content_object=solo)
        both = self.visit([self.owner, self.stranger], june(2), location=spot)

        self.as_user(self.owner)
        preview = self.client.get('/api/account/deletion-preview/').json()
        delete_user_account(self.owner)

        self.assertEqual(usernames(preview['people_released']), ['editor'])
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), preview['places_copied'])
        self.assertFalse(Visit.objects.filter(pk=solo.pk).exists())
        self.assertEqual(preview['visits_deleted'], 1)
        self.assertEqual(preview['others_uploads'], 1)
        self.assertFalse(ContentImage.objects.filter(user=self.stranger).exists())
        self.assertEqual(self.names(both), ['stranger'])
        self.assertEqual(preview['visits_detached'], 1)

    def test_account_deletion_never_lists_the_deleted_person(self):
        place = Location.objects.create(user=self.editor, name='Mine')
        place.collections.add(self.trip)
        self.visit([self.owner, self.editor], june(1), location=place)
        self.as_user(self.owner)
        preview = self.client.get('/api/account/deletion-preview/').json()
        self.assertEqual(usernames(preview['people_released']), ['editor'])
        self.assertEqual(preview['places_copied'], 1)
        delete_user_account(self.owner)
        self.assertEqual(Location.objects.filter(name='Mine').count(), 1)

    def test_going_private(self):
        self.editor.profile_visibility = 'public'
        self.editor.save()
        # The editor alone on a visit, with a photo from the owner.
        self.as_user(self.editor)
        preview = self.client.get('/api/account/privacy-preview/').json()
        body = self.client.patch('/api/account/', {'profile_visibility': 'private'}, format='json').json()
        self.assertEqual(preview['copies'], body['kept_copies'])
        self.assertEqual(preview['left_shared_collections'], body['left_shared_collections'])
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), preview['copies'])
        self.assertEqual((preview['visits_deleted'], preview['others_uploads']), (1, 1))
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())
        self.assertEqual(ContentImage.objects.count(), self.images - preview['others_uploads'])
