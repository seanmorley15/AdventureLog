"""Photos, websites and renown that Wikimedia adds to places."""

from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from adventures.services.places import engine
from adventures.services.places.enrich import enrich
from adventures.services.places.model import Place
from core.results import ProviderResult

CREDIT = {'author': 'Ana', 'license': 'CC BY 4.0', 'license_url': '', 'page_url': 'https://commons/File:A.jpg'}


class EnrichTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        known = {
            'Q1': {'image': 'A.jpg', 'website': 'https://a', 'articles': {f'l{n}': 'A' for n in range(9)}},
            'Q2': {'image': None, 'website': None, 'articles': {}},
        }
        self.asked = []
        self.facts = self.enterContext(patch(
            'adventures.providers.wikimedia.fetch_entities', side_effect=lambda ids: self.asked.extend(ids) or known,
        ))
        self.photos = self.enterContext(patch('adventures.providers.wikimedia.fetch_photos', side_effect=lambda names: {
            name: {'url': f'https://thumb/{name}', 'credit': CREDIT} for name in names if name != 'Unlicensed.jpg'
        }))

    def test_what_is_added(self):
        known = Place(name='Known', wikidata='Q1', commons_file='Tag.jpg')
        own_site = Place(name='Own', wikidata='Q1', website='https://own')
        by_tag = Place(name='Tag', wikidata='Q2', commons_file='Tag.jpg')
        unlicensed = Place(name='Unlicensed', commons_file='Unlicensed.jpg')
        bare = Place(name='Bare')
        enrich([known, own_site, by_tag, unlicensed, bare])
        self.assertEqual(
            (known.photos, known.photo_credits, known.website, known.languages),
            (['https://thumb/A.jpg'], {'https://thumb/A.jpg': CREDIT}, 'https://a', 9),
        )
        self.assertEqual(own_site.website, 'https://own')
        self.assertEqual(by_tag.photos, ['https://thumb/Tag.jpg'])
        self.assertEqual((unlicensed.photos, bare.photos, bare.languages), ([], [], 0))

    def test_a_google_place_is_left_as_it_is(self):
        place = Place(name='Louvre', place_id='g1', wikidata='Q1', photos=['/api/places/photo/?name=x'])
        enrich([place])
        self.assertEqual((place.photos, place.photo_credits, place.languages), (['/api/places/photo/?name=x'], {}, 0))
        self.assertEqual(self.asked, [])

    def test_no_more_than_fits_in_one_request_each(self):
        enrich([Place(name=str(n), wikidata=f'Q{n}', commons_file=f'{n}.jpg') for n in range(200)])
        self.assertEqual(self.facts.call_count + self.photos.call_count, 2)

    def test_of_very_many_the_best_known_are_looked_up(self):
        places = [Place(name=str(n), lat=48.0, lon=2.0, sources=['osm'], wikidata=f'Q{n + 100}', languages=n) for n in range(90)]
        with patch('adventures.services.places.sources.osm.nearby', return_value=ProviderResult(data=places)), \
                self.settings(GOOGLE_MAPS_API_KEY='', PHOTON_URL=''):
            engine.nearby(48.0, 2.0, 5000, 'culture')
        self.assertEqual(self.asked, [f'Q{n + 100}' for n in range(89, 39, -1)])

    def test_the_famous_one_comes_first_and_a_search_asks_nothing(self):
        def found(name, wikidata):
            return Place(name=name, lat=48.0, lon=2.0, sources=['osm'], wikidata=wikidata)

        places = [found('Listed house', 'Q2'), found('Sight', 'Q1')]
        with patch('adventures.services.places.sources.osm.nearby', return_value=ProviderResult(data=places)), \
                patch('adventures.services.places.sources.osm.search', return_value=ProviderResult(data=places)), \
                self.settings(GOOGLE_MAPS_API_KEY='', PHOTON_URL=''):
            engine.search('sight')
            self.facts.assert_not_called()
            self.photos.assert_not_called()
            self.assertEqual([place.name for place in engine.nearby(48.0, 2.0, 5000, 'culture').places], ['Sight', 'Listed house'])
