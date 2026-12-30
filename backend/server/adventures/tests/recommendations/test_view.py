from unittest.mock import patch

from rest_framework.test import APITestCase

from adventures.services.places.model import Place, Result
from core.testing import make_user

SEARCH = 'adventures.services.places.engine.search'
NEARBY = 'adventures.services.places.engine.nearby'
EMPTY = Result([], {}, [])


class RecommendationsViewTests(APITestCase):
    def setUp(self):
        self.client.force_authenticate(make_user('rec-user', password='pw-12345678'))

    def get(self, **params):
        return self.client.get('/api/recommendations/', params)

    @patch(NEARBY, return_value=EMPTY)
    def test_coordinates_and_defaults(self, nearby):
        response = self.get(lat=1, lon=2, category='food')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(nearby.call_args.args, (1.0, 2.0, 5000, 'food'))
        self.assertEqual((nearby.call_args.kwargs['limit'], nearby.call_args.kwargs['only']), (30, None))

    def test_validation(self):
        self.assertEqual(self.get(category='food').status_code, 400)
        self.assertEqual(self.get(lat=1, lon=2, category='bogus').status_code, 400)
        self.assertEqual(self.get(lat=1, lon=2, category='food', limit=500).status_code, 400)

    @patch(NEARBY, return_value=EMPTY)
    def test_legacy_tourism_category_is_accepted(self, _nearby):
        self.assertEqual(self.get(lat=1, lon=2, category='tourism').json()['category'], 'attractions')

    @patch(NEARBY, return_value=EMPTY)
    @patch(SEARCH)
    def test_location_lookup_accepts_zero_coordinates(self, search, nearby):
        search.return_value = Result([Place(lat=0.0, lon=0.0)], {}, [])
        self.assertEqual(self.get(location='Null Island', category='food').status_code, 200)
        self.assertEqual(nearby.call_args.args[:2], (0.0, 0.0))

    @patch(NEARBY)
    @patch(SEARCH)
    def test_location_not_found(self, search, nearby):
        search.return_value = EMPTY
        response = self.get(location='Nowhere', category='food')
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()['code'], 'location_not_found')
        nearby.assert_not_called()

    @patch(NEARBY)
    def test_service_error_becomes_503(self, nearby):
        from core.errors import ServiceError

        nearby.side_effect = ServiceError('down', code='upstream_error', status=503)
        response = self.get(lat=1, lon=2, category='food')
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()['code'], 'upstream_error')
