"""Searches and points looked up with a Photon server."""

from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings

from adventures.providers import photon
from adventures.services.places import engine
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
        self.get = self.enterContext(patch('requests.get', side_effect=self.answer))
        self.post = self.enterContext(patch('requests.post', side_effect=AssertionError('asked another service')))
        self.reply = Mock(status_code=200)
        self.article = self.enterContext(patch('adventures.providers.wikipedia.fetch_page', return_value=None))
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

    def test_the_place_an_abbreviation_stands_for_is_on_top(self):
        named = {'eiffel tower': 'Eiffel Tower', 'uconn': 'UConn Forest', 'university of connecticut': 'University of Connecticut'}

        def answer(url, params, **kwargs):
            self.found(feature(osm_type='W', osm_id=len(params['q']), name=named[params['q'].lower()]))
            return self.reply

        self.get.side_effect = answer
        self.article.return_value = {'title': 'University of Connecticut', 'pageid': 1}
        self.assertEqual([p.name for p in engine.search('uconn').places], ['University of Connecticut', 'UConn Forest'])
        typed = engine.search('uconn', typing=True)
        self.assertEqual(([p.name for p in typed.places], typed.more), (['UConn Forest'], True))
        # What it leads to is another place, a list of meanings, or nothing.
        named['university of connecticut'] = 'Connecticut Avenue'
        for page in (
            {'title': 'University of Connecticut'}, {'title': 'Uconn', 'missing': ''},
            {'title': 'Connecticut Avenue', 'pageprops': {'disambiguation': ''}},
        ):
            cache.clear()
            self.article.return_value = page
            self.assertEqual([p.name for p in engine.search('uconn').places], ['UConn Forest'])
        self.article.reset_mock()
        engine.search('eiffel tower')
        self.assertFalse(engine.search('eiffel tower', typing=True).more)
        self.article.assert_not_called()

    @override_settings(NOMINATIM_BASE_URL='http://nominatim')
    def test_nominatim_beside_it_is_asked_on_enter_only(self):
        full = {'osm_type': 'relation', 'osm_id': 1, 'name': 'University of Connecticut', 'lat': '41.8', 'lon': '-72.2'}
        same = {'osm_type': 'way', 'osm_id': 5013364, 'name': 'Tour Eiffel', 'lat': '48.9', 'lon': '2.3'}
        with patch('adventures.providers.nominatim.search_places', return_value=ProviderResult(data=[full, same])) as nominatim:
            self.assertEqual(len(engine.search('uconn', typing=True).places), 1)
            nominatim.assert_not_called()
            found = engine.search('uconn')
        self.assertEqual([p.name for p in found.places], ['University of Connecticut', 'Eiffel Tower'])
        self.article.assert_not_called()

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
