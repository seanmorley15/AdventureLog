"""
Uploads and stored files on shared visits: an upload belongs to whoever added it; a traveler's copy
takes their own uploads (``take_uploads``, the default when leaving) and nobody else's; copies share
the original's stored files instead of reading or copying their bytes, and each file stays until the
last row that uses it is deleted, whichever side goes first.
"""
from unittest import mock

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.fields.files import FieldFile

from adventures.models import Activity, CollectionGuestLink, ContentAttachment, ContentImage, Location, Visit
from adventures.services.locations.copy import copy_location
from adventures.services.user_stats import UserStatsService
from adventures.tests.factories import GPX
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june
from jobs.testing import discard_pending_jobs, run_pending_jobs
from users.services.account_deletion import delete_user_account

IMMICH_ID = '0b8e1c5e-55c1-4a5f-9a43-6f4f2d1f0a11'


def _rows(photos):
    """``(stored name, immich id)`` per photo, None for whichever it lacks."""
    return [(photo.image.name or None, photo.immich_id) for photo in photos]


def _cleanup():
    run_pending_jobs('adventures.delete_stored_file')


def _read(field):
    field.open('rb')
    try:
        return field.read()
    finally:
        field.close()


class UploadsBase(TempMedia, TravelerTestBase):
    def immich(self, user, target, **extra):
        return ContentImage.objects.create(user=user, immich_id=IMMICH_ID, source='immich', content_object=target, **extra)

    def run_on(self, user, visit, name='Ridge hike'):
        return Activity.objects.create(
            user=user, visit=visit, name=name, sport_type='Hike', distance=5400.0,
            gpx_file=ContentFile(GPX, name='ridge.gpx'),
        )

    def leave(self, **body):
        self.as_user(self.editor)
        response = self.client.post(f'/api/collections/{self.trip.id}/leave/', body, format='json')
        self.assertEqual(response.status_code, 204, response.content)

    def copy_visit(self):
        return Location.objects.get(user=self.editor, name='Hut').visits.get()


class VisitActivityOwnerTests(UploadsBase):
    """A visit activity belongs to whoever added it, not to the place's owner; the storage quota stays the owner's."""

    def setUp(self):
        super().setUp()
        self.shared = self.visit([self.owner, self.editor])

    def _upload(self, **headers):
        body = {
            'name': 'Ridge run', 'visit': str(self.shared.id),
            'gpx_file': SimpleUploadedFile('run.gpx', GPX, content_type='application/gpx+xml'),
        }
        return self.client.post('/api/activities/', body, format='multipart', **headers)

    def test_a_collaborators_upload_is_theirs(self):
        self.as_user(self.editor)
        response = self._upload()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Activity.objects.get(pk=response.data['id']).user, self.editor)
        stats = UserStatsService().build_user_stats(self.editor, self.editor, include_categories=False)
        self.assertEqual(stats['activity_count'], 1)
        owner_stats = UserStatsService().build_user_stats(self.owner, self.owner, include_categories=False)
        self.assertEqual(owner_stats['activity_count'], 0)

    def test_the_owners_upload_and_a_guest_links_upload_go_to_the_place_owner(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='editor')
        for who, headers in (('owner', {}), ('guest link', {'HTTP_X_GUEST_TOKEN': link.token})):
            with self.subTest(who):
                if headers:
                    self.as_anonymous()
                else:
                    self.as_user(self.owner)
                response = self._upload(**headers)
                self.assertEqual(response.status_code, 201, response.content)
                self.assertEqual(Activity.objects.get(pk=response.data['id']).user, self.owner)

    def test_the_quota_is_still_the_place_owners(self):
        self.as_user(self.editor)
        with mock.patch('adventures.views.activities.ensure_media_storage_available') as check:
            self.assertEqual(self._upload().status_code, 201)
        self.assertEqual(check.call_args.args[0], self.owner)


class TakeUploadsTests(UploadsBase):
    """
    Leaving a trip with copies takes your own uploads with you (``take_uploads``, the default): what
    you added to the visits you leave is only in your copy afterwards. Other people's uploads are never
    touched, stored files are shared and refcounted, and an owner's removal never takes them.
    """

    def setUp(self):
        super().setUp()
        self.shared = self.visit([self.owner, self.editor], june(1))
        self.mine = self.photo(self.editor, self.shared, 'mine.png')
        self.theirs = self.photo(self.owner, self.shared, 'theirs.png')
        self.my_note = self.attachment(self.editor, self.shared, 'permit', b'permit')
        self.my_run = Activity.objects.create(
            user=self.editor, visit=self.shared, name='My run', gpx_file=ContentFile(GPX, name='run.gpx')
        )
        self.my_run_photo = self.photo(self.editor, self.my_run, 'summit.png')
        self.their_run = Activity.objects.create(user=self.owner, visit=self.shared, name='Their run')
        discard_pending_jobs()

    def _names(self):
        return [self.mine.image.name, self.my_note.file.name, self.my_run.gpx_file.name, self.my_run_photo.image.name]

    def test_leaving_moves_my_uploads_into_the_copy(self):
        self.leave()
        visit = self.copy_visit()
        self.assertEqual([p.image.name for p in visit.images.all()], [self.mine.image.name])
        self.assertEqual([a.name for a in visit.attachments.all()], ['permit'])
        [run] = visit.activities.all()
        self.assertEqual((run.name, run.gpx_file.name), ('My run', self.my_run.gpx_file.name))
        self.assertEqual([p.image.name for p in run.images.all()], [self.my_run_photo.image.name])

        # Gone from the original; the owner's stay as they were.
        self.assertEqual([p.pk for p in self.shared.images.all()], [self.theirs.pk])
        self.assertFalse(self.shared.attachments.exists())
        self.assertEqual([a.pk for a in self.shared.activities.all()], [self.their_run.pk])
        self.assertFalse(ContentImage.objects.filter(pk=self.my_run_photo.pk).exists())
        # The copy still uses each stored file, so none is removed.
        _cleanup()
        for name in self._names():
            self.assertTrue(default_storage.exists(name), name)

    def test_owner_removal_never_takes_uploads(self):
        self.as_user(self.owner)
        response = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertEqual({p.pk for p in self.shared.images.all()}, {self.mine.pk, self.theirs.pk})
        self.assertTrue(self.shared.activities.filter(pk=self.my_run.pk).exists())
        self.assertEqual(self.copy_visit().images.count(), 1)

    def test_an_activity_with_someone_elses_photo_stays(self):
        cheer = self.photo(self.owner, self.my_run, 'cheer.png')
        self.leave()
        self.assertTrue(Activity.objects.filter(pk=self.my_run.pk).exists())
        self.assertTrue(ContentImage.objects.filter(pk=cheer.pk).exists())
        self.assertTrue(ContentImage.objects.filter(pk=self.my_run_photo.pk).exists())
        self.assertEqual([a.name for a in self.copy_visit().activities.all()], ['My run'])
        self.assertFalse(ContentImage.objects.filter(pk=self.mine.pk).exists())

    def test_a_file_another_row_uses_survives_the_copy_going(self):
        # Another of the editor's places shows the same stored file (a duplicate shares it).
        elsewhere = Location.objects.create(user=self.editor, name='Elsewhere')
        ContentImage.objects.create(user=self.editor, image=self.mine.image.name, content_object=elsewhere)
        self.leave()
        Location.objects.get(user=self.editor, name='Hut').delete()
        _cleanup()
        self.assertTrue(default_storage.exists(self.mine.image.name))
        self.assertFalse(default_storage.exists(self.my_note.file.name))

    def test_preview_counts_my_uploads_on_visits_that_stay(self):
        alone = self.visit([self.editor], june(2))
        self.photo(self.editor, alone, 'alone.png')  # goes with the visit's copy either way: not counted
        self.as_user(self.editor)
        response = self.client.get(f'/api/collections/{self.trip.id}/leave-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        # The photo, the file, the run and its photo.
        self.assertEqual(response.json(), {'locations': 1, 'others_uploads': 0, 'my_uploads': 4})

        self.as_user(self.owner)
        removal = self.client.get(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/removal-preview/')
        self.assertNotIn('my_uploads', removal.json())


class LeaveCopiesUploadsTests(UploadsBase):
    """What the leaver added to their visits comes with their copy; nobody else's does."""

    def test_sole_traveler_uploads_are_copied_and_original_deleted(self):
        alone = self.visit([self.editor], june(1))
        photo = self.photo(self.editor, alone)
        attachment = self.attachment(self.editor, alone)
        activity = self.run_on(self.editor, alone)
        self.photo(self.editor, activity, name='summit.png')
        owners_run = self.run_on(self.owner, alone, name="Owner's run")
        originals = {'photo': photo.image.name, 'attachment': attachment.file.name, 'gpx': activity.gpx_file.name}
        photo_bytes = _read(photo.image)

        self.leave()
        self.assertFalse(Visit.objects.filter(pk=alone.pk).exists())
        # Intended: a visit nobody travelled on any more goes, with what others added to it
        # (the dry run counts those as ``others_uploads`` so the dialog can warn).
        self.assertFalse(Activity.objects.filter(pk=owners_run.pk).exists())
        visit = self.copy_visit()

        [new_photo] = visit.images.all()
        self.assertEqual(new_photo.user, self.editor)
        # The copy shares the stored file: the original's delete leaves it for the copy.
        self.assertEqual(new_photo.image.name, originals['photo'])
        self.assertEqual(_read(new_photo.image), photo_bytes)

        [new_attachment] = visit.attachments.all()
        self.assertEqual((new_attachment.user, new_attachment.name), (self.editor, 'permit'))
        self.assertEqual(new_attachment.file.name, originals['attachment'])
        self.assertEqual(_read(new_attachment.file), b'permit 42')

        [new_activity] = visit.activities.all()
        self.assertEqual(
            (new_activity.user, new_activity.name, new_activity.sport_type, new_activity.distance),
            (self.editor, 'Ridge hike', 'Hike', 5400.0),
        )
        self.assertEqual((new_activity.day_id, new_activity.collection_id, new_activity.trail_id), (None, None, None))
        self.assertIsNone(new_activity.promoted_activity_id)
        self.assertEqual(new_activity.gpx_file.name, originals['gpx'])
        self.assertEqual(_read(new_activity.gpx_file), GPX)
        self.assertEqual([p.user for p in new_activity.images.all()], [self.editor])

    def test_without_take_uploads_the_copy_gets_only_mine_and_the_original_keeps_all(self):
        shared = self.visit([self.owner, self.editor], june(1))
        mine = self.photo(self.editor, shared, name='mine.png')
        theirs = self.photo(self.owner, shared, name='theirs.png')
        my_note = self.attachment(self.editor, shared, name='mine')
        their_note = self.attachment(self.owner, shared, name='theirs')
        my_run = self.run_on(self.editor, shared, name='My run')
        their_run = self.run_on(self.owner, shared, name='Their run')

        self.leave(take_uploads=False)
        visit = self.copy_visit()
        self.assertEqual([p.user for p in visit.images.all()], [self.editor])
        self.assertEqual([a.name for a in visit.attachments.all()], ['mine'])
        self.assertEqual([a.name for a in visit.activities.all()], ['My run'])

        # Without take_uploads the original visit keeps everything, the leaver's uploads included.
        self.assertEqual({p.pk for p in shared.images.all()}, {mine.pk, theirs.pk})
        self.assertEqual({a.pk for a in shared.attachments.all()}, {my_note.pk, their_note.pk})
        self.assertEqual({a.pk for a in shared.activities.all()}, {my_run.pk, their_run.pk})
        my_run.refresh_from_db()
        self.assertEqual((my_run.visit_id, _read(my_run.gpx_file)), (shared.pk, GPX))

    def test_leaving_without_copies_copies_and_takes_nothing(self):
        shared = self.visit([self.owner, self.editor], june(1))
        self.photo(self.editor, shared)
        self.attachment(self.editor, shared)
        self.run_on(self.editor, shared)
        before = (ContentImage.objects.count(), ContentAttachment.objects.count(), Activity.objects.count())

        self.leave(keep_copies=False, take_uploads=True)
        self.assertFalse(Location.objects.filter(user=self.editor).exists())
        self.assertEqual(
            (ContentImage.objects.count(), ContentAttachment.objects.count(), Activity.objects.count()), before
        )

    def test_duplicate_take_my_visits_copies_uploads(self):
        shared = self.visit([self.owner, self.editor], june(1))
        self.photo(self.editor, shared, name='mine.png')
        self.photo(self.owner, shared, name='theirs.png')
        self.run_on(self.editor, shared, name='My run')

        self.as_user(self.editor)
        response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {'take_my_visits': True}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        visit = self.copy_visit()
        self.assertEqual([p.user for p in visit.images.all()], [self.editor])
        self.assertEqual([a.name for a in visit.activities.all()], ['My run'])
        self.assertEqual(shared.images.count(), 2)

    def test_owner_removal_carries_a_missing_attachment_file_over(self):
        alone = self.visit([self.editor], june(1))
        attachment = self.attachment(self.editor, alone)
        attachment.file.storage.delete(attachment.file.name)

        self.as_user(self.owner)
        response = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(self.trip.shared_with.filter(pk=self.editor.pk).exists())
        # Nothing is read: the copy points at the same missing file, as the original did.
        self.assertEqual(list(self.copy_visit().attachments.values_list('file', flat=True)), [attachment.file.name])

    def test_leave_carries_missing_photos_and_tracks_over(self):
        hut_photo = self.photo(self.owner, self.hut, name='hut.png')
        alone = self.visit([self.editor], june(1))
        visit_photo = self.photo(self.editor, alone)
        run = self.run_on(self.editor, alone)
        kept = self.attachment(self.editor, alone)
        missing = {field.name for field in (hut_photo.image, visit_photo.image, run.gpx_file)}
        for field in (hut_photo.image, visit_photo.image, run.gpx_file):
            field.storage.delete(field.name)

        self.leave()
        # Nothing is read or checked: each copy points at the same (missing) file as the original.
        copy = Location.objects.get(user=self.editor, name='Hut')
        visit = copy.visits.get()
        [new_run] = visit.activities.all()
        self.assertEqual((new_run.name, new_run.distance), ('Ridge hike', 5400.0))
        self.assertEqual(
            {copy.images.get().image.name, visit.images.get().image.name, new_run.gpx_file.name}, missing
        )
        self.assertEqual([a.name for a in visit.attachments.all()], [kept.name])


class TravelerCopiesShareFilesTests(UploadsBase):
    """Every way a traveler is given their own copy shares the files, and none of them reads one."""

    def setUp(self):
        super().setUp()
        self.hut_photo = self.photo(self.owner, self.hut, name='hut.png')
        self.immich(self.owner, self.hut)  # resolves through the owner's Immich: not for anyone else
        self.alone = self.visit([self.editor], june(1))
        self.alone_photo = self.photo(self.editor, self.alone)
        self.immich(self.editor, self.alone)  # the editor's own: kept
        self.permit = self.attachment(self.editor, self.alone)
        self.hike = Activity.objects.create(
            user=self.editor, visit=self.alone, name='Ridge hike', sport_type='Hike',
            gpx_file=ContentFile(GPX, name='ridge.gpx'),
        )
        self.hike_photo = self.photo(self.editor, self.hike, name='summit.png')
        self.stored = {
            'hut': self.hut_photo.image.name,
            'photo': self.alone_photo.image.name,
            'attachment': self.permit.file.name,
            'gpx': self.hike.gpx_file.name,
            'run_photo': self.hike_photo.image.name,
        }
        discard_pending_jobs()

    def _release(self, act):
        with mock.patch.object(FieldFile, 'open', side_effect=AssertionError('a copy must not read a file')):
            act()

    def _copy(self):
        return Location.objects.get(user=self.editor, name='Hut')

    def _assert_copy_shares_files(self):
        copy = self._copy()
        self.assertEqual([p.image.name for p in copy.images.all()], [self.stored['hut']])
        visit = copy.visits.get()
        self.assertEqual(
            sorted(_rows(visit.images.all()), key=str), sorted([(self.stored['photo'], None), (None, IMMICH_ID)], key=str)
        )
        [attachment] = visit.attachments.all()
        self.assertEqual(
            (attachment.file.name, attachment.name, attachment.user), (self.stored['attachment'], 'permit', self.editor)
        )
        [run] = visit.activities.all()
        self.assertEqual((run.gpx_file.name, run.user), (self.stored['gpx'], self.editor))
        self.assertEqual([p.image.name for p in run.images.all()], [self.stored['run_photo']])
        _cleanup()
        for name in self.stored.values():
            self.assertTrue(default_storage.exists(name), name)
        return copy

    def _assert_refcounted(self, copy):
        """The original going keeps the copy's files; the copy going last removes them."""
        Location.objects.filter(pk=self.hut.pk).delete()
        _cleanup()
        for name in self.stored.values():
            self.assertTrue(default_storage.exists(name), name)
        copy.delete()
        _cleanup()
        for name in self.stored.values():
            self.assertFalse(default_storage.exists(name), name)

    def test_leave_with_copies(self):
        self.as_user(self.editor)
        self._release(lambda: self.assertEqual(
            self.client.post(f'/api/collections/{self.trip.id}/leave/', {}, format='json').status_code, 204
        ))
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())
        self._assert_refcounted(self._assert_copy_shares_files())

    def test_deleting_the_copy_keeps_the_originals_file(self):
        self.as_user(self.editor)
        self._release(lambda: self.client.post(f'/api/collections/{self.trip.id}/leave/', {}, format='json'))
        self._copy().delete()
        _cleanup()
        self.assertTrue(default_storage.exists(self.stored['hut']))
        self.hut.delete()
        _cleanup()
        self.assertFalse(default_storage.exists(self.stored['hut']))

    def test_owner_removes_member(self):
        self.as_user(self.owner)
        self._release(lambda: self.assertEqual(
            self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/').status_code, 204
        ))
        self._assert_refcounted(self._assert_copy_shares_files())

    def test_unlink(self):
        self.as_user(self.owner)
        self._release(lambda: self.assertEqual(
            self.client.delete(f'/api/locations/{self.hut.id}/collections/{self.trip.id}/').status_code, 200
        ))
        self._assert_refcounted(self._assert_copy_shares_files())

    def test_collection_delete(self):
        self.as_user(self.owner)
        self._release(lambda: self.assertEqual(self.client.delete(f'/api/collections/{self.trip.id}/').status_code, 204))
        self._assert_refcounted(self._assert_copy_shares_files())

    def test_account_deletion(self):
        self._release(lambda: delete_user_account(self.owner))
        self.assertFalse(Location.objects.filter(pk=self.hut.pk).exists())
        copy = self._assert_copy_shares_files()
        copy.delete()
        _cleanup()
        for name in self.stored.values():
            self.assertFalse(default_storage.exists(name), name)

    def test_going_private(self):
        self.as_user(self.editor)
        self._release(lambda: self.assertEqual(
            self.client.patch('/api/account/', {'profile_visibility': 'private'}, format='json').status_code, 200
        ))
        self._assert_refcounted(self._assert_copy_shares_files())

    def test_duplicate_taking_my_visits(self):
        self.as_user(self.editor)
        self._release(lambda: self.assertEqual(self.client.post(
            f'/api/locations/{self.hut.id}/duplicate/', {'take_my_visits': True}, format='json'
        ).status_code, 201))
        self._assert_refcounted(self._assert_copy_shares_files())


class CopyPhotosTests(UploadsBase):
    """A copy for someone else leaves out what only the original owner's Immich can show, and still gets a cover."""

    def test_someone_elses_copy_drops_immich_photos_and_shares_stored_ones(self):
        hut_photo = self.photo(self.owner, self.hut, name='hut.png')
        self.immich(self.owner, self.hut)
        self.hut.is_public = True
        self.hut.save()
        for user, expected in (
            (self.stranger, [(hut_photo.image.name, None)]),
            (self.owner, [(hut_photo.image.name, None), (None, IMMICH_ID)]),  # my own copy keeps everything
        ):
            with self.subTest(user=user.username):
                self.as_user(user)
                response = self.client.post(f'/api/locations/{self.hut.id}/duplicate/', {}, format='json')
                self.assertEqual(response.status_code, 201, response.content)
                copy = Location.objects.get(pk=response.json()['id'])
                self.assertEqual(sorted(_rows(copy.images.all()), key=str), sorted(expected, key=str))
                self.assertEqual({p.user for p in copy.images.all()}, {user})

    def test_the_first_photo_copied_becomes_the_cover_when_the_immich_cover_is_left_out(self):
        self.immich(self.owner, self.hut, is_primary=True)
        names = {self.photo(self.owner, self.hut, name=n).image.name for n in ('a.png', 'b.png')}
        copy = copy_location(self.hut, self.editor)
        covers = [p.image.name for p in copy.images.filter(is_primary=True)]
        # Photos have no order of their own; one of the copied ones, and only one, is the cover.
        self.assertEqual(len(covers), 1)
        self.assertIn(covers[0], names)
        self.assertEqual(copy.images.count(), 2)

    def test_a_copied_cover_stays_the_only_cover(self):
        self.photo(self.owner, self.hut, name='a.png')
        cover = self.photo(self.owner, self.hut, name='b.png')
        ContentImage.objects.filter(pk=cover.pk).update(is_primary=True)
        copy = copy_location(self.hut, self.editor)
        self.assertEqual([p.image.name for p in copy.images.filter(is_primary=True)], [cover.image.name])

    def test_no_cover_is_made_up_when_the_original_had_none(self):
        self.photo(self.owner, self.hut, name='a.png')
        self.assertFalse(copy_location(self.hut, self.editor).images.filter(is_primary=True).exists())

    def test_the_owner_keeps_their_immich_cover(self):
        self.immich(self.owner, self.hut, is_primary=True)
        self.photo(self.owner, self.hut, name='a.png')
        copy = copy_location(self.hut, self.owner)
        self.assertEqual([p.immich_id for p in copy.images.filter(is_primary=True)], [IMMICH_ID])
