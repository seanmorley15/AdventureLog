"""Test connection: one endpoint shape for every integration, and a Strava list that pages."""

from unittest import mock

from rest_framework.test import APITestCase

from integrations.errors import IntegrationError
from integrations.models import StravaToken, WandererIntegration
from users.models import CustomUser


class IntegrationTestEndpointTests(APITestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(username='tester', password='pw', email='t@example.com')
        self.client.force_authenticate(self.user)

    def test_integration_test_endpoint_reports_auth_error(self):
        WandererIntegration.objects.create(user=self.user, server_url='https://wanderer.example.com', api_key='old')
        with mock.patch(
            'integrations.views.integration.validate_wanderer_connection',
            side_effect=IntegrationError('Invalid Wanderer API key.', code='wanderer.invalid_key'),
        ):
            response = self.client.post('/api/integrations/wanderer/test/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'ok': False, 'code': 'wanderer.invalid_key', 'message': 'Invalid Wanderer API key.'})

    def test_a_working_connection_is_ok(self):
        WandererIntegration.objects.create(user=self.user, server_url='https://wanderer.example.com', api_key='k')
        with mock.patch('integrations.views.integration.validate_wanderer_connection', return_value='x'):
            response = self.client.post('/api/integrations/wanderer/test/')
        self.assertEqual(response.json(), {'ok': True, 'code': None, 'message': None})

    def test_strava_without_a_token_asks_to_connect(self):
        response = self.client.post('/api/integrations/strava/test/')
        self.assertEqual((response.status_code, response.json()['code']), (200, 'strava.not_authorized'))

    def test_an_unknown_integration_is_404(self):
        self.assertEqual(self.client.post('/api/integrations/nope/test/').status_code, 404)


class StravaListPagingTests(APITestCase):
    def test_strava_list_pages(self):
        user = CustomUser.objects.create_user(username='rider', password='pw', email='r@example.com')
        StravaToken.objects.create(user=user, access_token='a', refresh_token='r', expires_at=4_000_000_000)
        self.client.force_authenticate(user)
        reply = mock.Mock(status_code=200)
        reply.json.return_value = []
        with mock.patch('integrations.views.strava.requests.get', return_value=reply) as get:
            response = self.client.get('/api/integrations/strava/activities/?page=3&per_page=10')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(get.call_args.kwargs['params'], {'per_page': 10, 'page': 3})
        self.assertEqual((response.json()['page'], response.json()['per_page']), (3, 10))
