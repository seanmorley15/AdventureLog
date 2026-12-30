from django.test import SimpleTestCase

from adventures.services.places.matching import merge, names_match, namesake, normalize_name
from adventures.services.places.model import Place


def place(name, lat, lon, source='google', **extra):
    return Place(name=name, lat=lat, lon=lon, sources=[source], **extra)


class MergeTests(SimpleTestCase):
    def test_name_normalization(self):
        self.assertEqual(normalize_name('  Café  de l’Époque! '), 'cafe de l epoque')

    def test_names_match(self):
        self.assertTrue(names_match('Café Central', 'Cafe Central'))
        self.assertTrue(names_match('Hotel Lux', 'Hotel Lux Berlin'))
        self.assertFalse(names_match('Louvre', 'Orsay'))
        self.assertFalse(names_match('', 'X'))

    def test_merges_same_place_and_fills_gaps(self):
        g = place('Cafe Central', 48.0, 2.0, phone_number='1')
        o = place('Café Central', 48.0001, 2.0001, source='osm', website='https://x', phone_number='2')
        [merged] = merge([g, o])
        self.assertEqual(merged.source, 'google')
        self.assertEqual(merged.sources, ['google', 'osm'])
        self.assertEqual(merged.website, 'https://x')
        self.assertEqual(merged.phone_number, '1')

    def test_keeps_both_when_far_apart_or_different(self):
        g = place('Cafe Central', 48.0, 2.0)
        far = place('Cafe Central', 48.01, 2.0, source='osm')
        other = place('Bakery', 48.0, 2.0, source='osm')
        self.assertEqual(len(merge([g, far, other])), 3)

    def test_two_ids_are_two_places_however_alike(self):
        hotel = place('Hotel Lux', 48.0, 2.0, place_id='a')
        restaurant = place('Hotel Lux Restaurant', 48.0, 2.0, place_id='b')
        self.assertEqual(len(merge([hotel, restaurant])), 2)


class NamesakeTests(SimpleTestCase):
    def test_a_name_that_is_only_much_alike_is_another_place(self):
        for clicked, near in (('Bar', 'Barnes & Noble'), ('Hotel A', 'Hotel B'), ('***', '!!!')):
            with self.subTest(clicked):
                self.assertIsNone(namesake(place(clicked, 48.0, 2.0, 'osm'), [place(near, 48.0, 2.0)]))
