"""Someone else is only added to a visit on the dates of a trip shared with them that holds the location."""
from datetime import date

from adventures.models import Collection
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TravelerTestBase, june, utc


class SharedTripDatesTests(TravelerTestBase):
    """The hut is the owner's, on Lofoten (June 1-3, 2026) with the editor and the viewer."""

    def setUp(self):
        super().setUp()
        self.as_user(self.owner)

    def add(self, people, start, end=None, **fields):
        return self.client.post(
            '/api/visits/',
            {
                'location': str(self.hut.id), 'start_date': f'{start}T00:00:00Z',
                'end_date': f'{end or start}T00:00:00Z', 'traveler_uuids': [str(p.uuid) for p in people], **fields,
            },
            format='json',
        )

    def change(self, visit, people=None, **fields):
        if people is not None:
            fields['traveler_uuids'] = [str(p.uuid) for p in people]
        return self.client.patch(f'/api/visits/{visit.id}/', fields, format='json')

    def share(self, name, person, start=None, end=None):
        trip = Collection.objects.create(user=self.owner, name=name, start_date=start, end_date=end)
        trip.shared_with.add(person)
        self.hut.collections.add(trip)
        return trip

    def assertRefused(self, response):
        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_outside_trip'), response.data)

    def test_adding_someone_to_a_new_visit(self):
        both = [self.owner, self.editor]
        self.assertEqual(self.add(both, '2026-06-02').status_code, 201)
        self.assertEqual(self.add([self.owner], '2019-06-02').status_code, 201)
        for start, end in (('2019-06-02', None), ('2026-06-03', '2026-06-04'), ('2026-05-31', '2026-06-01')):
            with self.subTest(start=start, end=end):
                self.assertRefused(self.add(both, start, end))
        self.assertEqual(self.hut.visits.count(), 2)

    def test_the_message_names_the_person_and_the_dates(self):
        self.assertIn('editor can only be on visits', self.add([self.editor], '2019-06-02').data['detail'])
        self.assertIn('Jun 1, 2026 – Jun 3, 2026', self.add([self.editor], '2019-06-02').data['detail'])

    def test_each_person_is_held_to_the_trips_shared_with_them(self):
        sam = make_user('sam')
        self.share('Later', sam, date(2026, 8, 1), date(2026, 8, 9))
        self.assertEqual(self.add([self.owner, sam], '2026-08-02').status_code, 201)
        self.assertRefused(self.add([self.owner, sam], '2026-06-02'))
        self.assertRefused(self.add([self.owner, self.editor, sam], '2026-08-02'))

    def test_a_shared_folder_without_dates_sets_no_limit(self):
        self.share('With the editor', self.editor)
        self.assertEqual(self.add([self.owner, self.editor], '2019-06-02').status_code, 201)

    def test_adding_someone_to_an_existing_visit(self):
        old = self.visit([self.owner], utc(2019, 6, 2))
        self.assertRefused(self.change(old, [self.owner, self.editor]))
        self.assertEqual(self.names(old), ['owner'])

    def test_moving_a_visit_someone_else_is_on(self):
        visit = self.visit([self.owner, self.editor], june(2))
        moved = {'start_date': '2019-06-02T00:00:00Z', 'end_date': '2019-06-02T00:00:00Z'}
        self.assertRefused(self.change(visit, **moved))
        visit.refresh_from_db()
        self.assertEqual(visit.start_date, june(2))
        # Taking them off in the same save is enough.
        self.assertEqual(self.change(visit, [self.owner], **moved).status_code, 200)

    def test_moving_it_through_the_location_is_held_to_the_same_dates(self):
        visit = self.visit([self.owner, self.editor], june(2))
        response = self.client.patch(
            f'/api/locations/{self.hut.id}/',
            {'visits': [{'id': str(visit.id), 'start_date': '2019-06-02T00:00:00Z', 'end_date': None}]},
            format='json',
        )
        self.assertRefused(response)
        visit.refresh_from_db()
        self.assertEqual(visit.start_date, june(2))

    def test_a_visit_from_before_the_rule_keeps_its_people(self):
        old = self.visit([self.owner, self.editor], utc(2019, 6, 2))
        # The form sends the dates, a zone and the travelers back with a changed note.
        response = self.change(
            old, [self.owner, self.editor], notes='Snow', timezone='Europe/Oslo',
            start_date='2019-06-02T00:00:00Z', end_date='2019-06-02T00:00:00Z',
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.names(old), ['editor', 'owner'])

    def test_someone_who_left_the_trip_does_not_hold_the_dates(self):
        visit = self.visit([self.owner, self.editor], june(2))
        self.trip.shared_with.remove(self.editor)
        visit.travelers.set([self.owner, self.editor])
        self.assertEqual(self.change(visit, start_date='2019-06-02T00:00:00Z').status_code, 200)
