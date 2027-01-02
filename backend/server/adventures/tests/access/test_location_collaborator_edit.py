"""Editors of a collection change the details of the places in it; only the owner changes ``is_public``."""
from rest_framework.test import APITestCase

from adventures.models import Category, Collection, CollectionMember, Location, Visit
from users.models import CustomUser


def make_user(name):
    return CustomUser.objects.create_user(username=name, email=f'{name}@example.com', password='testpassword123')


class CollaboratorLocationEditTests(APITestCase):
    def setUp(self):
        self.owner = make_user('ce-owner')
        self.editor = make_user('ce-editor')
        self.viewer = make_user('ce-viewer')
        self.outsider = make_user('ce-outsider')
        self.trip = Collection.objects.create(user=self.owner, name='Trip')
        self.trip.shared_with.add(self.editor, self.viewer)
        CollectionMember.objects.filter(collection=self.trip, user=self.viewer).update(role='viewer')
        self.place = Location.objects.create(user=self.owner, name='Eifel Tower', is_public=False)
        self.place.collections.add(self.trip)

    def patch(self, user, data):
        self.client.force_authenticate(user=user)
        return self.client.patch(f'/api/locations/{self.place.id}/', data, format='json')

    def test_editor_changes_the_details(self):
        response = self.patch(self.editor, {
            'name': 'Eiffel Tower', 'description': 'Iron', 'location': 'Paris',
            'latitude': '48.858400', 'longitude': '2.294500',
        })

        self.assertEqual(response.status_code, 200, response.content)
        self.place.refresh_from_db()
        self.assertEqual((self.place.name, self.place.description, self.place.location), ('Eiffel Tower', 'Iron', 'Paris'))
        self.assertAlmostEqual(self.place.coordinates.y, 48.8584)

    def test_editor_picks_a_category_from_the_owners(self):
        Category.objects.create(user=self.editor, name='sight', display_name='Sight', icon='x')

        response = self.patch(self.editor, {'category': {'name': 'sight'}})

        self.assertEqual(response.status_code, 200, response.content)
        self.place.refresh_from_db()
        self.assertEqual((self.place.category.user_id, self.place.category.name), (self.owner.id, 'sight'))

    def test_editor_sending_is_public_back_unchanged_is_fine(self):
        response = self.patch(self.editor, {'name': 'Renamed', 'is_public': False})

        self.assertEqual(response.status_code, 200, response.content)

    def test_editor_changing_is_public_is_refused_and_nothing_changes(self):
        response = self.patch(self.editor, {'name': 'Renamed', 'is_public': True})

        self.assertEqual(response.status_code, 403)
        self.place.refresh_from_db()
        self.assertEqual((self.place.name, self.place.is_public), ('Eifel Tower', False))

    def test_a_place_an_editor_adds_to_the_trip_cannot_start_out_public(self):
        self.client.force_authenticate(user=self.editor)
        new = {'name': 'Louvre', 'collections': [str(self.trip.id)]}

        refused = self.client.post('/api/locations/', {**new, 'is_public': True}, format='json')
        allowed = self.client.post('/api/locations/', {**new, 'is_public': False}, format='json')
        own = self.client.post('/api/locations/', {'name': 'Mine', 'is_public': True}, format='json')

        self.assertEqual((refused.status_code, allowed.status_code, own.status_code), (403, 201, 201))
        self.assertEqual(Location.objects.get(name='Louvre').user, self.owner)
        self.assertFalse(Location.objects.filter(user=self.owner, is_public=True).exists())

    def test_saving_a_place_never_changes_the_trip_of_a_visit(self):
        story = Collection.objects.create(user=self.outsider, name='Public trip', visibility='public')
        visit = Visit.objects.create(location=self.place, collection=self.trip, notes='Ours', created_by=self.editor)
        visit.travelers.set([self.editor])

        response = self.patch(self.editor, {'visits': [
            {'id': str(visit.id), 'notes': 'Changed', 'collection': str(story.id)},
            {'start_date': '2026-01-02T00:00:00Z', 'notes': 'New', 'collection': str(story.id)},
        ]})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(
            sorted(self.place.visits.values_list('notes', 'collection')), [('Changed', self.trip.pk), ('New', None)],
        )

    def test_viewer_and_outsider_change_nothing(self):
        for user in (self.viewer, self.outsider):
            self.assertIn(self.patch(user, {'name': 'Renamed'}).status_code, (403, 404))
        self.place.refresh_from_db()
        self.assertEqual(self.place.name, 'Eifel Tower')

    def test_can_edit_says_who_may(self):
        expected = {self.owner: True, self.editor: True, self.viewer: False}
        for user, may in expected.items():
            self.client.force_authenticate(user=user)
            detail = self.client.get(f'/api/locations/{self.place.id}/').json()
            self.assertEqual(detail['can_edit'], may, user.username)
            trip = self.client.get(f'/api/collections/{self.trip.id}/').json()
            self.assertEqual(trip['locations'][0]['can_edit'], may, user.username)


class CollaboratorVisitDateTests(APITestCase):
    """Someone who reaches a place only through a trip logs visits within that trip's dates."""

    def setUp(self):
        import datetime

        self.owner = make_user('vd-owner')
        self.editor = make_user('vd-editor')
        self.trip = Collection.objects.create(
            user=self.owner, name='Trip', start_date=datetime.date(2026, 6, 1), end_date=datetime.date(2026, 6, 7)
        )
        self.trip.shared_with.add(self.editor)
        self.place = Location.objects.create(user=self.owner, name='Hut')
        self.place.collections.add(self.trip)

    def add(self, user, start, end, timezone=None):
        self.client.force_authenticate(user=user)
        data = {'location': str(self.place.id), 'start_date': start, 'end_date': end}
        if timezone:
            data['timezone'] = timezone
        return self.client.post('/api/visits/', data, format='json')

    def test_editor_adds_a_visit_within_the_trip(self):
        response = self.add(self.editor, '2026-06-02T00:00:00Z', '2026-06-03T00:00:00Z')
        self.assertEqual(response.status_code, 201, response.content)

    def test_timed_visit_on_the_last_evening_counts_by_its_own_time_zone(self):
        # 23:00 in New York on June 7 is June 8 in UTC.
        response = self.add(self.editor, '2026-06-08T03:00:00Z', '2026-06-08T03:30:00Z', 'America/New_York')
        self.assertEqual(response.status_code, 201, response.content)

    def test_editor_cannot_add_a_visit_outside_the_trip(self):
        response = self.add(self.editor, '2025-03-01T00:00:00Z', '2025-03-02T00:00:00Z')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'visit_outside_trip')
        self.assertFalse(self.place.visits.exists())

    def test_editor_cannot_move_a_visit_out_but_may_edit_its_notes(self):
        visit_id = self.add(self.editor, '2026-06-02T00:00:00Z', '2026-06-02T00:00:00Z').json()['id']

        moved = self.client.patch(f'/api/visits/{visit_id}/', {'start_date': '2026-07-01T00:00:00Z',
                                                                'end_date': '2026-07-01T00:00:00Z'}, format='json')
        noted = self.client.patch(f'/api/visits/{visit_id}/', {'notes': 'Windy'}, format='json')

        self.assertEqual(moved.status_code, 400)
        self.assertEqual(noted.status_code, 200, noted.content)

    def test_editor_cannot_slip_one_in_through_the_location_form(self):
        self.client.force_authenticate(user=self.editor)
        response = self.client.patch(f'/api/locations/{self.place.id}/', {
            'visits': [{'start_date': '2025-03-01T00:00:00Z', 'end_date': '2025-03-01T00:00:00Z'}],
        }, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(self.place.visits.exists())

    def test_owner_logs_any_date(self):
        response = self.add(self.owner, '2025-03-01T00:00:00Z', '2025-03-02T00:00:00Z')
        self.assertEqual(response.status_code, 201, response.content)

    def test_a_trip_without_dates_sets_no_limit(self):
        self.trip.start_date = self.trip.end_date = None
        self.trip.save()
        response = self.add(self.editor, '2025-03-01T00:00:00Z', '2025-03-02T00:00:00Z')
        self.assertEqual(response.status_code, 201, response.content)
