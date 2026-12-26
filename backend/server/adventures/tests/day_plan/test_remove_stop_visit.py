"""Removing a visited stop keeps its visit in the trip, unless the location owner asks to delete it."""
from adventures.models import CollectionItineraryItem, Visit
from adventures.tests.travelers.helpers import TravelerTestBase


class RemoveStopVisitTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.visited = self.visit([self.owner, self.editor], collection=self.trip)
        self.stop.logged_visit = self.visited
        self.stop.save()

    def remove(self, user, delete_visit=False):
        self.as_user(user)
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/'
        return self.client.delete(url + ('?confirm_delete_visits=true' if delete_visit else ''))

    def stop_exists(self):
        return CollectionItineraryItem.objects.filter(pk=self.stop.pk).exists()

    def test_removing_a_stop_keeps_its_visit_in_the_trip(self):
        self.assertEqual(self.remove(self.editor).status_code, 204)
        self.assertFalse(self.stop_exists())
        visit = Visit.objects.get(pk=self.visited.pk)
        self.assertEqual((visit.collection_id, self.names(visit)), (self.trip.id, ['editor', 'owner']))

    def test_owner_can_remove_the_stop_and_delete_the_visit(self):
        self.assertEqual(self.remove(self.owner, delete_visit=True).status_code, 204)
        self.assertFalse(self.stop_exists())
        # For everyone, though others were on it.
        self.assertFalse(Visit.objects.filter(pk=self.visited.pk).exists())

    def test_non_owner_asking_to_delete_the_visit_is_refused_and_nothing_changes(self):
        response = self.remove(self.editor, delete_visit=True)
        self.assertEqual((response.status_code, response.data.get('code')), (403, 'permission_denied'))
        self.assertTrue(self.stop_exists())
        self.assertEqual(self.names(Visit.objects.get(pk=self.visited.pk)), ['editor', 'owner'])
