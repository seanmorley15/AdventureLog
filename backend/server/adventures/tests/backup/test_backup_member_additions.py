"""
An account backup holds everything in the collections you own, members' additions too, as a
collection archive does: a restore deletes those collections, and what members added goes with them.
Members' own visits are not in it.
"""
import io
import json
import zipfile

from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile

from djmoney.money import Money

from adventures.models import (
    Checklist, ChecklistItem, Collection, CollectionItineraryItem, Location, Lodging, Note, Transportation,
)
from adventures.services.day_plan import get_day_by_index, place_object
from adventures.services.user_stats import UserStatsService
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june


class MemberAdditionsBackupTests(TempMedia, TravelerTestBase):
    """The editor added a hotel, a flight, a note, a checklist and the Cabin to the owner's trip, Lofoten."""

    def setUp(self):
        super().setUp()
        self.hotel = Lodging.objects.create(user=self.editor, collection=self.trip, name='Rorbu')
        self.flight = Transportation.objects.create(
            user=self.editor, collection=self.trip, type='plane', name='Flight to Leknes'
        )
        self.note = Note.objects.create(user=self.editor, collection=self.trip, name='Ferry times')
        self.checklist = Checklist.objects.create(user=self.editor, collection=self.trip, name='Packing')
        ChecklistItem.objects.create(user=self.editor, checklist=self.checklist, name='Boots')
        self.cabin = Location.objects.create(user=self.editor, name='Cabin')
        self.cabin.collections.add(self.trip)
        for record in (self.hotel, self.flight, self.note, self.checklist, self.cabin):
            place_object(
                self.trip, ContentType.objects.get_for_model(record), record.id, day=get_day_by_index(self.trip, 2)
            )
        for record in (self.hotel, self.cabin):
            self.photo(self.editor, record, name=f'{record.name}.png')
            self.attachment(self.editor, record, name=record.name)

    def _export(self):
        self.as_user(self.owner)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        return response.content

    def _restore(self, content):
        self.as_user(self.owner)
        upload = SimpleUploadedFile('backup.zip', content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)
        return Collection.objects.get(user=self.owner)

    def _restored_cabin(self, trip):
        """The Cabin of the restored trip: one, the owner's own, on day 2."""
        [cabin] = trip.locations.filter(name='Cabin')
        self.assertEqual(cabin.user, self.owner)
        [stop] = CollectionItineraryItem.objects.filter(collection=trip, object_id=cabin.pk)
        self.assertEqual(stop.day.index, 2)
        return cabin

    def test_a_restore_brings_back_what_members_added(self):
        Lodging.objects.create(user=self.owner, collection=self.trip, name='Own hotel')
        Lodging.objects.create(user=self.owner, name='Loose hotel')
        private = self.visit([self.editor], start=june(2), location=self.cabin, notes='Editor alone')

        trip = self._restore(self._export())
        # A second round gives the same: nothing is doubled.
        trip = self._restore(self._export())

        self.assertEqual(
            sorted(Lodging.objects.filter(user=self.owner).values_list('name', 'collection')),
            sorted([('Rorbu', trip.pk), ('Own hotel', trip.pk), ('Loose hotel', None)], key=lambda row: row[0]),
        )
        for model, name in (
            (Lodging, 'Rorbu'), (Transportation, 'Flight to Leknes'), (Note, 'Ferry times'), (Checklist, 'Packing')
        ):
            [row] = model.objects.filter(name=name)
            self.assertEqual((row.user, row.collection), (self.owner, trip))
            [stop] = CollectionItineraryItem.objects.filter(collection=trip, object_id=row.pk)
            self.assertEqual(stop.day.index, 2)
        self.assertEqual(
            list(Checklist.objects.get().checklistitem_set.values_list('name', flat=True)), ['Boots']
        )
        cabin = self._restored_cabin(trip)
        self.assertFalse(cabin.visits.exists())
        for record in (cabin, Lodging.objects.get(name='Rorbu')):
            self.assertEqual((record.images.count(), record.attachments.count()), (1, 1))

        # The editor's own Cabin, its visit and its files are untouched.
        self.cabin.refresh_from_db()
        self.assertEqual(self.cabin.user, self.editor)
        self.assertEqual((self.cabin.images.count(), self.cabin.attachments.count()), (1, 1))
        private.refresh_from_db()
        self.assertEqual((private.location, self.names(private)), (self.cabin, ['editor']))

    def test_the_backup_leaves_out_a_members_own_visits(self):
        self.visit([self.editor], start=june(2), location=self.cabin, notes='Editor alone')
        self.visit([self.owner, self.editor], start=june(3), location=self.cabin, notes='Together')
        with zipfile.ZipFile(io.BytesIO(self._export())) as archive:
            data = json.loads(archive.read('data.json'))
        [cabin] = [place for place in data['locations'] if place['name'] == 'Cabin']
        self.assertEqual([visit['notes'] for visit in cabin['visits']], ['Together'])
        self.assertNotIn('Editor alone', json.dumps(data))

    def _share_the_cabin_again(self):
        """The Cabin is also in a trip of the editor's that the owner is a member of, which a restore leaves alone."""
        other = Collection.objects.create(user=self.editor, name='Cabins')
        other.shared_with.add(self.owner)
        self.cabin.collections.add(other)

    def test_the_owners_visit_at_a_location_they_lose_comes_back(self):
        # Only the restored trip held the Cabin, so the owner can no longer open the visit on the original.
        there = self.visit(
            [self.owner, self.editor], start=june(2), location=self.cabin, collection=self.trip,
            notes='Together', rating=4, cost=Money(30, 'EUR'),
        )
        self.photo(self.owner, there, name='sauna.png')
        CollectionItineraryItem.objects.filter(object_id=self.cabin.pk).update(logged_visit=there)

        trip = self._restore(self._export())
        # A second round does not make another Cabin.
        trip = self._restore(self._export())

        cabin = self._restored_cabin(trip)
        self.assertEqual(list(Location.objects.filter(user=self.owner, name='Cabin')), [cabin])
        [visit] = cabin.visits.all()
        self.assertEqual((visit.notes, visit.rating, visit.cost), ('Together', 4, Money(30, 'EUR')))
        self.assertEqual((visit.collection, self.names(visit), visit.images.count()), (trip, ['owner'], 1))
        self.assertEqual(CollectionItineraryItem.objects.get(object_id=cabin.pk).logged_visit, visit)
        # It moved to their copy, so the profile counts it once; the editor keeps theirs.
        self.assertEqual(self.names(there), ['editor'])
        self.assertEqual(UserStatsService().get_visited_locations_count(self.owner), 1)

    def test_a_members_public_location_comes_back_private(self):
        # Public, it would show everyone the owner's visits, which the member's location does not.
        Location.objects.filter(pk=self.cabin.pk).update(is_public=True)
        self.assertFalse(self._restored_cabin(self._restore(self._export())).is_public)
        self.cabin.refresh_from_db()
        self.assertTrue(self.cabin.is_public)

    def test_a_members_location_the_owner_is_still_on_comes_back_without_that_visit(self):
        self._share_the_cabin_again()
        still = self.visit([self.owner, self.editor], start=june(2), location=self.cabin, notes='Together')
        left = self.visit([self.owner, self.editor], start=june(3), location=self.cabin, notes='Left since')
        content = self._export()
        left.travelers.set([self.editor])

        cabin = self._restored_cabin(self._restore(content))

        self.assertEqual([visit.notes for visit in cabin.visits.all()], ['Left since'])
        self.assertEqual(self.names(still), ['editor', 'owner'])

    def test_a_members_location_whose_every_visit_is_still_there_comes_back(self):
        self._share_the_cabin_again()
        self.visit([self.owner, self.editor], start=june(2), location=self.cabin)
        cabin = self._restored_cabin(self._restore(self._export()))
        self.assertFalse(cabin.visits.exists())
