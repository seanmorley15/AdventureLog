"""A Wanderer trail that failed is not asked for again on every page load."""

from unittest import mock
from django.core.cache import cache
from django.test import TestCase


class WandererFailureCacheTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_a_failed_trail_is_not_retried_every_time(self):
        from integrations.errors import IntegrationError
        from integrations.services import wanderer as ws

        integration = mock.Mock(id=7)
        with mock.patch.object(ws, 'make_wanderer_request', side_effect=IntegrationError('gone', status_code=404)) as request:
            for _ in range(3):
                with self.assertRaises(IntegrationError):
                    ws.fetch_trail_by_id(integration, 'abc')
        # Two detail paths are tried once; the next two calls are answered from the cache.
        self.assertEqual(request.call_count, len(ws.TRAIL_DETAIL_PATHS))

    def test_forcing_a_refresh_skips_the_failure_cache(self):
        from integrations.errors import IntegrationError
        from integrations.services import wanderer as ws

        integration = mock.Mock(id=8)
        cache.set(ws._failure_cache_key(8, 'abc'), {'message': 'gone', 'status_code': 404}, 60)
        with mock.patch.object(ws, 'make_wanderer_request', side_effect=IntegrationError('gone', status_code=404)) as request:
            with self.assertRaises(IntegrationError):
                ws.fetch_trail_by_id(integration, 'abc', use_cache=False)
        self.assertGreater(request.call_count, 0)


class WandererDownTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_wanderer_down_serializes_without_trail_details_fast(self):
        import requests
        from integrations.errors import IntegrationError
        from integrations.services import wanderer as ws

        integration = mock.Mock(id=1, server_url='https://wanderer.example.com', api_key='k')
        session = mock.MagicMock()
        session.__enter__.return_value.request.side_effect = requests.ConnectTimeout()
        with mock.patch.object(ws, 'self_hosted_session', return_value=session):
            for trail in ('a', 'b', 'c'):
                with self.assertRaises(IntegrationError):
                    ws.fetch_trail_by_id(integration, trail)
        calls = session.__enter__.return_value.request.call_args_list
        # One timed-out attempt marks the host down: every other trail fails without a request.
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].kwargs['timeout'], 3)


class WandererDownMarkTests(TestCase):
    def setUp(self):
        cache.clear()

    def _integration(self):
        return mock.Mock(id=2, server_url='https://wanderer.example.com', api_key='k')

    def test_the_trails_list_tries_even_while_the_host_is_marked_down(self):
        from rest_framework.test import APIClient
        from integrations.models import WandererIntegration
        from integrations.services import wanderer as ws
        from users.models import CustomUser

        user = CustomUser.objects.create_user(username='hiker', password='pw', email='h@example.com')
        WandererIntegration.objects.create(user=user, server_url='https://wanderer.example.com', api_key='k')
        client = APIClient()
        client.force_authenticate(user)
        cache.set(ws._host_down_key('https://wanderer.example.com'), True, 60)
        session = mock.MagicMock()
        # A real body: the JSON renderer never finishes encoding a MagicMock and eats all memory.
        session.__enter__.return_value.request.return_value.json.return_value = {'items': []}
        with mock.patch.object(ws, 'self_hosted_session', return_value=session):
            self.assertEqual(client.get('/api/integrations/wanderer/trails/').status_code, 200)
        self.assertEqual(session.__enter__.return_value.request.call_count, 1)

    def test_a_successful_request_clears_the_mark(self):
        from integrations.services import wanderer as ws

        integration = self._integration()
        key = ws._host_down_key('https://wanderer.example.com')
        cache.set(key, True, 60)
        with mock.patch.object(ws, 'self_hosted_session', return_value=mock.MagicMock()):
            ws.make_wanderer_request(integration, '/api/v1/trail')
        self.assertIsNone(cache.get(key))


class WandererTrailIdTests(TestCase):
    """GHSA-372w-24q4-9g2p: an id already stored must not change the address that is asked."""

    def test_an_id_that_is_not_one_is_never_requested(self):
        from integrations.errors import IntegrationError
        from integrations.services import wanderer as ws

        with mock.patch.object(ws, 'make_wanderer_request', side_effect=AssertionError('must not fetch')):
            for bad in ('../trail?perPage=100', 'a/b', '..', '', 'abc\n'):
                with self.subTest(bad=bad):
                    with self.assertRaises(IntegrationError):
                        ws.fetch_trail_by_id(mock.Mock(id=9), bad)
                    with self.assertRaises(IntegrationError):
                        ws.fetch_trail_gpx(mock.Mock(id=9), bad, 'track.gpx')
