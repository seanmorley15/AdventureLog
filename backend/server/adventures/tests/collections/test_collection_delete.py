from adventures.models import (
    Activity, Checklist, Collection, CollectionComment, Lodging, Note, Transportation,
)
from adventures.services.day_plan import get_day_by_index
from adventures.tests.base import AudienceTestBase


class CollectionDeletePreviewTests(AudienceTestBase):
    def preview(self, trip=None):
        self.as_user(self.owner)
        return self.client.get(f'/api/collections/{(trip or self.trip).id}/deletion-preview/')

    def test_delete_preview_counts_bookings_notes_checklists(self):
        trip = self.trip
        Lodging.objects.create(user=self.owner, name='Inn', collection=trip)
        Lodging.objects.create(user=self.owner, name='Hut inn', collection=trip)
        Transportation.objects.create(user=self.owner, type='car', name='Rental', collection=trip)
        Note.objects.create(user=self.owner, name='Packing', collection=trip)
        Checklist.objects.create(user=self.owner, name='Gear', collection=trip)
        Activity.objects.create(user=self.owner, name='Hike', day=get_day_by_index(trip, 1))
        CollectionComment.objects.create(collection=trip, author_user=self.owner, body='Hi')
        # Rows of another trip are not counted.
        other = Collection.objects.create(user=self.owner, name='Other', type='trip')
        Lodging.objects.create(user=self.owner, name='Elsewhere', collection=other)

        body = self.preview().json()

        self.assertEqual(body['lodging'], 2)
        self.assertEqual(body['transportation'], 1)
        self.assertEqual(body['notes'], 1)
        self.assertEqual(body['checklists'], 1)
        self.assertEqual(body['day_files'], 1)
        self.assertEqual(body['comments'], 1)

    def test_locations_only_trip_reports_zero_bookings(self):
        body = self.preview().json()

        for key in ('lodging', 'transportation', 'notes', 'checklists', 'day_files', 'comments'):
            self.assertEqual(body[key], 0, key)
        # The location stays in the library, so it is not a "will be deleted" count.
        self.assertNotIn('locations', body)
