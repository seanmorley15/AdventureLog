from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from adventures.services.geocoding.naming import extract_osm_location_name, osm_street_address
from adventures.services.places import engine
from adventures.services.places.sources.osm import place_at
from core.results import ProviderResult

LAT, LON = 41.7626, -72.7387


def _google(name, lat=LAT, lon=LON, reviews=0):
    return {
        'id': f'{name}-{lat}', 'displayName': {'text': name}, 'location': {'latitude': lat, 'longitude': lon},
        'userRatingCount': reviews, 'photos': [{'name': f'places/{name}/photos/1'}],
    }


def _osm(name, category='shop', **extra):
    return {'name': name, 'category': category, 'namedetails': {'name': name}, **extra}


class PlaceAtPointTests(SimpleTestCase):
    def find(self, osm=None, nearby=(), search=(), key='key', language=None):
        path = 'adventures.providers.google.'
        with override_settings(GOOGLE_MAPS_API_KEY=key), \
                patch(path + 'search_nearby', return_value=ProviderResult(data=list(nearby))), \
                patch(path + 'search_places', return_value=ProviderResult(data=list(search))) as self.search:
            return engine.at(LAT, LON, clicked=place_at(osm, LAT, LON, language), language=language)

    def test_the_place_clicked_gets_its_own_photos_not_those_of_a_neighbor(self):
        place = self.find(_osm('Verizon'), nearby=[_google('Town Hall', reviews=900), _google('Verizon Store')])

        self.assertEqual(place.name, 'Verizon')
        self.assertIn('Verizon', place.photos[0])

    def test_a_namesake_in_another_town_is_another_place(self):
        place = self.find(_osm('Verizon'), search=[_google('Verizon', 41.7136, -72.6084)])

        self.assertEqual((place.name, place.photos), ('Verizon', []))

    def test_a_park_is_found_from_anywhere_in_it(self):
        place = self.find(_osm('Elizabeth Park', 'leisure'), search=[_google('Elizabeth Park', LAT + 0.004)])

        self.assertTrue(place.photos)
        self.assertEqual(self.search.call_args.kwargs['near'], (LAT, LON))

    def test_on_a_street_the_best_known_place_there_is_taken(self):
        street = _osm('Farmington Avenue', 'highway')
        nearby = [_google('12 Main Street', reviews=10), _google('Kiosk', reviews=2), _google('Museum', LAT + 0.0002, reviews=5000)]

        self.assertEqual(self.find(street, nearby).name, 'Museum')
        self.assertIsNone(self.find(street))

    def test_something_osm_only_has_further_away_is_not_at_the_point(self):
        away = _osm('Cafe', boundingbox=['41.7700', '41.7701', '-72.7400', '-72.7399'])

        self.assertIsNone(self.find(away, key=None))

    def test_without_google_osm_gives_the_name_and_website(self):
        place = self.find(_osm('Cafe', extratags={'website': 'https://cafe.example'}), key=None)

        self.assertEqual((place.name, place.website, place.photos), ('Cafe', 'https://cafe.example', []))


class OsmTextTests(SimpleTestCase):
    def test_a_place_keeps_its_name_in_the_readers_language_or_its_own(self):
        data = {'name': 'Tokyo Tower', 'namedetails': {'name': '東京タワー', 'name:de': 'Tokioter Turm'}}

        names = [extract_osm_location_name(data, language) for language in ('en-us', 'de', 'fr')]
        self.assertEqual(names, ['Tokyo Tower', 'Tokioter Turm', '東京タワー'])

    def test_a_spot_without_a_name_is_called_after_its_street(self):
        data = {'name': '', 'display_name': 'Piazza del Colosseo, Celio, 00184, Italy', 'address': {'road': 'Piazza del Colosseo'}}

        self.assertEqual(extract_osm_location_name(data), 'Piazza del Colosseo')

    def test_a_street_address_needs_a_street(self):
        address = {'house_number': '29', 'road': 'South Main Street', 'postcode': '06107', 'town': 'West Hartford', 'country': 'United States'}

        self.assertEqual(osm_street_address(address), '29 South Main Street, 06107 West Hartford, United States')
        self.assertIsNone(osm_street_address({'town': 'West Hartford'}))
