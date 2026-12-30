"""Texts about a place, from Google and from Wikipedia."""

from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from adventures.services.places import engine
from adventures.services.places.descriptions import add_section
from core.errors import ServiceError
from core.results import ProviderResult


class GoogleDescriptionTests(SimpleTestCase):
    @override_settings(GOOGLE_MAPS_API_KEY='')
    def test_raises_when_google_maps_is_disabled(self):
        with self.assertRaises(ServiceError) as raised:
            engine.describe('Acadia National Park', only='google')
        self.assertEqual(raised.exception.code, 'not_configured')

    @override_settings(GOOGLE_MAPS_API_KEY='test-key')
    @patch('adventures.providers.google.search_places')
    def test_uses_editorial_summary_from_search(self, mock_search):
        mock_search.return_value = ProviderResult(
            data=[
                {
                    'id': 'places/abc',
                    'displayName': {'text': 'Acadia National Park'},
                    'editorialSummary': {'text': 'A rugged coastal park on Mount Desert Island.'},
                }
            ]
        )

        result = engine.describe('Acadia National Park', only='google')

        self.assertIsNotNone(result)
        self.assertEqual(result['source'], 'google')
        self.assertIn('rugged coastal park', result['extract'])
        self.assertEqual(result['title'], 'Acadia National Park')

    @override_settings(GOOGLE_MAPS_API_KEY='test-key')
    def test_describes_only_the_place_that_was_meant(self):
        def described(*names, asked='Café Louvre'):
            places = [
                {'id': str(i), 'displayName': {'text': name}, 'editorialSummary': {'text': f'{i} {name}'},
                 'formattedAddress': 'Národní 22, Prague'}
                for i, name in enumerate(names)
            ]
            with patch('adventures.providers.google.search_places', return_value=ProviderResult(data=places)):
                found = engine.describe(asked, only='google')
            return found and found['extract'].removeprefix('### About\n\n')

        self.assertEqual(described('Café Louvre Shop', 'Cafe Louvre'), '1 Cafe Louvre')
        self.assertEqual(described('Café Louvre Prague', 'Café Louvre Shop'), '0 Café Louvre Prague')
        self.assertIsNone(described('Café Louvre', 'Café Louvre'))
        self.assertEqual(described('Café Louvre', asked='Café Louvre Prague'), '0 Café Louvre')
        self.assertIsNone(described('Starbucks', 'Starbucks', asked='Starbucks Prague'))
        for other in ('Café Louvre Shop', 'Café', 'Prague', 'Café Louvra', '!'):
            self.assertIsNone(described(other), other)


class ArticleTests(SimpleTestCase):
    """``pages``: what Wikipedia has, title to introduction. The name itself is always tried last."""

    def article(self, name, pages, meanings=(), sent_on=None):
        def fetch(language, candidate, props, **options):
            title = sent_on if candidate['title'] == name and sent_on else candidate['title']
            page = {'title': title, 'extract': pages.get(title, '') and f'{pages[title]} ' + 'More. ' * 10}
            return {**page, 'pageprops': {'disambiguation': ''}} if title in meanings else page

        cache.clear()
        found = [{'title': title, 'pageid': None} for title in (*(t for t in pages if t != sent_on), name)]
        with patch('adventures.providers.wikipedia.find_pages', return_value=found), \
                patch('adventures.providers.wikipedia.fetch_page', side_effect=fetch):
            page = engine.describe(name)
        return page and page['title']

    def test_the_article_is_about_the_name(self):
        louvre = {'Louvre': 'The Louvre is a museum in Paris.'}
        self.assertEqual(self.article('Louvre', louvre), 'Louvre')
        self.assertEqual(self.article('Louvre Museum, Paris', louvre), 'Louvre')
        self.assertIsNone(self.article('Louvre Museum Shop', louvre))
        self.assertIsNone(self.article('Paris Pizza House', {'Paris': 'The capital of France.'}))
        self.assertIsNone(self.article('Paris Museum', {'Paris': 'The capital of France. It has a museum.'}))
        self.assertIsNone(self.article("Joe's Pizza Naples", {'Naples': "Known for Joe's Pizza."}))
        self.assertEqual(self.article('Réunion', {'Reunion (island)': 'An island.'}), 'Reunion (island)')

    def test_a_name_that_stands_for_another_title(self):
        pages = {'North Rhine-Westphalia': 'A state in Germany.'}
        self.assertEqual(
            self.article('Nordrhein-Westfalen', pages, sent_on='North Rhine-Westphalia'), 'North Rhine-Westphalia'
        )
        # It comes before a title that is only the start of the name.
        pages = {'Bonaire': 'An island near Saba.', 'Caribbean Netherlands': 'Three islands.'}
        self.assertEqual(
            self.article('Bonaire and Saba', pages, sent_on='Caribbean Netherlands'), 'Caribbean Netherlands'
        )

    def test_a_name_with_several_meanings_has_no_article(self):
        pages = {'Merkur (Planet)': 'Ein Planet.', 'Merkur': 'Merkur steht für:'}
        self.assertIsNone(self.article('Merkur', pages, meanings=['Merkur']))


@override_settings(WIKIPEDIA_DESC_CACHE_TIMEOUT=3600)
class WikipediaDescriptionCacheTests(SimpleTestCase):
    @patch('adventures.services.places.descriptions.get_or_fetch_cached')
    def test_get_description_uses_cache(self, mock_get_or_fetch_cached):
        mock_get_or_fetch_cached.return_value = {'extract': 'A sample description', 'title': 'Paris'}

        result = engine.describe('Paris', 'en')

        self.assertEqual(result['extract'], 'A sample description')
        mock_get_or_fetch_cached.assert_called_once()
        args = mock_get_or_fetch_cached.call_args.args
        self.assertEqual(args[0], 'wikipedia_desc_v2')
        self.assertEqual(args[1], 'en')
        self.assertEqual(args[2], 'Paris')

    @patch('adventures.providers.wikipedia.requests.get')
    def test_a_language_cannot_send_the_request_elsewhere(self, get):
        get.return_value.json.return_value = {}

        for language in ('evil.example/', 'x', None):
            engine.pictures('Paris', language)
            self.assertEqual(get.call_args.args[0], 'https://en.wikipedia.org/w/api.php')


class JoiningTextsTests(SimpleTestCase):
    def test_a_section_follows_the_text_and_a_missing_one_leaves_no_heading(self):
        self.assertEqual(add_section('A park.', 'Background', ' Old. '), 'A park.\n\n### Background\n\nOld.')
        self.assertEqual(add_section(None, 'About', 'Old.'), '### About\n\nOld.')
        self.assertEqual(add_section('A park.', 'Background', ' '), 'A park.')
        self.assertIsNone(add_section(None, 'About', None))
