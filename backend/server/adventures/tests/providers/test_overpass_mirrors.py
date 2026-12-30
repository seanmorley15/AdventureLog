from unittest.mock import MagicMock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from adventures.providers import overpass


def ok():
    r = MagicMock(status_code=200)
    r.json.return_value = {'elements': []}
    return r


@override_settings(OVERPASS_URL='')
class OverpassMirrorTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        overpass._mirror_unavailable_until.clear()
        self.addCleanup(overpass._mirror_unavailable_until.clear)

    def test_failed_mirror_is_skipped_on_the_next_search(self):
        calls = []

        def post(url, **kw):
            calls.append(url)
            if url == overpass.OVERPASS_URLS[0]:
                raise requests.exceptions.ReadTimeout('slow')
            return ok()

        with patch.object(overpass.requests, 'post', side_effect=post):
            self.assertIsNone(overpass.execute_overpass_query('q1', timeout=5, max_mirrors=2).error)
            overpass.execute_overpass_query('q2', timeout=5, max_mirrors=2)
        self.assertEqual(calls, [overpass.OVERPASS_URLS[0], overpass.OVERPASS_URLS[1], overpass.OVERPASS_URLS[1]])

    def test_timeout_is_a_total_budget_across_mirrors(self):
        with patch.object(overpass.requests, 'post', side_effect=requests.exceptions.ConnectTimeout('x')) as post:
            result = overpass.execute_overpass_query('q3', timeout=5, max_mirrors=3)
        self.assertTrue(result.error)
        for call in post.call_args_list:
            connect, read = call.kwargs['timeout']
            self.assertLessEqual(read, 5)

    def test_a_query_that_was_not_finished_is_not_remembered_as_nothing_found(self):
        unfinished = MagicMock(status_code=200, json=lambda: {'elements': [], 'remark': 'runtime error: timed out'})
        with patch.object(overpass.requests, 'post', return_value=unfinished):
            self.assertTrue(overpass.execute_overpass_query('q7', timeout=5).error)
        with patch.object(overpass.requests, 'post', side_effect=[unfinished, ok()]) as post:
            self.assertIsNone(overpass.execute_overpass_query('q7', timeout=5).error)
        self.assertEqual(post.call_count, 2)

    def test_all_mirrors_cooling_down_fails_fast(self):
        with patch.object(overpass.requests, 'post', side_effect=requests.exceptions.ConnectTimeout('x')):
            overpass.execute_overpass_query('q4', timeout=5)
        with patch.object(overpass.requests, 'post') as post:
            self.assertTrue(overpass.execute_overpass_query('q5', timeout=5).error)
        post.assert_not_called()

    @override_settings(OVERPASS_URL='http://overpass:8080/api/interpreter')
    def test_configured_endpoint_never_falls_back_to_public_mirrors(self):
        with patch.object(overpass.requests, 'post', side_effect=requests.exceptions.ConnectTimeout) as post:
            result = overpass.execute_overpass_query('q6')
        self.assertTrue(result.error)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], 'http://overpass:8080/api/interpreter')

    @override_settings(OVERPASS_URL='https://SECRET@host.example/v1/SECRET/interpreter?key=SECRET')
    def test_logs_name_the_host_and_failure_but_never_the_address(self):
        address = 'https://SECRET@host.example/v1/SECRET/interpreter?key=SECRET'
        unreadable = MagicMock(status_code=200)
        unreadable.json.side_effect = ValueError(address)
        cases = [
            ('500', {'return_value': MagicMock(status_code=500, text=address)}),
            ('ReadTimeout', {'side_effect': requests.exceptions.ReadTimeout(address)}),
            ('400', {'return_value': MagicMock(status_code=400, text=address)}),
            ('Invalid JSON', {'return_value': unreadable}),
        ]
        for expected, post in cases:
            with self.subTest(expected):
                overpass._mirror_unavailable_until.clear()
                with patch.object(overpass.requests, 'post', **post), self.assertLogs(overpass.logger) as logs:
                    overpass.execute_overpass_query(f'q-{expected}')
                output = '\n'.join(logs.output)
                self.assertIn('host.example', output)
                self.assertIn(expected, output)
                self.assertNotIn('SECRET', output)
