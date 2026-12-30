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
        self.near = self.enterContext(patch('adventures.providers.wikipedia.fetch_located_near', return_value=[]))
        self.item = self.enterContext(patch('adventures.providers.wikipedia.fetch_item', return_value=None))
        self.summary = self.enterContext(patch(
            'adventures.providers.wikipedia.fetch_summary',
            side_effect=lambda title, site, exact: ProviderResult(data=f'{site}: {title}'),
        ))

    def found(self, tags):
        self.overpass.return_value = ProviderResult(data={'elements': [{'type': 'way', 'id': 1, 'lat': 48.86, 'lon': 2.33, 'tags': tags}]})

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

    def test_a_sight_that_is_not_linked_gets_the_article_of_its_name_on_the_spot(self):
        self.near.return_value = [
            {'title': title, 'lat': 48.86, 'lon': 2.33, 'wikidata': item}
            for title, item in (('Louvre Pyramid', 'Q2'), ('Louvre, Paris', 'Q1'))
        ]
        for tags, photos in (
            ({'name': 'Louvre', 'tourism': 'museum'}, [PHOTO]), ({'name': 'Musée', 'name:en': 'The Louvre'}, [PHOTO]),
            ({'name': 'Café du Louvre', 'tourism': 'museum'}, []), ({'name': 'Louvre', 'tourism': 'hotel'}, []),
            ({'name': 'Louvre', 'public_transport': 'platform'}, []),
        ):
            with self.subTest(tags):
                cache.clear()
                way = {'type': 'way', 'id': 1, 'center': {'lat': 48.8607, 'lon': 2.3377}, 'tags': tags}
                self.overpass.return_value = ProviderResult(data={'elements': [way]})
                body = self.details().json()
                self.assertEqual((body['photos'], body['description']), (photos, 'en: Louvre, Paris' if photos else None))
        self.assertEqual(self.near.call_args.args, (48.8607, 2.3377, 1000, 'en'))

    def test_only_the_very_name_counts_further_away(self):
        for title, lat, photos in (
            ('Hamilton Pool Preserve', 30.348, [PHOTO]),
            ('Hamilton Pool Nature Preserve', 30.343, [PHOTO]), ('Hamilton Pool Nature Preserve', 30.348, []),
        ):
            with self.subTest(title, lat=lat):
                cache.clear()
                self.near.return_value = [{'title': title, 'lat': lat, 'lon': -98.13, 'wikidata': 'Q1'}]
                way = {'type': 'way', 'id': 1, 'lat': 30.343, 'lon': -98.13, 'tags': {'name': 'Hamilton Pool Preserve'}}
                self.overpass.return_value = ProviderResult(data={'elements': [way]})
                self.assertEqual(self.details().json()['photos'], photos)

    def test_a_place_that_only_names_its_article_gets_the_photo_of_its_item(self):
        self.item.return_value = 'Q1'
        # A bridge is a road as well.
        self.found({'name': 'Louvre', 'highway': 'trunk', 'wikipedia': 'fr:Musée du Louvre'})
        self.assertEqual(self.details().json()['photos'], [PHOTO])
        self.item.assert_called_once_with('Musée du Louvre', 'fr')

    def test_wikipedia_failing_leaves_the_rest(self):
        self.near.side_effect = OSError('down')
        way = {'type': 'way', 'id': 1, 'lat': 48.86, 'lon': 2.33, 'tags': {'name': 'Louvre', 'phone': '1'}}
        self.overpass.return_value = ProviderResult(data={'elements': [way]})
        with self.assertLogs('adventures', 'ERROR'):
            self.assertEqual(self.details().json()['phone_number'], '1')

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

    def test_a_place_from_a_search_keeps_its_own_names(self):
        raw = {
            'osm_type': 'way', 'osm_id': 1, 'name': 'Der Louvre', 'category': 'tourism', 'type': 'museum',
            'namedetails': {'name': 'Louvre', 'name:en': 'The Louvre'},
        }
        with patch('adventures.providers.nominatim.search_places', return_value=ProviderResult(data=[raw])):
            engine.search('louvre', language='de')
        place = osm.by_osm_id('way/1')
        self.assertEqual((place.name, place.other_names), ('Louvre', ['The Louvre']))

    def test_the_object_of_an_item_has_its_position_whatever_it_is(self):
        self.found({'name': 'Gare', 'railway': 'station', 'wikidata': 'Q1'})
        place = osm.by_wikidata('Q1', 48.86, 2.33, 2000)
        self.assertEqual((place.osm_id, place.name, place.lat, place.lon), ('way/1', 'Gare', 48.86, 2.33))
        self.overpass.return_value = ProviderResult(data={'elements': []})
        self.assertIsNone(osm.by_wikidata('Q2', 48.86, 2.33, 2000))

    def test_a_quick_add_gets_the_description(self):
        place = {'name': 'Louvre', 'latitude': 48.86, 'longitude': 2.33, 'osm_id': 'way/1'}
        with patch('adventures.services.quick_add.lookup_reverse_geocode', return_value={}):
            added = self.client.post('/api/locations/quick-add/', place, format='json')
            self.assertEqual(added.status_code, 201, added.content)
            self.assertIn('Louvre, Paris', added.json()['description'])
            self.overpass.reset_mock()
            self.client.post('/api/locations/quick-add/', {**place, 'description': 'Mine'}, format='json')
        self.overpass.assert_not_called()
