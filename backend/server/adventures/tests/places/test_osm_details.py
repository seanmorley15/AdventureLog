"""What is known about a place on the map, asked for by its OpenStreetMap id."""

from unittest.mock import patch

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from adventures.services.places import engine
from adventures.services.places.sources import osm
from core.results import ProviderResult
from core.testing import make_user

PHOTO = 'https://thumb/Louvre.jpg'
CREDIT = {'author': 'Ana', 'license': 'CC BY 4.0', 'license_url': '', 'page_url': 'https://commons/File:Louvre.jpg'}
TAGS = {'name': 'Louvre', 'wikidata': 'Q1', 'opening_hours': 'Mo 09:00-18:00', 'note': 'check the entrance'}


@override_settings(GOOGLE_MAPS_API_KEY='', PHOTON_URL='')
class OsmDetailsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_authenticate(make_user('reader'))
        self.overpass = self.enterContext(patch('adventures.providers.overpass.execute_overpass_query'))
        self.found(TAGS)
        self.articles = {'en': 'Louvre, Paris', 'de': 'Louvre (Paris)'}
        self.enterContext(patch('adventures.providers.wikimedia.fetch_entities', side_effect=lambda ids: {
            id: {'image': 'Louvre.jpg', 'website': 'https://louvre.example', 'articles': self.articles} for id in ids
        }))
        self.enterContext(patch('adventures.providers.wikimedia.fetch_photos', side_effect=lambda names: {
            name: {'url': PHOTO, 'credit': CREDIT} for name in names
        }))
        self.summary = self.enterContext(patch(
            'adventures.providers.wikipedia.fetch_summary',
            side_effect=lambda title, site, exact: ProviderResult(data=f'{site}: {title}'),
        ))

    def found(self, tags):
        self.overpass.return_value = ProviderResult(data={'elements': [{'type': 'way', 'id': 1, 'tags': tags}]})

    def details(self, **params):
        return self.client.get('/api/places/details/', params or {'osm_id': 'way/1'})

    def test_everything_about_a_place(self):
        body = self.details(osm_id='way/1', lang='de').json()
        self.assertEqual(
            {key: body[key] for key in ('name', 'website', 'opening_hours', 'photos', 'photo_credits', 'description', 'source')},
            {
                'name': 'Louvre', 'website': 'https://louvre.example', 'opening_hours': ['Mo 09:00-18:00'], 'photos': [PHOTO],
                'photo_credits': {PHOTO: CREDIT}, 'description': 'de: Louvre (Paris)', 'source': 'wikipedia',
            },
        )
        self.assertIn('way(1);', self.overpass.call_args.args[0])

    def test_the_article_is_the_one_linked_or_none(self):
        self.assertEqual(self.details(osm_id='way/1', lang='sv').json()['description'], 'en: Louvre, Paris')
        self.articles = {'fr': 'Louvre'}
        body = self.details(osm_id='way/1', lang='sv').json()
        self.assertEqual((body['description'], body['source'], body['photos']), (None, None, [PHOTO]))

    def test_a_place_that_only_names_its_article(self):
        self.found({'name': 'Louvre', 'wikipedia': 'en:Louvre', 'description': 'A museum.'})
        body = self.details().json()
        self.assertEqual(body['description'], 'A museum.\n\n### Background\n\nen: Louvre')
        self.assertEqual(body['source'], 'osm+wikipedia')

    def test_an_article_is_not_taken_when_the_item_is_not_about_the_place(self):
        self.articles = {}
        self.found({**TAGS, 'wikipedia': 'en:Allen Ginsberg'})
        self.assertIsNone(self.details().json()['description'])

    def test_which_ids_are_taken(self):
        for params in ({'name': 'x'}, {'osm_id': 'way/1', 'place_id': 'g'}, {'osm_id': 'way/1);node(2'}, {'osm_id': 'Q1'}):
            self.assertEqual(self.details(**params).status_code, 400, params)
        self.assertIsNone(osm.by_osm_id('way/1);node(2'))
        self.overpass.assert_not_called()

    def test_a_place_that_is_gone(self):
        self.overpass.return_value = ProviderResult(data={'elements': []})
        self.assertEqual(self.details().status_code, 502)

    def test_a_place_from_a_search_is_not_asked_for_again(self):
        raw = {
            'osm_type': 'way', 'osm_id': 1, 'name': 'Louvre', 'category': 'tourism', 'type': 'museum',
            'extratags': {'wikidata': 'Q1', 'website': 'javascript:alert(1)'},
        }
        with patch('adventures.providers.nominatim.search_places', return_value=ProviderResult(data=[raw, {'name': 'x'}])):
            engine.search('louvre')
        body = self.details().json()
        self.assertEqual((body['photos'], body['types'], body['website']), ([PHOTO], ['museum'], 'https://louvre.example'))
        self.overpass.assert_not_called()

    def test_a_quick_add_gets_the_description(self):
        place = {'name': 'Louvre', 'latitude': 48.86, 'longitude': 2.33, 'osm_id': 'way/1'}
        with patch('adventures.services.quick_add.lookup_reverse_geocode', return_value={}):
            added = self.client.post('/api/locations/quick-add/', place, format='json')
            self.assertEqual(added.status_code, 201, added.content)
            self.assertIn('Louvre, Paris', added.json()['description'])
            self.overpass.reset_mock()
            self.client.post('/api/locations/quick-add/', {**place, 'description': 'Mine'}, format='json')
        self.overpass.assert_not_called()
