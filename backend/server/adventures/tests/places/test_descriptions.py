"""Texts about a place, from Google and from Wikipedia."""

from unittest.mock import patch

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


@override_settings(WIKIPEDIA_DESC_CACHE_TIMEOUT=3600)
class WikipediaDescriptionCacheTests(SimpleTestCase):
    @patch('adventures.services.places.descriptions.get_or_fetch_cached')
    def test_get_description_uses_cache(self, mock_get_or_fetch_cached):
        mock_get_or_fetch_cached.return_value = {'extract': 'A sample description', 'title': 'Paris'}

        result = engine.describe('Paris', 'en')

        self.assertEqual(result['extract'], 'A sample description')
        mock_get_or_fetch_cached.assert_called_once()
        args = mock_get_or_fetch_cached.call_args.args
        self.assertEqual(args[0], 'wikipedia_desc_v1')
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
