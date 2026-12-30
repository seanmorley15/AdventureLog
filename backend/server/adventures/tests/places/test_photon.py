"""Searches and points looked up with a Photon server."""

from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from adventures.providers import photon
from adventures.services.places import engine
from adventures.services.places.model import Place
from core.errors import ServiceError
from core.geo import make_point
from core.results import ProviderResult
from core.testing import make_user
from worldtravel.models import City, Country, Region

HERE = (48.8584, 2.2945)
EIFFEL_TOWER = {
    'osm_type': 'W', 'osm_id': 5013364, 'osm_key': 'man_made', 'osm_value': 'tower', 'type': 'house',
    'name': 'Eiffel Tower', 'housenumber': '5', 'street': 'Avenue Anatole France', 'postcode': '75007',
    'district': '7th Arrondissement', 'city': 'Paris', 'state': 'Ile-de-France', 'country': 'France',
    'countrycode': 'FR', 'extent': [2.2933084, 48.8590453, 2.2956897, 48.8574753],
}


def feature(lat=HERE[0], lon=HERE[1], **properties):
    return {'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}, 'properties': properties}


# Google has a key too, to show that it is not asked.
@override_settings(PHOTON_URL='http://photon:2322/', GOOGLE_MAPS_API_KEY='k')
class PhotonTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user('photon')
        country = Country.objects.create(name='France', country_code='FR', coordinates=make_point(2.2, 46.2))
        region = Region.objects.create(id='FR-IDF', name='Ile-de-France', country=country)
        cls.city = City.objects.create(id='FR-IDF-1', name='Paris', region=region)

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(self.user)
        # One stand-in for every provider's requests: a call to another server fails the test.
        self.get = self.enterContext(patch('core.http.get', side_effect=self.answer))
        self.post = self.enterContext(patch('core.http.post', side_effect=AssertionError('asked another service')))
        self.reply = Mock(status_code=200)
        self.linked = self.enterContext(patch('adventures.services.places.sources.osm.by_wikidata', return_value=None))
        self.titled = self.enterContext(patch('adventures.providers.wikipedia.fetch_located', return_value=[]))
        self.guessed = self.enterContext(patch('adventures.providers.wikipedia.search_located', return_value=[]))
        self.found(feature(**EIFFEL_TOWER))

    def answer(self, url, **kwargs):
        self.assertIn('/photon', url)
        return self.reply

    def found(self, *features):
        self.reply.json.return_value = {'features': list(features)}

    def locate(self, lat=HERE[0], lon=HERE[1], **options):
        return engine.locate(lat, lon, self.user, **options)

    def test_search(self):
        self.found(
            # The same object twice, once for each of its categories.
            feature(**EIFFEL_TOWER), feature(**{**EIFFEL_TOWER, 'osm_key': 'tourism'}),
            feature(housenumber='10', street='Rue de Rivoli', city='Paris', countrycode='FR'),
        )
        body = self.client.get('/api/places/search/', {'q': 'eifel towr', 'lang': 'pt_BR'}).json()
        self.assertEqual((body['provider_used'], body['providers_attempted']), ('photon', ['photon']))
        tower, address = body['results']
        self.assertEqual((tower['name'], tower['osm_id'], tower['provider']), ('Eiffel Tower', 'way/5013364', 'photon'))
        self.assertEqual(address['name'], '10 Rue de Rivoli')
        self.assertEqual(address['display_name'], '10 Rue de Rivoli, Paris')
        self.assertIsNone(address['osm_id'])
        call = self.get.call_args
        self.assertEqual(call.args[0], 'http://photon:2322/api')
        # Photon refuses a language it does not know in the address, and copes with it in the header.
        self.assertEqual(call.kwargs['params'], {'q': 'eifel towr', 'limit': 20})
        self.assertEqual(call.kwargs['headers']['Accept-Language'], 'pt-BR')

    def test_a_search_prefers_what_is_where_someone_looks(self):
        self.client.get('/api/places/search/', {'q': 'city hall', 'lat': 39.73921, 'lon': -104.99029})
        params = self.get.call_args.kwargs['params']
        self.assertEqual((params['lat'], params['lon']), (39.74, -104.99))
        # Another place has other answers, and half a point is none.
        self.client.get('/api/places/search/', {'q': 'city hall', 'lat': 48.86})
        self.assertNotIn('lat', self.get.call_args.kwargs['params'])
        self.assertEqual(self.get.call_count, 2)
        self.assertEqual(self.client.get('/api/places/search/', {'q': 'city hall', 'lat': 91, 'lon': 0}).status_code, 400)

    def well_known(self, title, lat=HERE[0], lon=HERE[1]):
        """What Wikipedia has, and a Photon that finds "UConn Forest" for anything but that title."""
        def answer(url, params, **kwargs):
            asked_for = title if params['q'] == title else 'UConn Forest'
            self.found(feature(osm_type='W', osm_id=1 if asked_for == title else 2, name=asked_for))
            return self.reply

        self.get.side_effect = answer
        return [{'title': title, 'lat': lat, 'lon': lon, 'wikidata': 'Q1'}]

    def names(self, query, **options):
        return [place.name for place in engine.search(query, **options).places]

    def test_what_a_text_stands_for_is_on_top(self):
        self.titled.return_value = self.well_known('University of Connecticut')
        self.assertEqual(self.names('uconn'), ['University of Connecticut', 'UConn Forest'])
        self.assertEqual(self.titled.call_args.args, (['uconn', 'UCONN'], 'en'))
        self.guessed.assert_not_called()
        # While typing it is only promised.
        typed = engine.search('uconn', typing=True)
        self.assertEqual(([p.name for p in typed.places], typed.more), (['UConn Forest'], True))
        # Nor is what only happens to be where a large place has its middle.
        cache.clear()
        texas = [feature(name='Texas Street', osm_type='W', osm_id=1), feature(name='Texas', lat=HERE[0] + 1, osm_type='R', osm_id=2)]
        self.get.side_effect = self.answer
        self.found(texas[1], texas[0])
        self.titled.return_value = [{'title': 'Texas', 'lat': HERE[0], 'lon': HERE[1], 'wikidata': 'Q2'}]
        self.assertEqual(self.names('texas'), ['Texas', 'Texas Street'])
        # The one of that name is somewhere else.
        cache.clear()
        self.titled.return_value = self.well_known('University of Connecticut', lat=20.0)
        self.assertEqual(self.names('uconn'), ['UConn Forest'])

    def test_the_bus_stop_at_a_sight_comes_after_it(self):
        stop = feature(name='Pena Palace', osm_type='N', osm_id=1, osm_key='highway', osm_value='bus_stop')
        palace = feature(name='The Pena Palace', osm_type='W', osm_id=2, osm_key='historic', osm_value='castle')
        self.found(stop, palace)
        self.titled.return_value = [{'title': 'Pena Palace', 'lat': HERE[0], 'lon': HERE[1], 'wikidata': 'Q1'}]
        for options in ({}, {'typing': True}, {'near': HERE}):
            self.assertEqual(self.names('pena palace', **options), ['The Pena Palace', 'Pena Palace'])

    def test_a_place_the_map_has_in_its_own_language_only(self):
        self.titled.return_value = [{'title': 'Slovenian Alpine Museum', 'lat': 46.46, 'lon': 13.94, 'wikidata': 'Q1'}]
        self.linked.return_value = Place(name='Slovenski planinski muzej', lat=46.46, lon=13.94, osm_id='way/1', sources=['osm'])
        self.assertEqual(self.names('slovenian alpine museum'), ['Slovenian Alpine Museum', 'Eiffel Tower'])
        self.assertEqual(self.linked.call_args.args, ('Q1', 46.46, 13.94, 10000))
        # Its address comes from a search for that name.
        museum = feature(name='Slovenski planinski muzej', city='Kranjska Gora', osm_type='W', osm_id=1)
        self.get.side_effect = lambda url, params, **kwargs: (
            self.found(museum if params['q'] == 'Slovenski planinski muzej' else feature(**EIFFEL_TOWER)) or self.reply
        )
        cache.clear()
        top = engine.search('slovenian alpine museum').places[0]
        self.assertEqual((top.name, top.address), ('Slovenian Alpine Museum', 'Slovenski planinski muzej, Kranjska Gora'))
        self.get.side_effect = self.answer
        cache.clear()
        # Typed in that language, it is found as it is.
        self.found(feature(name='Alpski dom'), feature(name='Slovenski planinski muzej', osm_type='W', osm_id=1))
        self.assertEqual(self.names('slovenski planinski muzej'), ['Slovenski planinski muzej', 'Alpski dom'])

    def test_a_road_named_after_the_article_does_not_beat_what_was_typed(self):
        peak = feature(name='Spruce Knob', osm_type='N', osm_id=1, osm_key='natural', osm_value='peak')
        road = feature(name='Spruce Mountain Road', osm_type='W', osm_id=2, osm_key='highway', osm_value='residential')

        def answer(url, params, **kwargs):
            self.found(*((peak,) if params['q'] == 'spruce knob' else (road,)))
            return self.reply

        self.get.side_effect = answer
        self.titled.return_value = [{'title': 'Spruce Mountain (West Virginia)', 'lat': HERE[0], 'lon': HERE[1], 'wikidata': 'Q1'}]
        self.assertEqual(self.names('spruce knob'), ['Spruce Knob'])

    def test_a_typing_error_is_understood_and_a_guess_is_not_taken(self):
        for query, title, taken in (
            ('colloseum rome', 'Colosseum', True), ('eifel tower', 'Eiffel Tower', True),
            ('mansfeld conecticut', 'Mansfield, Connecticut', True),
            ('green tea house', 'Green Tree House', False), ('main street', 'Main Street Station', False),
            ('joes pizza new york', 'New York', False), ('uconn forest', 'Uconn Forest', False),
            ('uconn forest hall', 'Uconn Forests', True), ('forest uconn', 'Uconns', False),
        ):
            with self.subTest(query):
                cache.clear()
                self.guessed.return_value = self.well_known(title)
                self.assertEqual(title in self.names(query), taken)

    def test_the_place_of_that_name_where_someone_looks_comes_before_a_famous_one(self):
        self.titled.return_value = self.well_known('University of Connecticut')
        self.assertEqual(self.names('uconn forest', near=HERE), ['UConn Forest', 'University of Connecticut'])
        self.assertEqual(self.names('uconn forest', near=(20.0, 0.0)), ['University of Connecticut', 'UConn Forest'])

    def test_wikipedia_failing_changes_nothing_else(self):
        self.titled.side_effect = requests.Timeout('down')
        with self.assertLogs('adventures', 'ERROR'):
            found = engine.search('Paris')
        self.assertEqual((len(found.places), found.failed, found.more), (1, False, False))

    @override_settings(NOMINATIM_BASE_URL='http://nominatim')
    def test_nominatim_beside_it_is_asked_on_enter_only(self):
        full = {'osm_type': 'relation', 'osm_id': 1, 'name': 'University of Connecticut', 'lat': '41.8', 'lon': '-72.2'}
        same = {'osm_type': 'way', 'osm_id': 5013364, 'name': 'Tour Eiffel', 'lat': '48.9', 'lon': '2.3'}
        with patch('adventures.providers.nominatim.search_places', return_value=ProviderResult(data=[full, same])) as nominatim:
            self.assertEqual(len(engine.search('uconn', typing=True).places), 1)
            nominatim.assert_not_called()
            found = engine.search('uconn')
        self.assertEqual([p.name for p in found.places], ['University of Connecticut', 'Eiffel Tower'])

    def test_searching_for_coordinates_looks_at_the_point(self):
        [place] = engine.search('48.8584, 2.2945').places
        self.assertEqual(place.name, 'Eiffel Tower')
        self.assertEqual(self.get.call_args.args[0], 'http://photon:2322/reverse')

    def test_a_point_gives_the_area_the_address_and_the_place(self):
        area = self.locate()
        self.assertEqual((area['country_id'], area['region_id'], area['city_id']), ('FR', 'FR-IDF', self.city.id))
        self.assertEqual(area['address'], '5 Avenue Anatole France, 75007 Paris, France')
        self.assertEqual((area['provider'], area['location_name']), ('photon', 'Eiffel Tower'))
        self.assertEqual((area['place'].name, area['place'].osm_id), ('Eiffel Tower', 'way/5013364'))
        self.get.assert_called_once()

    def test_what_is_nearest_but_not_here_only_tells_the_area(self):
        stream = {'osm_key': 'waterway', 'type': 'other', 'name': 'Creek'}
        for metres, extra, name, on_the_spot in (
            (30, {'extent': None}, 'Eiffel Tower', True), (120, {'extent': None}, None, False),
            # The box around a line holds much that is not on it.
            (120, stream, None, False), (30, stream, 'Creek', False),
        ):
            with self.subTest(metres=metres, extra=extra):
                cache.clear()
                self.found(feature(lat=HERE[0] + metres / 111_000, **{**EIFFEL_TOWER, **extra}))
                area = self.locate()
                self.assertEqual(area['city_id'], self.city.id)
                self.assertEqual((area['location_name'], bool(area['place'])), (name, on_the_spot))
                self.assertEqual(bool(area['address']), bool(name))

    def test_a_large_place_is_here_all_over_its_grounds(self):
        self.found(feature(lat=48.0, lon=2.0, **EIFFEL_TOWER))
        self.assertEqual(self.locate()['place'].name, 'Eiffel Tower')

    def test_a_city_or_street_is_itself_part_of_the_address(self):
        for properties in ({'type': 'city', 'name': 'Paris'}, {'type': 'street', 'name': 'Rue Cler', 'city': 'Paris'}):
            with self.subTest(properties):
                cache.clear()
                self.found(feature(countrycode='FR', osm_key='place', **properties))
                area = self.locate()
                self.assertEqual((area['city_id'], area['place']), (self.city.id, None))

    def test_local_names_are_asked_for_when_the_english_ones_match_no_city(self):
        self.found(feature(city='Elsewhere', countrycode='FR', country='France'))
        self.locate()
        languages = [call.kwargs['headers'].get('Accept-Language') for call in self.get.call_args_list]
        self.assertEqual(languages, ['en', None])

    def test_nothing_there_is_not_an_outage(self):
        self.found()
        self.assertIsNone(self.locate())
        self.assertEqual(engine.search('nowhere').places, [])

    def test_a_failure_goes_to_no_other_service_and_is_tried_again(self):
        self.reply.status_code = 429
        with self.assertRaises(ServiceError):
            self.locate()
        self.reply.status_code = 200
        for broken in ({}, [], {'features': [{'geometry': None}]}, {'features': [feature() | {'geometry': {}}]}):
            self.reply.json.return_value = broken
            with self.subTest(broken), self.assertRaises(ServiceError):
                self.locate()
        self.get.side_effect = requests.Timeout('http://photon:2322/secret')
        self.assertEqual(engine.search('Paris').warnings, ['Photon service error'])
        self.get.side_effect = self.answer
        self.found(feature(lat=0, lon=0, **EIFFEL_TOWER))
        self.assertTrue(self.locate())

    @override_settings(INTEGRATIONS_ALLOW_PRIVATE_NETWORKS=False)
    def test_the_server_may_be_on_a_private_network(self):
        self.assertTrue(engine.search('Paris').places)
        self.assertFalse(self.get.call_args.kwargs['allow_redirects'])

    def test_answers_are_kept_per_server_and_language(self):
        for language in ('fr', 'fr', 'de'):
            photon.search_places('Tour', 20, language)
        with override_settings(PHOTON_URL='http://other/photon'):
            photon.search_places('Tour', 20, 'de')
        self.assertEqual(self.get.call_count, 3)

    def test_the_key_is_only_sent_encrypted(self):
        with override_settings(PHOTON_API_KEY='secret'):
            self.assertIn('HTTPS', photon.search_places('Paris', 20, 'en').error)
            self.get.assert_not_called()
            with override_settings(PHOTON_URL='https://example.org/photon'):
                self.assertTrue(photon.search_places('Paris', 20, 'en').data)
        self.assertEqual(self.get.call_args.kwargs['headers']['X-Api-Key'], 'secret')


class SearchAsYouTypeTests(TestCase):
    def test_only_off_on_the_public_nominatim_server(self):
        self.client.force_login(make_user('typist'))
        off = {'PHOTON_URL': '', 'GOOGLE_MAPS_API_KEY': '', 'NOMINATIM_BASE_URL': ''}
        for setting, address in (
            (None, None), ('PHOTON_URL', 'https://photon.example.org'), ('GOOGLE_MAPS_API_KEY', 'k'),
            ('NOMINATIM_BASE_URL', 'http://nominatim:8080'),
        ):
            with self.subTest(setting), override_settings(**{**off, **({setting: address} if setting else {})}):
                response = self.client.get('/api/integrations/')
                self.assertIs(response.json()['search_as_you_type'], setting is not None)
                self.assertIs(response.json()['photon'], setting == 'PHOTON_URL')
                self.assertNotContains(response, 'example.org')
        with override_settings(**{**off, 'NOMINATIM_BASE_URL': 'https://nominatim.openstreetmap.org/'}):
            self.assertFalse(self.client.get('/api/integrations/').json()['search_as_you_type'])
