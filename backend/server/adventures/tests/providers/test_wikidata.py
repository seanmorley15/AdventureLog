from unittest.mock import patch

from django.test import SimpleTestCase

from adventures.providers.wikidata import article_title


def item(title, code='XX', rank='normal', ended=False):
    claim = {'mainsnak': {'datavalue': {'value': code}}, 'rank': rank}
    if ended:
        claim['qualifiers'] = {'P582': [{}]}
    return {'claims': {'P297': [claim]}, 'sitelinks': {'enwiki': {'title': title}} if title else []}


class ArticleTitleTests(SimpleTestCase):
    def title(self, *items, name='Name'):
        entities = {f'Q{number}': item for number, item in enumerate(items)}
        answers = [{'query': {'search': [{'title': id} for id in entities]}}, {'entities': entities}]
        with patch('requests.get') as get:
            get.return_value.json.side_effect = answers
            return article_title('XX', name, 'en')

    def test_the_one_item_that_has_the_code(self):
        self.assertEqual(self.title(item('Now'), item('Other', code='YY')), 'Now')
        self.assertEqual(self.title(item('Before', ended=True), item('Now')), 'Now')
        self.assertEqual(self.title(item('Wrong', rank='deprecated'), item('Now')), 'Now')
        self.assertEqual(self.title(item('Renamed', ended=True)), 'Renamed')

    def test_several_items_are_told_apart_by_name_or_not_at_all(self):
        island, country = item('Cyprus (island)'), item('Cyprus')
        self.assertEqual(self.title(island, country, name='Cyprus'), 'Cyprus')
        self.assertIsNone(self.title(island, country))
        self.assertIsNone(self.title(item('One', ended=True), item('Two', ended=True)))
        # The one that has the code now is in no article, which does not make it the other one.
        self.assertIsNone(self.title(item(None), item('Before', ended=True)))

    def test_odd_answers(self):
        self.assertIsNone(self.title({'missing': ''}, {'claims': [], 'sitelinks': []}))
        with patch('requests.get') as get:
            get.return_value.json.return_value = {'error': {'code': 'maxlag'}}
            with self.assertRaises(ValueError):
                article_title('XX', 'Name', 'en')
