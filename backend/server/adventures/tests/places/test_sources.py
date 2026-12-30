"""What each source makes of its provider's answer."""

from unittest.mock import patch

import requests
from django.test import SimpleTestCase, override_settings

from adventures.providers import google as google_provider
from adventures.services.places.sources import google, osm
from adventures.services.places.categories import get_category
from core.results import ProviderResult


@override_settings(GOOGLE_MAPS_API_KEY='k')
class GoogleTests(SimpleTestCase):
    def place(self, **extra):
        base = {
            'id': 'abc',
            'displayName': {'text': 'Louvre'},
            'location': {'latitude': 48.86, 'longitude': 2.33},
            'types': ['museum'],
            'rating': 4.7,
            'userRatingCount': 1000,
            'businessStatus': 'OPERATIONAL',
            'priceLevel': 'PRICE_LEVEL_MODERATE',
            'photos': [{'name': 'places/abc/photos/1'}],
        }
        return {**base, **extra}

    def nearby(self, *places):
        with patch('adventures.providers.google.nearby_recommendations', return_value=ProviderResult(data=places)):
            return google.nearby(48.85, 2.29, 5000, get_category('culture'), 'en', top_up=False).data

    def test_parses_v1_place(self):
        [r] = self.nearby(self.place())
        self.assertEqual(r.id, 'google:abc')
        self.assertEqual(r.place_id, 'abc')
        self.assertEqual(r.price_level, 2)
        self.assertEqual(r.photos, ['/api/places/photo/?name=places%2Fabc%2Fphotos%2F1&size=800'])

    def test_drops_unusable_places(self):
        self.assertEqual(self.nearby(
            self.place(id=None),
            self.place(displayName=None),
            self.place(location={}),
            self.place(businessStatus='CLOSED_PERMANENTLY'),
            self.place(rating=2.1, userRatingCount=50),
        ), [])

    def test_keeps_low_rated_place_with_few_reviews(self):
        self.assertEqual(len(self.nearby(self.place(rating=2.5, userRatingCount=3))), 1)

    def test_legacy_photo_reference_and_int_price(self):
        [r] = self.nearby(self.place(priceLevel=3, photos=[{'photo_reference': 'ref'}]))
        self.assertEqual(r.price_level, 3)
        self.assertEqual(r.photos, ['/api/places/photo/?reference=ref&size=800'])

    def test_price_level_normalization(self):
        places = self.nearby(*(self.place(priceLevel=level) for level in ('PRICE_LEVEL_FREE', 'nonsense', None)))
        self.assertEqual([place.price_level for place in places], [0, None, None])

    def test_address_parts_without_a_plain_city(self):
        def part(kind, long, short=None):
            return {'types': [kind], 'long_name': long, 'short_name': short or long}

        parts = [
            part('sublocality_level_1', 'Harbourside'),
            part('postal_town', 'Bristol'),
            part('administrative_area_level_3', 'Bristol District'),
            part('administrative_area_level_1', 'England', 'ENG'),
            part('country', 'United Kingdom', 'GB'),
        ]
        answer = {'results': [{'types': ['route'], 'address_components': parts}]}
        with patch('adventures.providers.google.reverse_geocode', return_value=ProviderResult(data=answer)):
            found = google.address(51.45, -2.6, 'en').data.parts
        self.assertEqual(found, {
            'suburb': 'Harbourside', 'city': 'Bristol', 'municipality': 'Bristol District', 'state': 'England',
            'country': 'United Kingdom', 'ISO3166-1': 'GB', 'ISO3166-2-lvl1': 'GB-ENG',
        })


class GoogleProviderTests(SimpleTestCase):
    def test_an_answer_that_is_not_json_is_an_error(self):
        page = requests.Response()
        page.status_code, page._content = 200, b'<html>no</html>'
        with patch('requests.Session.request', return_value=page):
            for answer in (
                google_provider.search_places('louvre', 'k'),
                google_provider.fetch_place_details('abc', 'k'),
                google_provider.nearby_recommendations(48.0, 2.0, 500, 'k', ['cafe']),
                google_provider.reverse_geocode(48.0, 2.0, 'k'),
            ):
                self.assertTrue(answer.error)


class OpenStreetMapTests(SimpleTestCase):
    def nearby(self, *elements):
        answer = ProviderResult(data={'elements': elements})
        with patch('adventures.providers.overpass.execute_overpass_query', return_value=answer):
            return osm.nearby(48.85, 2.29, 5000, get_category('culture'), 'en', top_up=False).data

    def test_node_way_and_relation(self):
        results = self.nearby(
            {'type': 'node', 'id': 1, 'lat': 48.0, 'lon': 2.0, 'tags': {'name': 'A', 'tourism': 'museum', 'wikidata': 'Q1'}},
            {'type': 'way', 'id': 2, 'center': {'lat': 0.0, 'lon': 0.0}, 'tags': {'name': 'B', 'leisure': 'park'}},
            {'type': 'relation', 'id': 3, 'center': {'lat': 1, 'lon': 1}, 'tags': {'official_name': 'C', 'amenity': 'cafe'}},
        )
        self.assertEqual([r.id for r in results], ['osm:node:1', 'osm:way:2', 'osm:relation:3'])
        self.assertTrue(results[0].is_verified)
        # A way centered on 0,0 keeps its coordinates instead of being dropped as falsy.
        self.assertEqual(results[1].lat, 0.0)

    def test_a_search_tells_which_object_it_found(self):
        answer = ProviderResult(data=[{'name': 'Louvre', 'osm_type': 'way', 'osm_id': 123}, {'name': 'Postcode'}])
        with patch('adventures.providers.nominatim.search_places', return_value=answer):
            places = osm.search('Louvre', 20, 'en').data
        self.assertEqual([place.osm_id for place in places], ['way/123', None])

    def test_filters(self):
        self.assertEqual(self.nearby(
            {'type': 'node', 'id': 1, 'lat': 1, 'lon': 1, 'tags': {'tourism': 'museum'}},
            {'type': 'node', 'id': 2, 'lat': 1, 'lon': 1, 'tags': {'name': 'X'}},
            {'type': 'node', 'id': 3, 'lat': 1, 'lon': 1, 'tags': {'name': 'X', 'tourism': 'hotel', 'disused': 'yes'}},
            {'type': 'node', 'id': 4, 'tags': {'name': 'X', 'tourism': 'hotel'}},
            {'type': 'other', 'id': 5},
        ), [])

    def test_address_and_image(self):
        [r] = self.nearby({'type': 'node', 'id': 1, 'lat': 1, 'lon': 1, 'tags': {
            'name': 'X', 'tourism': 'hotel', 'addr:street': 'Main', 'addr:housenumber': '5', 'addr:city': 'Town',
            'image': 'https://img/x.jpg'}})
        self.assertEqual(r.address, 'Main 5, Town')
        # Nothing tells whose photo that is.
        self.assertEqual((r.photos, r.commons_file), ([], None))

    def test_a_photo_on_commons(self):
        for tags in (
            {'image': 'http://commons.wikimedia.org/wiki/File:A_b.jpg'},
            {'wikimedia_commons': 'File:A b.jpg', 'image': 'https://img/x.jpg'},
            {'wikimedia_commons': 'Category:A', 'image': 'https://upload.wikimedia.org/wikipedia/commons/a/ab/A_b.jpg'},
        ):
            [found] = self.nearby({'type': 'node', 'id': 1, 'lat': 1, 'lon': 1, 'tags': {'name': 'X', 'tourism': 'museum', **tags}})
            self.assertEqual(found.commons_file, 'A b.jpg')

    def test_query_uses_every_selector_and_rounds_coordinates(self):
        query = osm.overpass_query(get_category('culture'), 48.123456, 2.987654, 3000)
        self.assertIn('(around:3000,48.1235,2.9877)', query)
        self.assertIn('["tourism"~"^(museum|gallery)$"]', query)
        self.assertIn('["amenity"~"^(theatre|arts_centre)$"]', query)

    def test_attractions_include_the_parks_and_museums_that_are_in_wikidata(self):
        query = osm.overpass_query(get_category('attractions'), 48.1, 2.9, 3000)
        self.assertIn('["leisure"~"^(park|stadium)$"]["wikidata"](around', query)
        self.assertIn('["tourism"~"^(attraction|viewpoint)$"](around', query)

    def test_radius_is_capped(self):
        self.assertIn('around:10000,', osm.overpass_query(get_category('food'), 1, 1, 50000))
