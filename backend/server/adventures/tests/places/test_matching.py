from django.test import SimpleTestCase

from adventures.services.places.matching import is_named, is_nearly_named, merge, names_match, namesake, normalize_name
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

    def test_two_places_of_one_source_are_not_filled_from_each_other(self):
        church = place('Trinity Church', 48.0, 2.0, source='osm', wikidata='Q1')
        cemetery = place('Trinity Church Cemetery', 48.0, 2.0, source='osm', commons_file='Graves.jpg')
        again = place('Trinity church', 48.0, 2.0, source='osm', phone_number='1')
        merged = merge([church, cemetery, again])
        self.assertEqual([(p.name, p.commons_file, p.phone_number) for p in merged],
                         [('Trinity Church', None, '1'), ('Trinity Church Cemetery', 'Graves.jpg', None)])

    def test_two_ids_are_two_places_however_alike(self):
        hotel = place('Hotel Lux', 48.0, 2.0, place_id='a')
        restaurant = place('Hotel Lux Restaurant', 48.0, 2.0, place_id='b')
        self.assertEqual(len(merge([hotel, restaurant])), 2)

    def test_a_wikidata_item_is_one_place(self):
        street = [place('Shinkyogoku', 35.0 + n / 500, 135.7, source='osm', wikidata='Q1') for n in range(3)]
        pyramid = place('Louvre Pyramid', 48.0, 2.0, source='osm', wikidata='Q2')
        museum = place('Louvre', 48.0, 2.0, source='osm', wikidata='Q3')
        self.assertEqual([found.wikidata for found in merge([*street, pyramid, museum])], ['Q1', 'Q2', 'Q3'])

    def test_a_chain_linked_to_its_brand_stays_two_places(self):
        self.assertEqual(len(merge([place('Burgers', lat, 2.0, source='osm', wikidata='Q1') for lat in (48.0, 48.05)])), 2)

    def test_a_google_place_takes_in_both_the_museum_and_its_pyramid(self):
        google = place('Louvre', 48.0, 2.0, place_id='g')
        around = [place(name, 48.0, 2.0, source='osm', wikidata=id) for name, id in (('Louvre Pyramid', 'Q2'), ('Louvre', 'Q3'))]
        self.assertEqual(len(merge([google, *around])), 1)


class ArticleNameTests(SimpleTestCase):
    def test_an_article_titled_like_a_place(self):
        for title, name, same in (
            ('Portland Head Light', 'Portland Head Lighthouse', True),
            ('Union Station (Denver)', 'The Union Station', True), ('Harbour Theatre, Hull', 'Harbor Theater', True),
            ('South Station Tower', 'South Station', False), ('Statue of Abraham Lincoln', 'Abraham Lincoln', False),
            ('Denver Art Museum', 'Denver Museum', False), ('Louvre Pyramid', 'Louvre', False), ('(x)', '***', False),
        ):
            with self.subTest(title):
                self.assertIs(is_named(title, name), same)

    def test_a_title_with_one_word_more_in_the_middle(self):
        for title, name, nearly in (
            ('Rockland Harbor Breakwater Light', 'Rockland Breakwater Lighthouse', True),
            ('Rose Fitzgerald Kennedy Greenway', 'Rose Kennedy Greenway', True),
            ('South Station Main Tower', 'South Station', False), ('Old North Church Tower', 'Old North Church', False),
            ('Denver Art Museum', 'Denver Museum', False),
        ):
            with self.subTest(title):
                self.assertIs(is_nearly_named(title, name), nearly)


class NamesakeTests(SimpleTestCase):
    def test_a_name_that_is_only_much_alike_is_another_place(self):
        for clicked, near in (('Bar', 'Barnes & Noble'), ('Hotel A', 'Hotel B'), ('***', '!!!')):
            with self.subTest(clicked):
                self.assertIsNone(namesake(place(clicked, 48.0, 2.0, 'osm'), [place(near, 48.0, 2.0)]))
