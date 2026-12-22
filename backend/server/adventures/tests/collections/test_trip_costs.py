"""
A visit records what it cost, in its own currency; a trip's payload carries it with the trip's
visits, so Trip Costs can use it over the location's expected price (decision Q26).
"""
from decimal import Decimal

from adventures.services import travelers
from adventures.tests.travelers.helpers import TravelerTestBase, june


class VisitCostTests(TravelerTestBase):
    def test_a_visit_records_its_cost_and_currency(self):
        self.as_user(self.owner)
        response = self.client.post(
            '/api/visits/',
            {'location': str(self.hut.id), 'start_date': '2026-05-01T00:00:00Z', 'cost': 12, 'cost_currency': 'EUR'},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual((response.json()['cost'], response.json()['cost_currency']), ('12.00', 'EUR'))
        visit_id = response.json()['id']
        response = self.client.patch(f'/api/visits/{visit_id}/', {'cost': '7.50', 'cost_currency': 'JPY'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['cost'], response.json()['cost_currency']), ('7.50', 'JPY'))
        response = self.client.patch(f'/api/visits/{visit_id}/', {'cost': None}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(response.json()['cost'])

    def test_a_visit_without_a_cost_has_none(self):
        self.as_user(self.owner)
        response = self.client.post(
            '/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-05-01T00:00:00Z'}, format='json'
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertIsNone(response.json()['cost'])

    def test_a_cost_needs_its_currency(self):
        self.as_user(self.owner)
        response = self.client.post(
            '/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-05-01T00:00:00Z', 'cost': 5}, format='json'
        )
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn('cost', response.json()['fields'])

    def test_the_trip_payload_carries_its_visit_costs(self):
        visit = self.visit([self.editor], june(2), collection=self.trip, cost=Decimal('12'), cost_currency='EUR')
        self.as_user(self.viewer)
        place = self.client.get(f'/api/collections/{self.trip.id}/').json()['locations'][0]
        self.assertEqual(place['trip_visit']['visit_ids'], [str(visit.id)])
        shown = [(v['id'], v['cost'], v['cost_currency']) for v in place['visits']]
        self.assertEqual(shown, [(str(visit.id), '12.00', 'EUR')])

    def test_take_my_visits_keeps_the_cost(self):
        self.visit([self.editor], june(2), collection=self.trip, cost=Decimal('12'), cost_currency='EUR')
        copy = travelers.take_my_visits(self.hut, self.editor)
        moved = copy.visits.get()
        self.assertEqual((moved.cost.amount, str(moved.cost.currency)), (Decimal('12.00'), 'EUR'))
