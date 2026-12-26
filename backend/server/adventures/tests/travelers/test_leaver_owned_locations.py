"""
Q33 final: a member who leaves (or is removed from) a trip holding a location they own keeps that
location untouched, and the trip gets its own copy owned by the trip owner. The copy takes the
original's place in the trip: this trip's stops and other people's visits move to it, a visit shared
with the leaver splits, and what other people added to visits only the leaver was on is deleted
(the leave and remove dialogs warn about it). The same move runs once for trips that already hold a
former member's location.
"""
from datetime import date, timedelta
from importlib import import_module

from django.apps import apps as django_apps
from django.contrib.contenttypes.models import ContentType
from djmoney.money import Money

from adventures.models import Activity, Collection, CollectionItineraryItem, ContentAttachment, ContentImage, Location, Trail, Visit
from adventures.services import hand_over, travelers
from adventures.services.day_plan import convert_collection, get_day_by_index, place_object
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june
from core.geo import make_point
from jobs.testing import run_pending_jobs
from worldtravel.models import Country, Region, VisitedRegion


FIX_TASK = 'adventures.fix_former_member_locations'
IMMICH_ID = '0b8e1c5e-55c1-4a5f-9a43-6f4f2d1f0a11'


class LeaverOwnedLocationTests(TempMedia, TravelerTestBase):
    """The editor's Cabin is in the owner's trip (and in the editor's own trip, Mine)."""

    def setUp(self):
        super().setUp()
        self.cabin = Location.objects.create(
            user=self.editor, name='Cabin', description='Red door', rating=4, link='https://example.com/cabin',
            location='Reine 2', tags=['sea'], coordinates=make_point(13.08, 67.93), price=Money(90, 'NOK'),
        )
        self.cabin.collections.add(self.trip)
        location_type = ContentType.objects.get_for_model(Location)
        self.cabin_stop, _ = place_object(self.trip, location_type, self.cabin.id, day=get_day_by_index(self.trip, 2))
        self.mine = Collection.objects.create(
            user=self.editor, name='Mine', type='trip', start_date=date(2026, 7, 1), end_date=date(2026, 7, 2),
        )
        convert_collection(self.mine)
        self.cabin.collections.add(self.mine)
        self.mine_stop, _ = place_object(self.mine, location_type, self.cabin.id, day=get_day_by_index(self.mine, 1))

    def _leave(self, **body):
        self.as_user(self.editor)
        response = self.client.post(f'/api/collections/{self.trip.id}/leave/', body, format='json')
        self.assertEqual(response.status_code, 204, response.content)

    def _remove(self):
        self.as_user(self.owner)
        response = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(response.status_code, 204, response.content)

    def _trip_copy(self):
        """The trip's copy of the Cabin, owned by the trip owner."""
        return Location.objects.get(user=self.owner, name='Cabin', collections=self.trip)

    def _assert_handed_over(self):
        self.cabin.refresh_from_db()
        self.assertEqual(self.cabin.user, self.editor)
        self.assertFalse(self.cabin.collections.filter(pk=self.trip.pk).exists())
        self.assertTrue(self.cabin.collections.filter(pk=self.mine.pk).exists())
        self.assertFalse(Location.objects.filter(collections=self.trip, user=self.editor).exists())
        return self._trip_copy()

    def test_leaving_member_location_copied_to_trip_owner(self):
        # Ruling P5-h: location-level files and trails others added move to the copy; the leaver's stay.
        their_file, my_file = self.attachment(self.viewer, self.cabin, 'tide'), self.attachment(self.editor, self.cabin)
        their_trail = Trail.objects.create(user=self.viewer, location=self.cabin, name='Ridge', link='https://e.com/r')
        my_trail = Trail.objects.create(user=self.editor, location=self.cabin, name='Path', link='https://e.com/p')
        # Ruling P5-m: so do location photos others added, file and Immich, still theirs and not doubled.
        # The leaver's own photo stays on the original, and the copy gets the trip owner's copy of it.
        their_photo = self.photo(self.viewer, self.cabin, name='view.png')
        their_immich = ContentImage.objects.create(
            user=self.viewer, immich_id=IMMICH_ID, source='immich', content_object=self.cabin
        )
        my_photo = self.photo(self.editor, self.cabin, name='door.png')
        Collection.objects.filter(pk=self.trip.pk).update(primary_image=my_photo)
        self._leave()
        copy = self._assert_handed_over()
        self.assertEqual(list(copy.attachments.values_list('pk', flat=True)), [their_file.pk])
        self.assertEqual(list(self.cabin.attachments.values_list('pk', flat=True)), [my_file.pk])
        self.assertEqual(list(copy.trails.values_list('pk', flat=True)), [their_trail.pk])
        self.assertEqual(list(self.cabin.trails.values_list('pk', flat=True)), [my_trail.pk])
        self.assertEqual(list(self.cabin.images.values_list('pk', flat=True)), [my_photo.pk])
        self.assertEqual(
            sorted((p.user.username, p.image.name or p.immich_id) for p in copy.images.all()),
            sorted([('viewer', their_photo.image.name), ('viewer', IMMICH_ID), ('owner', my_photo.image.name)]),
        )
        self.assertEqual(copy.images.filter(pk__in=[their_photo.pk, their_immich.pk]).count(), 2)
        # The trip's cover, the leaver's photo, becomes the copy's copy of it.
        self.trip.refresh_from_db()
        self.assertEqual((self.trip.primary_image.object_id, self.trip.primary_image.image.name),
                         (copy.pk, my_photo.image.name))
        self.assertNotEqual(copy.pk, self.cabin.pk)
        self.assertEqual(
            (copy.description, copy.rating, copy.link, copy.location, copy.tags, copy.price),
            (self.cabin.description, self.cabin.rating, self.cabin.link, self.cabin.location, self.cabin.tags,
             self.cabin.price),
        )
        self.assertEqual(copy.coordinates.coords, self.cabin.coordinates.coords)
        self.assertEqual(list(copy.collections.all()), [self.trip])

        self.as_user(self.owner)
        response = self.client.patch(f'/api/locations/{copy.id}/', {'name': 'Cabin by the sea'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)

    def test_day_plan_and_others_visits_move_to_copy(self):
        theirs = self.visit([self.viewer], june(2), location=self.cabin, collection=self.trip, notes='Fish soup')
        self._leave()
        copy = self._assert_handed_over()

        theirs.refresh_from_db()
        self.assertEqual(theirs.location_id, copy.pk)
        self.assertEqual(self.names(theirs), ['viewer'])
        self.assertEqual(theirs.notes, 'Fish soup')
        self.cabin_stop.refresh_from_db()
        self.assertEqual(self.cabin_stop.object_id, copy.pk)
        # The leaver's stop in their own trip still points at their original.
        self.mine_stop.refresh_from_db()
        self.assertEqual(self.mine_stop.object_id, self.cabin.pk)

    def test_shared_visit_split_on_leave(self):
        shared = self.visit(
            [self.editor, self.viewer], june(2), location=self.cabin, collection=self.trip,
            end_date=june(2) + timedelta(hours=3), timezone='Europe/Oslo', notes='Northern lights', rating=5,
            cost=Money(40, 'EUR'),
        )
        country = Country.objects.create(name='Norway', country_code='NO', coordinates=make_point(8, 61))
        self.region = Region.objects.create(id='NO-18', name='Nordland', country=country)
        Location.objects.filter(pk=self.cabin.pk).update(region=self.region)
        self.cabin.refresh_from_db()
        travelers.mark_regions_for_travelers(self.cabin)
        mine_photo = self.photo(self.editor, shared, name='mine.png')
        their_photo = self.photo(self.viewer, shared, name='theirs.png')
        self._leave()
        copy = self._assert_handed_over()

        shared.refresh_from_db()
        self.assertEqual(shared.location_id, copy.pk)
        self.assertEqual(self.names(shared), ['viewer'])
        self.assertEqual(list(shared.images.values_list('pk', flat=True)), [their_photo.pk])

        own = self.cabin.visits.get()
        self.assertEqual(self.names(own), ['editor'])
        self.assertEqual(
            (own.start_date, own.end_date, own.timezone, own.notes, own.rating, own.cost),
            (shared.start_date, shared.end_date, 'Europe/Oslo', 'Northern lights', 5, Money(40, 'EUR')),
        )
        photo = own.images.get()
        self.assertEqual((photo.user, photo.image.name), (self.editor, mine_photo.image.name))
        # Both visits still mark the region for their travelers once the re-syncs ran.
        run_pending_jobs()
        for user in (self.editor, self.viewer):
            self.assertTrue(VisitedRegion.objects.filter(user=user, region=self.region).exists(), user)

    def test_member_left_on_another_visit_to_the_original_gets_their_own_copy(self):
        # A visit with no trip that someone from outside the trip was on (the stranger, who is in the
        # editor's own trip) stays with the original; the viewer reached the Cabin only through this
        # trip, so they get their own copy, as unlinking does.
        self.mine.shared_with.add(self.stranger)
        outside = self.visit([self.viewer, self.stranger], june(2), location=self.cabin)
        self._leave()
        self._assert_handed_over()
        outside.refresh_from_db()
        self.assertEqual(outside.location_id, self.cabin.pk)
        self.assertEqual(self.names(outside), ['stranger'])
        self.assertEqual(self.names(Location.objects.get(user=self.viewer, name='Cabin').visits.get()), ['viewer'])

    def test_someone_named_from_the_leavers_own_trip_keeps_a_visit_they_can_reach(self):
        # Fred is in the editor's own trip, not this one; the editor (who owns the Cabin) put him on a
        # visit this trip marked. The visit stays with the trip, and Fred gets his own copy.
        fred = make_user('fred')
        self.mine.shared_with.add(fred)
        marked = self.visit([self.viewer], june(2), location=self.cabin, collection=self.trip, notes='Kayaks')
        self.as_user(self.editor)
        response = self.client.patch(
            f'/api/visits/{marked.id}/', {'traveler_uuids': [str(self.viewer.uuid), str(fred.uuid)]}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.content)
        self._leave()
        copy = self._assert_handed_over()

        marked.refresh_from_db()
        self.assertEqual((marked.location_id, self.names(marked)), (copy.pk, ['viewer']))
        own = Location.objects.get(user=fred, name='Cabin').visits.get()
        self.assertEqual((self.names(own), own.notes), (['fred'], 'Kayaks'))
        self.as_user(fred)
        self.assertEqual(self.client.get(f'/api/visits/{own.id}/').status_code, 200)

    def test_former_member_no_longer_sees_trip_visits(self):
        self._leave()
        copy = self._trip_copy()
        later = self.visit([self.owner], june(3), location=copy, collection=self.trip, notes='After they left')

        self.as_user(self.editor)
        self.assertEqual(self.client.get(f'/api/visits/{later.id}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/locations/{copy.id}/').status_code, 404)
        body = self.client.get(f'/api/locations/{self.cabin.id}/').json()
        self.assertNotIn(str(later.id), [v['id'] for v in body['visits']])

    def test_removed_member_same_as_leave(self):
        theirs = self.visit([self.viewer], june(2), location=self.cabin, collection=self.trip)
        shared = self.visit([self.editor, self.viewer], june(1), location=self.cabin, collection=self.trip)
        self._remove()
        copy = self._assert_handed_over()

        for visit in (theirs, shared):
            visit.refresh_from_db()
            self.assertEqual(visit.location_id, copy.pk)
            self.assertEqual(self.names(visit), ['viewer'])
        self.assertEqual(self.names(self.cabin.visits.get()), ['editor'])
        self.cabin_stop.refresh_from_db()
        self.assertEqual(self.cabin_stop.object_id, copy.pk)

    def test_one_time_fix_for_existing_former_member_locations(self):
        theirs = self.visit([self.viewer], june(2), location=self.cabin, collection=self.trip)
        shared = self.visit([self.editor, self.viewer], june(1), location=self.cabin, collection=self.trip)
        # The broken state: the editor left before this rule, and the Cabin stayed linked to the trip.
        self.trip.shared_with.remove(self.editor)

        self.assertEqual(hand_over.fix_former_member_locations(), 1)
        copy = self._assert_handed_over()
        for visit in (theirs, shared):
            visit.refresh_from_db()
            self.assertEqual(visit.location_id, copy.pk)
            self.assertEqual(self.names(visit), ['viewer'])
        self.assertEqual(self.names(self.cabin.visits.get()), ['editor'])
        self.cabin_stop.refresh_from_db()
        self.assertEqual(self.cabin_stop.object_id, copy.pk)
        self.as_user(self.owner)
        response = self.client.patch(f'/api/locations/{copy.id}/', {'name': 'Cabin by the sea'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        # Run again, it finds nothing left to fix.
        self.assertEqual(hand_over.fix_former_member_locations(), 0)

    def test_one_time_fix_keeps_others_uploads_on_a_visit_only_the_former_member_was_on(self):
        # Ruling P5-l: nobody was warned on this path, so what others added stays on that visit.
        alone = self.visit([self.editor], june(2), location=self.cabin, collection=self.trip)
        their_photo = self.photo(self.viewer, alone, name='theirs.png')
        their_file = self.attachment(self.viewer, alone, 'tide')
        their_run = Activity.objects.create(user=self.viewer, visit=alone, name='Swim', sport_type='Swim')
        self.trip.shared_with.remove(self.editor)

        self.assertEqual(hand_over.fix_former_member_locations(), 1)
        self._assert_handed_over()
        alone.refresh_from_db()
        self.assertEqual((alone.location_id, self.names(alone)), (self.cabin.pk, ['editor']))
        self.assertTrue(ContentImage.objects.filter(pk=their_photo.pk, object_id=alone.pk).exists())
        self.assertTrue(ContentAttachment.objects.filter(pk=their_file.pk, object_id=alone.pk).exists())
        self.assertTrue(Activity.objects.filter(pk=their_run.pk, visit=alone).exists())

    def test_trip_cover_from_the_leavers_immich_photo_falls_back(self):
        # Review M2: the copy leaves the leaver's Immich photo out, so the cover can't follow it.
        cover = ContentImage.objects.create(
            user=self.editor, immich_id=IMMICH_ID, source='immich', content_object=self.cabin, is_primary=True
        )
        Collection.objects.filter(pk=self.trip.pk).update(primary_image=cover)
        self._leave()
        self.trip.refresh_from_db()
        self.assertIsNone(self.trip.primary_image)

    def test_migration_queues_the_fix_only_when_something_is_broken(self):
        # The current models stand in for the migration's own.
        hand_over = import_module('adventures.migrations.0107_hand_over_former_member_locations').hand_over
        hand_over(django_apps, None)
        self.assertEqual(run_pending_jobs(FIX_TASK), [])
        self.trip.shared_with.remove(self.editor)
        hand_over(django_apps, None)
        self.assertEqual(run_pending_jobs(FIX_TASK), [FIX_TASK])
        self._assert_handed_over()

    def test_leave_preview_counts_others_uploads_on_own_location_visits_only_they_were_on(self):
        alone = self.visit([self.editor], june(2), location=self.cabin, collection=self.trip)
        self.photo(self.viewer, alone, name='theirs.png')
        self.photo(self.editor, alone, name='mine.png')

        self.as_user(self.editor)
        response = self.client.get(f'/api/collections/{self.trip.id}/leave-preview/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.data['others_uploads'], 1)
        self.as_user(self.owner)
        response = self.client.get(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/removal-preview/')
        self.assertEqual(response.data['others_uploads'], 1)

        self._leave()
        # The visit stays the leaver's, on their original; the other person's photo went, as warned.
        alone.refresh_from_db()
        self.assertEqual(alone.location_id, self.cabin.pk)
        self.assertEqual(self.names(alone), ['editor'])
        self.assertEqual(list(ContentImage.objects.filter(object_id=alone.pk).values_list('user__username', flat=True)),
                         ['editor'])
        self.assertFalse(CollectionItineraryItem.objects.filter(collection=self.trip, logged_visit=alone).exists())
        self.assertFalse(Visit.objects.filter(location__collections=self.trip, travelers=self.editor).exists())
