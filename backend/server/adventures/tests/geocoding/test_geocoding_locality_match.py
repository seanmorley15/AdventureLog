from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from adventures.services.geocoding.matching import extract_iso_code
from core.geo import make_point
from users.models import CustomUser
from worldtravel.models import City, Country, Region


class LocalityMatchTests(TestCase):
    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='geo-user', email='geo-user@example.com', password='testpassword123'
        )
        country = Country.objects.create(name='France', country_code='FR')
        self.region = Region.objects.create(id='FR-IDF', name='Ile-de-France', country=country)
        self.other_region = Region.objects.create(id='FR-ARA', name='Auvergne-Rhone-Alpes', country=country)
        self.paris = City.objects.create(id='FR-IDF-1', name='Paris', region=self.region)
        self.versailles = City.objects.create(id='FR-IDF-2', name='Versailles', region=self.region)
        self.saint_etienne = City.objects.create(id='FR-ARA-1', name='Saint-Étienne', region=self.other_region)
        for index in range(30):
            City.objects.create(id=f'FR-IDF-x{index}', name=f'Filler {index}', region=self.region)

    def data(self, **address):
        return {'name': 'Somewhere', 'address': {'ISO3166-1': 'FR', 'ISO3166-2-lvl4': 'FR-IDF', **address}}

    def test_exact_name_matches(self):
        result = extract_iso_code(self.user, self.data(city='Paris'))

        self.assertEqual(result['city_id'], self.paris.id)
        self.assertEqual(result['region_id'], 'FR-IDF')

    def test_accents_and_punctuation_are_ignored(self):
        result = extract_iso_code(
            self.user,
            {'name': 'x', 'address': {'ISO3166-1': 'FR', 'ISO3166-2-lvl4': 'FR-ARA', 'city': 'saint etienne'}},
        )

        self.assertEqual(result['city_id'], self.saint_etienne.id)

    def test_partial_name_still_matches_as_a_last_resort(self):
        result = extract_iso_code(self.user, self.data(town='Versaill'))

        self.assertEqual(result['city_id'], self.versailles.id)

    def test_the_first_matching_locality_key_wins(self):
        result = extract_iso_code(self.user, self.data(suburb='Nowhere Special', city='Paris', town='Versailles'))

        self.assertEqual(result['city_id'], self.paris.id)

    def test_no_city_match_falls_back_to_the_region(self):
        result = extract_iso_code(self.user, self.data(city='Atlantis'))

        self.assertIsNone(result['city_id'])
        self.assertEqual(result['display_name'], 'Ile-de-France, FR')

    def test_a_regions_cities_are_read_once_however_many_address_keys_miss(self):
        address = {key: 'Atlantis' for key in ('suburb', 'neighbourhood', 'city', 'town', 'village', 'hamlet')}

        with CaptureQueriesContext(connection) as queries:
            extract_iso_code(self.user, self.data(**address))

        city_scans = [
            q for q in queries.captured_queries
            if 'FROM "worldtravel_city"' in q['sql'] and '"worldtravel_city"."name"' in q['sql']
        ]
        self.assertEqual(len(city_scans), 1)


class CityByNameAndPositionTests(TestCase):
    """A city is filed under one region, which is not always the one a provider names."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='geo-user', email='geo-user@example.com', password='testpassword123'
        )
        self.italy = Country.objects.create(name='Italy', native_name='Italia', country_code='IT')
        # As in the dataset: regions without cities, and provinces that have them.
        self.lazio = self._region('IT-62', 'Lazio')
        self.rome = self._region('IT-RM', 'Rome', 'Roma')
        self._city('IT-RM-1', 'Rome', self.rome, 41.894, 12.483)
        self._city('IT-RM-2', 'Trastevere', self.rome, 41.889, 12.470)
        self._city('IT-RM-3', 'Marina Romea', self.rome, 44.5, 12.27)

    def _region(self, region_id, name, native='', country=None):
        return Region.objects.create(id=region_id, name=name, native_name=native, country=country or self.italy)

    def _city(self, city_id, name, region, lat, lon):
        return City.objects.create(id=city_id, name=name, region=region, coordinates=make_point(lon, lat))

    def _match(self, lat, lon, code='IT', **address):
        return extract_iso_code(self.user, {'address': {'ISO3166-1': code, **address}}, lat=lat, lon=lon)

    def test_a_city_is_found_when_the_provider_names_only_the_larger_region(self):
        result = self._match(41.8902, 12.4922, city='Rome', state='Lazio')

        self.assertEqual((result['city_id'], result['region_id']), ('IT-RM-1', 'IT-RM'))
        self.assertEqual(result['display_name'], 'Rome, Lazio, IT')

    def test_a_local_name_is_matched_through_the_region_of_that_name(self):
        self.assertEqual(self._match(41.8902, 12.4922, city='Roma', state='Lazio')['city_id'], 'IT-RM-1')

    def test_the_city_wins_over_its_district_which_stands_in_when_it_is_unknown(self):
        both = self._match(41.889, 12.470, city='Rome', suburb='Trastevere', state='Lazio')
        district = self._match(41.889, 12.470, suburb='Trastevere', state='Lazio')

        self.assertEqual((both['city_id'], both['whole_city']), ('IT-RM-1', True))
        self.assertEqual((district['city_id'], district['whole_city']), ('IT-RM-2', False))

    def test_a_city_of_the_name_far_away_is_another_one(self):
        self.assertIsNone(self._match(45.46, 9.19, city='Rome', state='Lazio')['city_id'])

    def test_a_similar_name_close_by_is_the_same_city_but_a_longer_one_is_not(self):
        germany = Country.objects.create(name='Germany', country_code='DE')
        bavaria = self._region('DE-BY', 'Bavaria', 'Bayern', germany)
        self._city('DE-BY-1', 'Garching bei München', bavaria, 48.25, 11.65)
        self._city('DE-BY-2', 'Nuremburg', bavaria, 49.45, 11.08)

        self.assertIsNone(self._match(48.137, 11.576, 'DE', city='München', state='Bavaria')['city_id'])
        self.assertEqual(self._match(49.45, 11.08, 'DE', city='Nuremberg', state='Bavaria')['city_id'], 'DE-BY-2')

    def test_a_city_across_the_border_of_the_named_region_is_not_taken_from_its_namesake(self):
        us = Country.objects.create(name='United States', country_code='US')
        kansas, missouri = self._region('US-KS', 'Kansas', country=us), self._region('US-MO', 'Missouri', country=us)
        self._city('US-KS-1', 'Kansas City', kansas, 39.1141, -94.6275)
        self._city('US-MO-1', 'Kansas City', missouri, 39.0997, -94.5786)

        # Nearer the one in Missouri, but in Kansas.
        result = self._match(39.10, -94.59, 'US', city='Kansas City', state='Kansas')
        self.assertEqual(result['city_id'], 'US-KS-1')

    def test_a_region_that_is_a_city_answers_for_its_wards(self):
        japan = Country.objects.create(name='Japan', country_code='JP')
        tokyo = self._region('JP-13', 'Tokyo', country=japan)
        self._city('JP-13-1', 'Tokyo', tokyo, 35.69, 139.69)

        result = self._match(35.6586, 139.7454, 'JP', city='Minato City', state='Tokyo')
        self.assertEqual((result['city_id'], result['display_name']), ('JP-13-1', 'Tokyo, JP'))

    def test_city_in_a_name_only_tells_it_from_the_region_around_it(self):
        country = Country.objects.create(name='United States', country_code='US')
        for state, name, lat, lon, cities in (
            ('CT', 'Connecticut', 41.81, -72.25, {'Mansfield City': 41.77, 'Storrs': 41.808}),
            ('NY', 'New York', 40.75, -73.98, {'New York City': 40.71, 'Manhattan': 40.78}),
            ('CEB', 'Cebu', 10.31, 123.95, {'Lapu-Lapu City': 10.31, 'Cebu City': 10.32}),
        ):
            region = Region.objects.create(id=f'US-{state}', name=name, country=country)
            for city, north in cities.items():
                City.objects.create(id=f'{state}-{city}', name=city, region=region, coordinates=make_point(lon, north))
        for state, lat, lon, address, city in (
            ('CT', 41.81, -72.25, {'town': 'Mansfield', 'village': 'Storrs'}, 'CT-Storrs'),
            ('CT', 41.81, -72.25, {'city': 'Mansfield', 'city_district': 'Storrs'}, 'CT-Storrs'),
            ('NY', 40.75, -73.98, {'city': 'New York', 'city_district': 'Manhattan'}, 'NY-New York City'),
            # Nothing better is known, and the region's own city is no better.
            ('CEB', 10.31, 123.95, {'city': 'Lapu-Lapu'}, 'CEB-Lapu-Lapu City'),
            ('CT', 41.81, -72.25, {'town': 'Mansfield'}, 'CT-Mansfield City'),
        ):
            found = extract_iso_code(
                self.user, {'name': 'x', 'address': {'ISO3166-1': 'US', 'ISO3166-2-lvl4': f'US-{state}', **address}},
                lat=lat, lon=lon,
            )
            self.assertEqual(found['city_id'], city)

    def test_a_region_that_shares_its_name_does_not_hide_the_city(self):
        bulgaria = Country.objects.create(name='Bulgaria', country_code='BG')
        province, capital = self._region('BG-23', 'Sofia', country=bulgaria), self._region('BG-22', 'Sofia City', country=bulgaria)
        self._city('BG-23-1', 'Samokov', province, 42.33, 23.55)
        self._city('BG-22-1', 'Sofia', capital, 42.698, 23.322)

        result = self._match(42.70, 23.32, 'BG', city='Sofia', state='Sofia')
        self.assertEqual((result['city_id'], result['region_id']), ('BG-22-1', 'BG-22'))
