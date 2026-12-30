"""The engine's own rules, with stand-in sources: who is asked, whose answer wins, what a failure does."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from adventures.services.places import engine
from adventures.services.places.model import Place
from core.errors import ServiceError
from core.results import ProviderResult


def place(source, name='Diner', north=0, **known):
    """A place ``north`` steps of about 110 m away from the point the tests look at."""
    return Place(name=name, lat=48.0 + north * 0.001, lon=2.0, sources=[source], **known)


class EngineTestCase(SimpleTestCase):
    def setUp(self):
        self.first, self.second = (
            SimpleNamespace(
                NAME=name, LABEL=name.title(), MAX_RADIUS_M=10000,
                search=Mock(return_value=ProviderResult(data=[])), nearby=Mock(return_value=ProviderResult(data=[])),
                at=Mock(return_value=None), details=Mock(return_value=None),
            )
            for name in ('first', 'second')
        )
        patcher = patch.object(engine, 'active_sources', return_value=[self.first, self.second])
        patcher.start()
        self.addCleanup(patcher.stop)


class NearbyTests(EngineTestCase):
    def nearby(self, **options):
        return engine.nearby(48.0, 2.0, 5000, 'food', **options)

    def test_enough_from_the_first_source_leaves_the_second_alone(self):
        self.first.nearby.return_value = ProviderResult(data=[place('first', str(i), i) for i in range(8)])

        found = self.nearby()

        self.second.nearby.assert_not_called()
        self.assertEqual((len(found.places), found.counts, found.warnings), (8, {'first': 8}, []))

    def test_too_few_are_topped_up_from_the_second_source(self):
        self.first.nearby.return_value = ProviderResult(data=[place('first', str(i), i) for i in range(7)])
        self.second.nearby.return_value = ProviderResult(data=[place('second', north=9)])

        found = self.nearby()

        self.assertEqual(found.counts, {'first': 7, 'second': 1})
        self.assertEqual(len(found.places), 8)
        self.assertTrue(self.second.nearby.call_args.kwargs['top_up'])

    def test_the_same_place_from_both_appears_once_and_the_second_only_fills_gaps(self):
        self.first.nearby.return_value = ProviderResult(data=[place('first', 'Café Central', phone_number='1')])
        self.second.nearby.return_value = ProviderResult(
            data=[place('second', 'Cafe Central', phone_number='2', website='https://x')]
        )

        found = self.nearby()

        [cafe] = found.places
        self.assertEqual((cafe.name, cafe.phone_number, cafe.website), ('Café Central', '1', 'https://x'))
        self.assertEqual((cafe.source, cafe.sources, found.repeated), ('first', ['first', 'second'], 1))

    def test_one_source_failing_is_a_warning(self):
        for failing, working in ((self.first, self.second), (self.second, self.first)):
            with self.subTest(failing.NAME):
                failing.nearby.return_value = ProviderResult(error='down')
                working.nearby.return_value = ProviderResult(data=[place(working.NAME)])

                found = self.nearby()

                self.assertEqual((len(found.places), found.warnings), (1, [f'{failing.LABEL}: down']))

    def test_every_source_failing_is_an_error(self):
        self.first.nearby.return_value = self.second.nearby.return_value = ProviderResult(error='down')

        with self.assertRaises(ServiceError) as raised:
            self.nearby()

        self.assertEqual((raised.exception.code, raised.exception.status), ('upstream_error', 503))

    def test_the_best_come_first_and_the_limit_keeps_them(self):
        self.first.nearby.return_value = ProviderResult(data=[place('first', str(i), i) for i in range(12, 0, -1)])

        found = self.nearby(limit=5)

        self.assertEqual([p.name for p in found.places], ['1', '2', '3', '4', '5'])


class SearchTests(EngineTestCase):
    def test_the_second_source_is_asked_when_the_first_finds_too_few(self):
        good = {'rating': 4.5, 'review_count': 200}
        for given, asked in ((3, ['first']), (2, ['first', 'second'])):
            with self.subTest(given):
                self.first.search.return_value = ProviderResult(
                    data=[place('first', f'Diner {i}', i, **good) for i in range(given)]
                )
                self.assertEqual(list(engine.search('diner').counts), asked)

    def test_one_source_failing_leaves_the_others_answer(self):
        self.first.search.return_value = ProviderResult(error='down')
        self.second.search.return_value = ProviderResult(data=[place('second')])

        found = engine.search('diner')

        self.assertEqual((len(found.places), found.used), (1, 'second'))

    def test_every_source_failing_says_why(self):
        self.first.search.return_value = ProviderResult(error='down')
        self.second.search.return_value = ProviderResult(error='also down')

        found = engine.search('diner')

        self.assertEqual((found.places, found.used, found.warnings[0]), ([], None, 'down'))


class SourceWithoutALookupTests(EngineTestCase):
    """The first source has no such lookup (it answers None), so only the second one counts."""

    def nearby(self):
        self.first.nearby.return_value = None
        self.first.MAX_RADIUS_M = 1000
        return engine.nearby(48.0, 2.0, 5000, 'food')

    def test_nearby(self):
        self.second.nearby.return_value = ProviderResult(data=[place('second')])

        found = self.nearby()

        self.assertEqual((len(found.places), found.counts, found.warnings), (1, {'second': 1}, []))
        self.assertFalse(self.second.nearby.call_args.kwargs['top_up'])

    def test_nearby_when_the_other_one_fails_or_has_none_either(self):
        for answer in (ProviderResult(error='down'), None):
            self.second.nearby.return_value = answer
            with self.subTest(answer), self.assertRaises(ServiceError) as raised:
                self.nearby()
            self.assertEqual(raised.exception.status, 503)

    def test_search(self):
        self.first.search.return_value = None
        self.second.search.return_value = ProviderResult(data=[place('second')])
        self.assertEqual(engine.search('diner').counts, {'second': 1})

        self.second.search.return_value = None
        found = engine.search('diner')
        self.assertEqual((found.places, len(found.warnings)), ([], 1))

    def test_at_a_point(self):
        self.second.at.return_value = [place('second', 'Museum')]

        self.assertEqual(engine.at(48.0, 2.0).name, 'Museum')

    def test_details(self):
        self.second.details.return_value = place('second', description='Long enough. ' * 20)

        self.assertEqual(engine.details('id').source, 'second')
