"""Collection editors record visits from a folder or a trip with ``POST /api/visits/`` and ``collection``."""
from adventures.models import Collection, CollectionMember, Location, Visit
from adventures.services.day_plan.dates import projected_date
from adventures.tests.travelers.helpers import TravelerTestBase


class FolderVisitTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.folder = Collection.objects.create(user=self.owner, name='Huts to see', type='folder')
        self.folder.shared_with.add(self.editor, self.viewer)
        CollectionMember.objects.filter(collection=self.folder, user=self.viewer).update(role='viewer')
        self.cabin = Location.objects.create(user=self.owner, name='Cabin', is_public=False)
        self.cabin.collections.add(self.folder)

    def post(self, user, location=None, collection=None, start='2026-06-02T00:00:00Z', **fields):
        self.as_user(user)
        data = {
            'location': str((location or self.cabin).id),
            'start_date': start,
            'end_date': start,
            **fields,
        }
        if collection is not None:
            data['collection'] = str(collection.id)
        return self.client.post('/api/visits/', data, format='json')

    def test_folder_editor_can_add_visit_linked_to_folder(self):
        response = self.post(self.editor, collection=self.folder)

        self.assertEqual(response.status_code, 201, response.content)
        visit = Visit.objects.get(pk=response.json()['id'])
        self.assertEqual(visit.collection_id, self.folder.id)
        self.assertEqual(self.names(visit), ['editor'])

    def test_folder_viewer_cannot_add_visit(self):
        response = self.post(self.viewer, collection=self.folder)

        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(Visit.objects.filter(location=self.cabin).exists())

    def test_non_member_cannot_add_visit_with_collection(self):
        response = self.post(self.stranger, collection=self.folder)

        self.assertEqual(response.status_code, 403, response.content)
        self.assertFalse(Visit.objects.filter(location=self.cabin).exists())

    def test_collection_must_hold_the_location(self):
        # The editor edits the folder and reaches the hut through the trip, but the folder lacks it.
        response = self.post(self.editor, location=self.hut, collection=self.folder)

        self.assertEqual(response.status_code, 403, response.content)

    def test_owner_add_today_from_trip_links_collection(self):
        day = projected_date(self.trip.start_date, self.stop.day.index)

        response = self.post(self.owner, location=self.hut, collection=self.trip, start=f'{day}T00:00:00Z')

        self.assertEqual(response.status_code, 201, response.content)
        visit = Visit.objects.get(pk=response.json()['id'])
        self.assertEqual(visit.collection_id, self.trip.id)
        self.stop.refresh_from_db()
        self.assertEqual(self.stop.logged_visit_id, visit.id)

    def test_a_stop_on_another_day_is_left_alone(self):
        day = projected_date(self.trip.start_date, self.stop.day.index + 1)

        response = self.post(self.owner, location=self.hut, collection=self.trip, start=f'{day}T00:00:00Z')

        self.assertEqual(response.status_code, 201, response.content)
        self.stop.refresh_from_db()
        self.assertIsNone(self.stop.logged_visit_id)

    def test_unknown_device_zone_falls_back_to_the_trip_zone(self):
        self.trip.timezone = 'America/New_York'
        self.trip.save(update_fields=['timezone'])

        response = self.post(
            self.editor, location=self.hut, collection=self.trip, device_timezone='Atlantic/Faroe'
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Visit.objects.get(pk=response.json()['id']).timezone, 'America/New_York')

    def test_folder_visit_records_the_device_zone(self):
        response = self.post(self.editor, collection=self.folder, device_timezone='Asia/Tokyo')

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Visit.objects.get(pk=response.json()['id']).timezone, 'Asia/Tokyo')

    def test_unknown_device_zone_in_a_folder_falls_back_to_the_folder_zone(self):
        self.folder.timezone = 'Europe/Oslo'
        self.folder.save(update_fields=['timezone'])

        response = self.post(self.editor, collection=self.folder, device_timezone='Atlantic/Faroe')

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Visit.objects.get(pk=response.json()['id']).timezone, 'Europe/Oslo')

    def test_a_chosen_zone_wins_over_the_device_zone(self):
        response = self.post(
            self.editor, collection=self.folder, timezone='Europe/Oslo', device_timezone='Asia/Tokyo'
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(Visit.objects.get(pk=response.json()['id']).timezone, 'Europe/Oslo')

    def test_a_chosen_zone_is_still_validated(self):
        response = self.post(self.editor, collection=self.folder, timezone='Atlantic/Faroe')

        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('timezone', response.json().get('fields', response.json()))
