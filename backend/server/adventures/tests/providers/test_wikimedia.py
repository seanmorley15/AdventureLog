from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

from adventures.providers.wikimedia import PAUSE_KEY, article_title, commons_file_name, fetch_entities, fetch_photos, fetch_photos_near


def item(title, code='XX', rank='normal', ended=False):
    claim = {'mainsnak': {'datavalue': {'value': code}}, 'rank': rank}
    if ended:
        claim['qualifiers'] = {'P582': [{}]}
    return {'claims': {'P297': [claim]}, 'sitelinks': {'enwiki': {'title': title}} if title else []}


class ArticleTitleTests(SimpleTestCase):
    def title(self, *items, name='Name'):
        entities = {f'Q{number}': item for number, item in enumerate(items)}
        answers = [{'query': {'search': [{'title': id} for id in entities]}}, {'entities': entities}]
        with patch('core.http.post') as get:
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
        with patch('core.http.post') as get:
            get.return_value.json.return_value = {'error': {'code': 'maxlag'}}
            with self.assertRaises(ValueError):
                article_title('XX', 'Name', 'en')


class ManyTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.get = self.enterContext(patch('core.http.post'))

    def answer(self, body):
        self.get.return_value = Mock(status_code=200, json=lambda: body)

    def fail(self, status, **headers):
        error = requests.HTTPError(response=Mock(status_code=status, headers=headers))
        self.get.return_value = Mock(raise_for_status=Mock(side_effect=error))


class EntityTests(ManyTests):
    def test_the_best_value_of_each(self):
        def claim(value, rank='normal', **more):
            return {'mainsnak': {'datavalue': {'value': value}}, 'rank': rank, **more}

        self.answer({'entities': {
            'Q1': {
                'claims': {
                    'P18': [claim('Wrong.jpg', 'deprecated'), claim('Old.jpg'), claim('Best.jpg', 'preferred')],
                    'P856': [claim('https://before', qualifiers={'P582': [{}]}), {'mainsnak': {'snaktype': 'novalue'}}],
                },
                'sitelinks': {
                    site: {'title': 'A'} for site in ('enwiki', 'dewiki', 'enwikiquote', 'commonswiki')
                },
            },
            'Q2': {'missing': ''},
        }})
        self.assertEqual(fetch_entities(['Q1', 'Q2']), {
            'Q1': {'image': 'Best.jpg', 'website': None, 'articles': {'en': 'A', 'de': 'A'}},
            'Q2': {'image': None, 'website': None, 'articles': {}},
        })

    def test_an_item_without_a_photo_gets_the_one_its_article_opens_with(self):
        def original(name):
            return {'source': f'https://upload.wikimedia.org/wikipedia/commons/1/11/{name}?utm_source=x'}

        items = {f'Q{n}': {'sitelinks': {'enwiki': {'title': title}}} for n, title in enumerate(('Preserve', 'Park', 'Bare'), 1)}
        pages = [
            {'title': 'Preserve', 'original': original('A_view.jpg')}, {'title': 'Park', 'original': original('Map.png')},
            {'title': 'Bare'},
        ]
        self.get.return_value.json.side_effect = [{'entities': items}, {'query': {'pages': pages}}]
        found = fetch_entities(items)
        self.assertEqual([found[id]['image'] for id in items], ['A view.jpg', None, None])
        # Both answers are remembered, also that there is no photo.
        self.assertEqual(fetch_entities(items), found)
        self.assertEqual(self.get.call_count, 2)

    def test_the_facts_stay_when_the_articles_cannot_be_asked(self):
        items = {'Q1': {'sitelinks': {'enwiki': {'title': 'A'}}}}
        self.get.return_value.json.side_effect = [{'entities': items}, ValueError()]
        self.assertEqual(fetch_entities(items), {'Q1': {'image': None, 'website': None, 'articles': {'en': 'A'}}})

    def test_a_person_says_nothing_about_the_place_named_after_them(self):
        human = {'mainsnak': {'datavalue': {'value': {'entity-type': 'item', 'numeric-id': 5, 'id': 'Q5'}}}}
        portrait = {'mainsnak': {'datavalue': {'value': 'Portrait.jpg'}}}
        self.answer({'entities': {'Q1': {'claims': {'P31': [human], 'P18': [portrait]}, 'sitelinks': {'enwiki': {'title': 'A'}}}}})
        self.assertEqual(fetch_entities(['Q1']), {'Q1': {'image': None, 'website': None, 'articles': {}}})

    def test_fifty_at_a_time_and_each_only_once(self):
        self.answer({'entities': {f'Q{n}': {} for n in range(1, 52)}})
        ids = [f'Q{n}' for n in range(1, 52)]
        self.assertEqual(len(fetch_entities([*ids, 'Q1'])), 51)
        self.assertEqual(self.get.call_count, 2)
        fetch_entities(ids)
        self.assertEqual(self.get.call_count, 2)

    def test_one_wrong_id_does_not_spoil_the_rest(self):
        self.answer({'entities': {'Q1': {}}})
        self.assertEqual(list(fetch_entities(['Q1;Q2', 'Q0', 'q3', 'Berlin', 'Q1'])), ['Q1'])
        self.assertEqual(self.get.call_args.kwargs['data']['ids'], 'Q1')

    def test_a_failure_leaves_what_is_remembered(self):
        self.answer({'entities': {'Q1': {}}})
        fetch_entities(['Q1'])
        for failure in (requests.Timeout(), ValueError()):
            cache.delete(PAUSE_KEY)
            self.get.side_effect = failure
            self.assertEqual(list(fetch_entities(['Q1', 'Q2'])), ['Q1'])
        self.assertEqual(self.get.call_count, 3)

    def test_after_a_failure_it_is_left_alone_for_a_while(self):
        for headers, wait in (({}, 60), ({'Retry-After': '30'}, 30), ({'Retry-After': '99999'}, 3600)):
            cache.clear()
            self.get.reset_mock()
            self.fail(429, **headers)
            with patch.object(cache, 'set', wraps=cache.set) as remember:
                self.assertEqual(fetch_entities([f'Q{n}' for n in range(1, 60)]), {})
            self.assertEqual(remember.call_args.args[2], wait)
            self.assertEqual(fetch_photos(['A.jpg']), {})
            self.get.assert_called_once()


class PhotoTests(ManyTests):
    def page(self, title, **about):
        return {'title': title, 'imageinfo': [{
            'thumburl': 'https://thumb.wikimedia.org/a.jpg?utm_source=x', 'descriptionurl': f'https://commons/{title}',
            'extmetadata': {name: {'value': value} for name, value in about.items()},
        }]}

    def test_the_photo_and_its_credit(self):
        self.answer({'query': {
            'normalized': [{'from': 'File:a_b.jpg', 'to': 'File:A b.jpg'}],
            'redirects': [{'from': 'File:A b.jpg', 'to': 'File:Moved.jpg'}],
            'pages': [
                self.page('File:Moved.jpg', Artist='<a href="x">Ana &amp; Bo</a>', LicenseShortName='CC BY 4.0',
                          LicenseUrl='https://cc/by'),
                self.page('File:Old.jpg', LicenseShortName='Public domain', LicenseUrl='javascript:x'),
                self.page('File:Unclear.jpg', Artist='Ana'),
                {'title': 'File:Gone.jpg', 'missing': True},
            ],
        }})
        photos = fetch_photos(['a_b.jpg', 'Old.jpg', 'Unclear.jpg', 'Gone.jpg'])
        self.assertEqual(photos, {
            'a_b.jpg': {'url': 'https://thumb.wikimedia.org/a.jpg', 'credit': {
                'author': 'Ana & Bo', 'license': 'CC BY 4.0', 'license_url': 'https://cc/by',
                'page_url': 'https://commons/File:Moved.jpg',
            }},
            'Old.jpg': {'url': 'https://thumb.wikimedia.org/a.jpg', 'credit': {
                'author': '', 'license': 'Public domain', 'license_url': '', 'page_url': 'https://commons/File:Old.jpg',
            }},
        })
        # An answer that leaves a file out says nothing about it.
        fetch_photos(['Later.jpg'])
        self.assertEqual(self.get.call_count, 2)
        self.answer({'query': {'pages': [self.page('File:Later.jpg', LicenseShortName='CC0')]}})
        self.assertEqual(list(fetch_photos(['Later.jpg'])), ['Later.jpg'])
        self.get.reset_mock()
        # That there is none is remembered as well.
        fetch_photos(['Unclear.jpg', 'Gone.jpg'])
        self.get.assert_not_called()

    def test_the_closest_photos_taken_near_a_point(self):
        def taken(title, lat, **about):
            page = self.page(title, **(about or {'LicenseShortName': 'CC0'}))
            page['imageinfo'][0]['thumburl'] = f'https://thumb/{title}'
            return {**page, 'coordinates': [{'lat': lat, 'lon': 0}]}

        self.answer({'query': {'pages': [
            taken('File:Far.jpg', 1.001), taken('File:Near.JPG', 1), taken('File:Map.png', 1),
            taken('File:Unclear.jpg', 1, Artist='Ana'), taken('File:Middle.jpg', 1.0005), {'title': 'File:Nowhere.jpg'},
        ]}})
        for _ in range(2):
            photos = fetch_photos_near(1.00001, 0)
            self.assertEqual([photo['title'] for photo in photos], ['Near', 'Middle', 'Far'])
        # Its credit is known when one is saved.
        self.assertEqual(fetch_photos(['Near.JPG'])['Near.JPG']['url'], 'https://thumb/File:Near.JPG')
        self.get.assert_called_once()
        self.fail(500)
        self.assertEqual(fetch_photos_near(2, 0), [])

    def test_which_addresses_are_on_commons(self):
        for address in (
            'https://upload.wikimedia.org/wikipedia/commons/b/b3/A_%28b%29.jpg',
            'https://upload.wikimedia.org/wikipedia/commons/thumb/b/b3/A_%28b%29.jpg/960px-A_%28b%29.jpg',
            'https://thumb.wikimedia.org/wikipedia/commons/thumb/b/b3/A_%28b%29.jpg/960px-A_%28b%29.jpg?utm_source=x',
            'https://commons.wikimedia.org/wiki/File:A_(b).jpg',
            'http://commons.wikimedia.org/wiki/Special:FilePath/A_(b).jpg?width=300',
        ):
            self.assertEqual(commons_file_name(address), 'A (b).jpg')
        for address in (
            None, '', 'https://upload.wikimedia.org/wikipedia/en/b/b3/A.jpg', 'http://example.org/A.jpg',
            'https://example.org/?https://upload.wikimedia.org/wikipedia/commons/b/b3/A.jpg',
        ):
            self.assertIsNone(commons_file_name(address))
