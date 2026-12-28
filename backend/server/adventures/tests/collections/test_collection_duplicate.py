"""Duplicating a collection: what is copied, what is shared with the original, and what is left behind."""

import shutil
import tempfile

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.test import override_settings
from rest_framework.test import APITestCase

from adventures.models import (
    Activity, Checklist, Collection, CollectionComment, CollectionInvite, CollectionItineraryDay,
    CollectionItineraryItem, ContentAttachment, ContentImage, Location, Lodging, Note, Trail, Transportation,
)
from adventures.tests.factories import GPX, PNG, build_rich_account
from users.models import CustomUser


class DuplicateCollectionTests(APITestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media_root)
        override.enable()
        self.addCleanup(override.disable)

        self.owner = CustomUser.objects.create_user(
            username='dup-owner', email='dup-owner@example.com', password='testpassword123'
        )
        self.friend = CustomUser.objects.create_user(
            username='dup-friend', email='dup-friend@example.com', password='testpassword123', public_profile=True
        )
        self.objects = build_rich_account(self.owner, self.friend)
        self.trip = self.objects['trip']
        self.client.force_authenticate(user=self.owner)

    def duplicate(self, user=None):
        if user:
            self.client.force_authenticate(user=user)
        return self.client.post(f'/api/collections/{self.trip.id}/duplicate/')

    def copy(self):
        response = self.duplicate()
        self.assertEqual(response.status_code, 201, response.content)
        return Collection.objects.get(id=response.json()['id'])

    def test_the_copy_is_a_private_unarchived_collection_with_the_same_dates(self):
        copy = self.copy()

        self.assertNotEqual(copy.id, self.trip.id)
        self.assertEqual(copy.name, 'Copy of Alps')
        self.assertEqual((copy.visibility, copy.is_archived, copy.user), ('private', False, self.owner))
        self.assertEqual((copy.type, copy.start_date, copy.end_date, copy.link, copy.description),
                         (self.trip.type, self.trip.start_date, self.trip.end_date, self.trip.link, self.trip.description))

    def test_the_copy_keeps_the_trips_timezone(self):
        self.assertEqual(self.copy().timezone, 'Europe/Paris')

    def test_places_are_linked_not_cloned(self):
        copy = self.copy()

        self.assertEqual(set(copy.locations.all()), {self.objects['hut'], self.objects['cafe']})
        self.assertEqual(Location.objects.filter(user=self.owner).count(), 3)

    def test_transport_lodging_notes_and_checklists_are_copied_with_their_files(self):
        copy = self.copy()

        train = Transportation.objects.get(collection=copy)
        self.assertEqual((train.name, train.start_code, train.end_code), ('TGV to Annecy', 'PAR', 'NCY'))
        self.assertNotEqual(train.id, self.objects['train'].id)
        self.assertEqual(ContentImage.objects.filter(object_id=train.id).count(), 1)
        self.assertEqual(ContentAttachment.objects.filter(object_id=train.id).count(), 1)
        inn = Lodging.objects.get(collection=copy)
        self.assertEqual((inn.name, inn.reservation_number), ('Chalet Mont-Blanc', 'CH-77'))
        self.assertEqual(ContentImage.objects.filter(object_id=inn.id).count(), 1)
        note = Note.objects.get(collection=copy)
        self.assertEqual((note.name, note.content), ('Packing', 'Layers'))
        checklist = Checklist.objects.get(collection=copy)
        self.assertEqual(sorted(i.name for i in checklist.checklistitem_set.all()), ['Gift', 'Passport'])

    def test_private_notes_and_checklist_items_stay_private(self):
        copy = self.copy()

        self.assertTrue(Note.objects.get(collection=copy).is_private)
        items = {i.name: i.is_private for i in Checklist.objects.get(collection=copy).checklistitem_set.all()}
        self.assertEqual(items, {'Passport': False, 'Gift': True})

    def test_the_cover_photo_is_copied_for_the_new_collection(self):
        copy = self.copy()

        self.assertIsNotNone(copy.primary_image)
        self.assertNotEqual(copy.primary_image_id, self.trip.primary_image_id)
        self.assertEqual(copy.primary_image.object_id, copy.id)

    def test_the_day_plan_is_copied_and_relinked_to_the_copied_records(self):
        copy = self.copy()

        self.assertEqual(CollectionItineraryDay.objects.filter(collection=copy).count(), 5)
        items = CollectionItineraryItem.objects.filter(collection=copy)
        self.assertEqual(items.count(), 6)
        train_row = items.get(content_type__model='transportation')
        self.assertEqual(train_row.object_id, Transportation.objects.get(collection=copy).id)
        self.assertEqual(train_row.day.collection_id, copy.id)
        hut_row = items.get(content_type__model='location', day__index=2)
        self.assertEqual(hut_row.object_id, self.objects['hut'].id)
        stay = items.get(content_type__model='lodging')
        self.assertEqual((stay.day.index, stay.span_end_index), (2, 4))
        self.assertIsNone(hut_row.logged_visit)

    def test_sharing_and_discussion_are_not_copied(self):
        copy = self.copy()

        self.assertFalse(copy.shared_with.exists())
        self.assertFalse(copy.guest_links.exists())
        self.assertFalse(CollectionInvite.objects.filter(collection=copy).exists())
        self.assertFalse(CollectionComment.objects.filter(collection=copy).exists())
        self.assertEqual(copy.comment_access, 'off')

    def test_the_original_is_untouched(self):
        before = (Transportation.objects.get(collection=self.trip).id, self.trip.itinerary_items.count())

        self.copy()
        self.trip.refresh_from_db()

        self.assertEqual(before, (Transportation.objects.get(collection=self.trip).id, self.trip.itinerary_items.count()))
        self.assertEqual(self.trip.name, 'Alps')

    def test_only_the_owner_can_duplicate(self):
        response = self.duplicate(user=self.friend)

        self.assertIn(response.status_code, (403, 404))
        self.assertEqual(Collection.objects.filter(name='Copy of Alps').count(), 0)

    def test_a_failure_part_way_leaves_no_half_built_copy(self):
        from unittest.mock import patch

        with patch('adventures.models.logistics.Note.objects.create', side_effect=RuntimeError('boom')):
            response = self.duplicate()

        self.assertEqual(response.status_code, 500)
        self.assertFalse(Collection.objects.filter(name='Copy of Alps').exists())

    def test_a_members_place_is_not_linked_to_the_copy(self):
        from django.contrib.contenttypes.models import ContentType

        from adventures.services.day_plan import get_day_by_index, place_object

        self.trip.shared_with.add(self.friend)
        theirs = Location.objects.create(user=self.friend, name='Their bakery', is_public=False)
        theirs.collections.add(self.trip)
        place_object(self.trip, ContentType.objects.get_for_model(Location), theirs.id, day=get_day_by_index(self.trip, 1))

        copy = self.copy()

        self.assertNotIn(theirs, set(copy.locations.all()))
        self.assertEqual(set(copy.locations.all()), {self.objects['hut'], self.objects['cafe']})
        self.assertFalse(
            CollectionItineraryItem.objects.filter(collection=copy, object_id=theirs.id).exists()
        )
        self.assertEqual(set(theirs.collections.all()), {self.trip})

    def test_duplicate_copies_day_activities_trails_photos(self):
        idea_trail = self.objects['idea_trail']
        idea_activity = Activity(user=self.owner, collection=self.trip, trail=idea_trail, name='Ridge walk', sport_type='Hike')
        idea_activity.gpx_file.save('ridge.gpx', ContentFile(GPX), save=False)
        idea_activity.save()
        ContentImage.objects.create(user=self.owner, image=ContentFile(PNG, name='ridge.png'), content_object=idea_activity)
        day_activity = Activity.objects.get(day=self.objects['days'][3])
        # Logged on a visit: the day activity points at the visit's copy of it.
        day_activity.promoted_activity = Activity.objects.get(visit=self.objects['visit'])
        day_activity.save()

        ContentImage.objects.create(user=self.owner, image=ContentFile(PNG, name='ideas.png'), content_object=self.trip)

        copy = self.copy()

        # Ideas photos: the collection's own photos besides the cover.
        def ideas_photos(collection):
            return ContentImage.objects.filter(
                content_type=ContentType.objects.get_for_model(Collection), object_id=collection.pk
            ).exclude(pk=collection.primary_image_id)

        self.assertEqual(ideas_photos(copy).count(), ideas_photos(self.trip).count())
        # Stored files are shared, so a duplicate takes no storage.
        self.assertEqual(set(ideas_photos(copy).values_list('image', flat=True)), set(ideas_photos(self.trip).values_list('image', flat=True)))
        self.assertEqual({photo.user for photo in ideas_photos(copy)}, {self.owner})

        day3 = CollectionItineraryDay.objects.get(collection=copy, index=3)
        self.assertEqual(day3.images.count(), 1)
        self.assertEqual(day3.images.get().image.name, self.objects['days'][3].images.get().image.name)

        loop = Trail.objects.get(day=day3)
        self.assertEqual((loop.name, loop.link, loop.span_end_index, loop.user), ('Lake loop', 'https://example.com/loop', 4, self.owner))
        self.assertEqual(loop.images.count(), 1)
        run = Activity.objects.get(day=day3)
        self.assertEqual((run.name, run.distance, run.trail), ('Morning run', 5000.0, loop))
        self.assertIsNone(run.promoted_activity)
        self.assertTrue(run.gpx_file)
        self.assertEqual(run.gpx_file.name, day_activity.gpx_file.name)

        ridge = Trail.objects.get(collection=copy)
        self.assertEqual(ridge.name, 'Someday ridge')
        walk = Activity.objects.get(collection=copy)
        self.assertEqual((walk.name, walk.trail, walk.user), ('Ridge walk', ridge, self.owner))
        self.assertEqual(walk.images.count(), 1)
        self.assertTrue(walk.gpx_file)

        # The visit's activity stays with the original only; the originals are untouched.
        self.assertEqual(Activity.objects.filter(visit=self.objects['visit']).count(), 1)
        idea_activity.refresh_from_db()
        self.assertEqual((idea_activity.collection, idea_activity.trail), (self.trip, idea_trail))
