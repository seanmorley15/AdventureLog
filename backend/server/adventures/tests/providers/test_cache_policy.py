"""Provider terms: Google results are never cached; OpenStreetMap lookups share one cache time."""

from unittest.mock import MagicMock, call, patch

from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from adventures.providers import nominatim, overpass

LOCMEM = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache', 'LOCATION': 'cache-policy'}}


def ok(json):
    response = MagicMock(status_code=200)
    response.json.return_value = json
    response.raise_for_status.return_value = None
    return response


@override_settings(CACHES=LOCMEM)
class GoogleIsNeverCachedTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_recommendations(self):
        from adventures.providers import google

        with patch.object(google.http, 'post', return_value=ok({'places': [{'id': 'x'}]})) as post:
            google.nearby_recommendations(1.0, 2.0, 500, 'key', ['cafe'])
            google.nearby_recommendations(1.0, 2.0, 500, 'key', ['cafe'])
        self.assertEqual(post.call_count, 2)

    def test_place_search_and_details(self):
        from adventures.providers import google

        with patch.object(google.http, 'post', return_value=ok({'places': [{'id': 'x'}]})) as post:
            google.search_places('louvre', 'key')
            google.search_places('louvre', 'key')
        with patch.object(google.http, 'get', return_value=ok({'id': 'x'})) as get:
            google.fetch_place_details('x', 'key')
            google.fetch_place_details('x', 'key')
        self.assertEqual((post.call_count, get.call_count), (2, 2))

    def test_reverse_geocode(self):
        from adventures.providers import google

        payload = {'status': 'OK', 'results': [{'formatted_address': 'Paris'}]}
        with patch.object(google.http, 'get', return_value=ok(payload)) as get:
            google.reverse_geocode(48.0, 2.0, 'key')
            google.reverse_geocode(48.0, 2.0, 'key')
        self.assertEqual(get.call_count, 2)


@override_settings(CACHES=LOCMEM, NOMINATIM_BASE_URL='', OVERPASS_URL='')
class OsmCacheTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        # Another test may have left a mirror marked as down.
        overpass._mirror_unavailable_until.clear()

    def test_every_osm_lookup_uses_the_one_setting(self):
        self.assertEqual(settings.OSM_CACHE_TIMEOUT, 60 * 60 * 24)
        for module in (nominatim, overpass):
            self.assertEqual(module.OSM_CACHE_TIMEOUT, settings.OSM_CACHE_TIMEOUT, module.__name__)

    def test_overpass_answers_are_reused_including_empty_ones(self):
        with patch.object(overpass.http, 'post', return_value=ok({'elements': []})) as post, \
                patch('core.cache.set_cached', wraps=__import__('core.cache', fromlist=['set_cached']).set_cached) as stored:
            overpass.execute_overpass_query('[out:json];node(1);out;')
            overpass.execute_overpass_query('[out:json];node(1);out;')
        self.assertEqual(post.call_count, 1)
        self.assertEqual(stored.call_args.kwargs['timeout'], 60 * 60 * 24)

    def test_place_search_uses_and_caches_each_nominatim_endpoint(self):
        public = [{'display_name': 'Public'}]
        custom = [{'display_name': 'Custom'}]
        with patch.object(nominatim.http, 'get', side_effect=[ok(public), ok(custom)]) as get:
            self.assertEqual(nominatim.search_places('Prague').data, public)
            with self.settings(NOMINATIM_BASE_URL='http://nominatim:8080/geocoding/'):
                self.assertEqual(nominatim.search_places('Prague').data, custom)
                self.assertEqual(nominatim.search_places('Prague').data, custom)
            self.assertEqual(nominatim.search_places('Prague').data, public)

        self.assertEqual([request.args[0] for request in get.call_args_list], [
            'https://nominatim.openstreetmap.org/search',
            'http://nominatim:8080/geocoding/search',
        ])

    def test_reverse_geocoding_uses_and_probes_each_nominatim_endpoint(self):
        public = {'display_name': 'Public'}
        custom = {'display_name': 'Custom'}
        with patch.object(nominatim, 'is_resolvable', return_value=True) as resolvable, \
                patch.object(nominatim.http, 'get', side_effect=[ok(public), ok(custom)]) as get:
            self.assertEqual(nominatim.reverse_geocode(50, 14).data, public)
            with self.settings(NOMINATIM_BASE_URL='http://nominatim:8080/geocoding/'):
                self.assertEqual(nominatim.reverse_geocode(50, 14).data, custom)
                self.assertEqual(nominatim.reverse_geocode(50, 14).data, custom)
            self.assertEqual(nominatim.reverse_geocode(50, 14).data, public)

        self.assertEqual(resolvable.call_args_list, [call('nominatim.openstreetmap.org'), call('nominatim')])
        self.assertEqual([request.args[0] for request in get.call_args_list], [
            'https://nominatim.openstreetmap.org/reverse',
            'http://nominatim:8080/geocoding/reverse',
        ])

    def test_recommendations_use_and_cache_each_overpass_endpoint(self):
        query = '[out:json];node(1);out;'
        public = {'elements': [{'id': 1}]}
        custom = {'elements': [{'id': 2}]}
        other = {'elements': [{'id': 3}]}
        with patch.object(overpass.http, 'post', side_effect=[ok(public), ok(custom), ok(other)]) as post:
            self.assertEqual(overpass.execute_overpass_query(query).data, public)
            with self.settings(OVERPASS_URL='http://overpass:8080/custom/api/interpreter'):
                self.assertEqual(overpass.execute_overpass_query(query).data, custom)
                self.assertEqual(overpass.execute_overpass_query(query).data, custom)
            with self.settings(OVERPASS_URL='http://overpass:8080/Custom/api/interpreter'):
                self.assertEqual(overpass.execute_overpass_query(query).data, other)
            self.assertEqual(overpass.execute_overpass_query(query).data, public)

        self.assertEqual([request.args[0] for request in post.call_args_list], [
            'https://overpass-api.de/api/interpreter',
            'http://overpass:8080/custom/api/interpreter',
            'http://overpass:8080/Custom/api/interpreter',
        ])


@override_settings(CACHES=LOCMEM)
class NominatimTurnTests(SimpleTestCase):
    """OpenStreetMap allows one request a second from everyone on this server together."""

    def waits(self, address):
        cache.clear()
        with patch.object(nominatim.http, 'get', return_value=ok([])), patch.object(nominatim, 'time') as clock, \
                self.settings(NOMINATIM_BASE_URL=address):
            clock.time.side_effect = [100.2, 100.7, 101.0]
            nominatim.search_places('Prague')
            nominatim.search_places('Brno')
        return [round(call.args[0], 1) for call in clock.sleep.call_args_list]

    def test_only_the_public_server_is_asked_once_a_second(self):
        self.assertEqual(self.waits(''), [0.3])
        self.assertEqual(self.waits('http://nominatim:8080'), [])
