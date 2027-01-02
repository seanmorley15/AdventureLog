"""
Regression tests for privately reported advisories that the current code already closes.

Each test replays the advisory's proof of concept against the API and asserts the safe
outcome, so a refactor cannot quietly reopen it.
"""

import io
import json
import zipfile
from datetime import date, datetime, timezone
from importlib import import_module

from django.apps import apps
from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from adventures.models import (
    Collection, CollectionInvite, CollectionItineraryItem, CollectionMember, Location, Lodging, Note, Trail, Visit,
)
from adventures.services.day_plan import convert_collection
from adventures.tests.base import AudienceTestBase


class ItineraryCreateCollectionOwnershipTests(AudienceTestBase):
    """
    GHSA-8p3w-xcqv-7vvh, GHSA-q87p-c26r-6cqg, GHSA-vc29-j562-4hjq, GHSA-7vr6-67cp-v4m8 (itinerary part):
    placing your own record in someone else's collection.
    """

    def setUp(self):
        super().setUp()
        self.attacker_note = Note.objects.create(user=self.stranger, name='canary', content='canary')

    def place(self, user, collection):
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{collection.id}/itinerary-items/',
            {'content_type': 'note', 'object_id': str(self.attacker_note.id), 'is_global': True},
            format='json',
        )

    def test_stranger_cannot_place_into_private_collection(self):
        response = self.place(self.stranger, self.trip)
        self.assertEqual(response.status_code, 404)
        self.assertFalse(CollectionItineraryItem.objects.filter(object_id=str(self.attacker_note.id)).exists())

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_stranger_cannot_place_into_public_collection(self):
        self.publish('public')
        response = self.place(self.stranger, self.trip)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(CollectionItineraryItem.objects.filter(object_id=str(self.attacker_note.id)).exists())

    def test_viewer_cannot_place_into_collection(self):
        self.attacker_note.user = self.viewer
        self.attacker_note.save()
        response = self.place(self.viewer, self.trip)
        self.assertEqual(response.status_code, 403)


class NoteCollectionReassignmentTests(AudienceTestBase):
    """GHSA-7vr6-67cp-v4m8 (note part): a full PUT moving your note into someone else's collection."""

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_put_and_patch_cannot_move_a_note_into_a_foreign_collection(self):
        self.publish('public')
        note = Note.objects.create(user=self.stranger, name='canary', content='canary', is_public=True)
        self.as_user(self.stranger)

        put = self.client.put(
            f'/api/notes/{note.id}/',
            {'name': 'canary', 'content': 'canary', 'is_public': True, 'collection': str(self.trip.id)},
            format='json',
        )
        patch = self.client.patch(f'/api/notes/{note.id}/', {'collection': str(self.trip.id)}, format='json')

        self.assertEqual(put.status_code, 403)
        self.assertEqual(patch.status_code, 403)
        note.refresh_from_db()
        self.assertIsNone(note.collection_id)


class CollectionVisibilityTests(AudienceTestBase):
    """GHSA-x7c9-c8gj-563q: a collaborator publishing the owner's private collection."""

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_editor_cannot_publish_and_nothing_cascades(self):
        self.as_user(self.editor)
        for body in ({'visibility': 'public'}, {'is_public': True}):
            with self.subTest(body=body):
                response = self.client.patch(f'/api/collections/{self.trip.id}/', body, format='json')
                self.assertIn(response.status_code, (403, 404))
        self.trip.refresh_from_db()
        self.hut.refresh_from_db()
        self.assertEqual(self.trip.visibility, 'private')
        self.assertFalse(self.hut.is_public)


class BackupImportShareConsentTests(AudienceTestBase):
    """GHSA-mcrf-2xj6-8f3w (consent part): a crafted backup adding a victim to a collection."""

    def test_shared_with_ids_in_a_backup_become_pending_invites(self):
        victim = self.viewer
        data = {
            'version': 'v0.13.0',
            'collections': [{
                'export_id': 0, 'name': 'forced-share', 'description': '', 'is_public': False,
                'start_date': None, 'end_date': None, 'is_archived': False, 'link': None,
                'shared_with_user_ids': [str(victim.uuid)],
                'members': [{'user_uuid': str(victim.uuid), 'role': 'editor'}],
            }],
            'notes': [{
                'export_id': 0, 'name': 'x', 'content': '<img src=x onerror=alert(1)>', 'links': [],
                'date': None, 'is_public': False, 'collection_export_id': 0,
            }],
        }
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('data.json', json.dumps(data))
        upload = SimpleUploadedFile('backup.zip', buffer.getvalue(), content_type='application/zip')

        self.as_user(self.stranger)
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

        imported = self.stranger.collection_set.get(name='forced-share')
        self.assertFalse(imported.shared_with.filter(pk=victim.pk).exists())
        self.assertFalse(CollectionMember.objects.filter(collection=imported, user=victim).exists())
        self.assertTrue(CollectionInvite.objects.filter(collection=imported, invited_user=victim).exists())

        self.as_user(victim)
        self.assertEqual(self.client.get(f'/api/collections/{imported.id}/').status_code, 404)


class WandererTrailOwnerTests(AudienceTestBase):
    """GHSA-372w-24q4-9g2p and its duplicates: an editor choosing which trail the owner's Wanderer key fetches."""

    def setUp(self):
        super().setUp()
        self.trail = Trail.objects.create(user=self.owner, location=self.hut, name='Ridge', wanderer_id='mine1')

    def patch_trail(self, user, **data):
        self.as_user(user)
        return self.client.patch(f'/api/trails/{self.trail.id}/', data, format='json')

    def test_an_editor_cannot_point_the_owners_trail_at_another_one(self):
        response = self.patch_trail(self.editor, wanderer_id='private2')

        self.assertEqual(response.status_code, 403)
        self.trail.refresh_from_db()
        self.assertEqual(self.trail.wanderer_id, 'mine1')

    def test_an_editor_can_still_rename_it_and_send_the_same_id_back(self):
        self.assertEqual(self.patch_trail(self.editor, name='Ridge walk', wanderer_id='mine1').status_code, 200)

    def test_the_owner_can_change_it_but_only_to_a_real_id(self):
        self.assertEqual(self.patch_trail(self.owner, wanderer_id='mine2').status_code, 200)
        for bad in ('../trail?perPage=100', 'a/b', 'a?b', '..'):
            with self.subTest(bad=bad):
                self.assertEqual(self.patch_trail(self.owner, wanderer_id=bad).status_code, 400)


class ItineraryForeignRecordTests(AudienceTestBase):
    """An editor must not keep reach into a trip by placing its records on a trip of their own."""

    def setUp(self):
        super().setUp()
        self.hotel = Lodging.objects.create(
            user=self.owner, name='Hotel', type='hotel', collection=self.trip, reservation_number='SECRET-1'
        )
        self.own_trip = Collection.objects.create(
            user=self.editor, name='Mine', type='trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3),
        )
        convert_collection(self.own_trip)

    def place(self, collection, content_type, record):
        self.as_user(self.editor)
        return self.client.post(
            f'/api/collections/{collection.id}/itinerary-items/',
            {'content_type': content_type, 'object_id': str(record.id)}, format='json',
        )

    def test_records_of_another_trip_cannot_be_placed(self):
        visit = Visit.objects.create(location=self.hut, start_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        for content_type, record in (('lodging', self.hotel), ('location', self.hut), ('visit', visit)):
            with self.subTest(content_type):
                response = self.place(self.own_trip, content_type, record)
                self.assertEqual(response.status_code, 403)
                self.assertNotContains(response, 'SECRET-1', status_code=403)
        self.assertFalse(CollectionItineraryItem.objects.filter(collection=self.own_trip).exists())

    def test_records_of_the_trip_and_your_own_can_be_placed(self):
        self.assertEqual(self.place(self.trip, 'lodging', self.hotel).status_code, 201)
        mine = Note.objects.create(user=self.editor, name='mine')
        self.assertEqual(self.place(self.own_trip, 'note', mine).status_code, 201)
        shared = Location.objects.create(user=self.owner, name='Shared')
        shared.collections.add(self.trip)
        self.assertEqual(self.place(self.trip, 'location', shared).status_code, 201)

    def test_the_migration_removes_only_stops_of_foreign_records(self):
        def stop(collection, record, order):
            return CollectionItineraryItem.objects.create(
                collection=collection, content_type=ContentType.objects.get_for_model(type(record)),
                object_id=record.pk, order=order,
            )

        visit = Visit.objects.create(location=self.hut, start_date=datetime(2026, 1, 1, tzinfo=timezone.utc))
        mine = Note.objects.create(user=self.editor, name='mine')
        foreign = [stop(self.own_trip, record, n) for n, record in enumerate((self.hut, self.hotel, visit))]
        # In the trip, or owned by its owner or a member.
        members = Note.objects.create(user=self.editor, name='loose')
        kept = [
            self.stop, stop(self.trip, self.hotel, 5), stop(self.trip, visit, 6), stop(self.trip, members, 7),
            stop(self.own_trip, mine, 8),
        ]

        import_module('adventures.migrations.0110_remove_foreign_stops').remove_foreign_stops(apps, None)

        left = set(CollectionItineraryItem.objects.values_list('pk', flat=True))
        self.assertFalse(left & {item.pk for item in foreign})
        self.assertLessEqual({item.pk for item in kept}, left)

    def test_signed_out_people_have_no_invitations(self):
        self.as_anonymous()
        self.assertIn(self.client.get('/api/collections/invitations/').status_code, (401, 403))
