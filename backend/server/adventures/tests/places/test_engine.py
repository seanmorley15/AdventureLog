"""The engine's own rules, with stand-in sources: who is asked, whose answer wins, what a failure does."""

from types import SimpleNamespace
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from adventures.services.places import engine
from adventures.services.places.model import Address, Place
from core.errors import ServiceError
from core.results import ProviderResult


def place(source, name='Diner', north=0, **known):
    """A place ``north`` steps of about 110 m away from the point the tests look at."""
    return Place(name=name, lat=48.0 + north * 0.001, lon=2.0, sources=[source], **known)


class EngineTestCase(SimpleTestCase):
    def setUp(self):
        self.first, self.second = (
            SimpleNamespace(
                NAME=name, LABEL=name.title(), MAX_RADIUS_M=10000, THOROUGH=True,
                search=Mock(return_value=ProviderResult(data=[])), nearby=Mock(return_value=ProviderResult(data=[])),
                at=Mock(return_value=None), details=Mock(return_value=None), address=Mock(return_value=None),
            )
            for name in ('first', 'second')
        )
        self.enterContext(patch.object(engine.descriptions, 'known_place', return_value=None))
        for chosen in ('active_sources', 'geocoders'):
            self.enterContext(patch.object(engine, chosen, return_value=[self.first, self.second]))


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

        self.assertEqual((found.places, found.used, found.warnings[0], found.failed), ([], None, 'down', True))

    def test_nothing_found_is_a_failure_only_when_someone_did_not_answer(self):
        self.assertFalse(engine.search('diner').failed)
        self.first.search.return_value = ProviderResult(error='down')
        self.assertTrue(engine.search('diner').failed)

    def test_only_the_first_source_is_asked_while_typing(self):
        self.second.search.return_value = ProviderResult(data=[place('second')])

        typed, entered = engine.search('diner', typing=True), engine.search('diner')

        self.assertEqual((typed.places, typed.more), ([], True))
        self.assertEqual((len(entered.places), entered.more), (1, False))
        # Enter would ask nobody else, so nothing more is promised.
        self.first.search.return_value = ProviderResult(
            data=[place('first', f'Diner {i}', i, rating=4.5, review_count=200) for i in range(3)]
        )
        self.assertFalse(engine.search('diner', typing=True).more)

    def test_a_first_source_that_is_not_thorough_gets_the_best_of_the_second_on_top(self):
        self.first.THOROUGH = False
        quick = [place('first', f'UConn {i}', i) for i in range(5)]
        full = [place('second', 'University of Connecticut', 7), place('second', 'University Road', 8)]
        self.first.search.return_value = ProviderResult(data=quick)
        self.second.search.return_value = ProviderResult(data=full)

        self.assertEqual(engine.search('uconn').places, [full[0], *quick, full[1]])
        self.assertEqual(engine.search('uconn', typing=True).places, quick)
        self.assertEqual(engine.search('uconn').used, 'first')
        self.second.search.return_value = ProviderResult(error='down')
        kept = engine.search('uconn')
        self.assertEqual((kept.places, kept.failed, kept.more), (quick, False, True))
        self.first.search.return_value = ProviderResult(error='down')
        self.second.search.return_value = ProviderResult(data=full)
        self.assertEqual(engine.search('uconn').used, 'second')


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

    def test_at_a_point_without_a_lookup_by_name(self):
        self.first.at.side_effect = lambda *args, name=None: None if name else [place('first', 'Cafe')]

        self.assertEqual(engine.at(48.0, 2.0, place('second', 'Museum')).name, 'Museum')

    def test_details(self):
        self.second.details.return_value = place('second', description='Long enough. ' * 20)

        self.assertEqual(engine.details('id').source, 'second')


class LocateTests(EngineTestCase):
    """What the world data makes of an address is up to ``geocoding.matching``: here, whether it has a city."""

    def setUp(self):
        super().setUp()
        patcher = patch.object(
            engine, 'extract_iso_code',
            side_effect=lambda user, found, lat, lon: {'whole_city': 'city' in found['address'], 'region_id': 'R'},
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def answers(self, source, *parts, place=None):
        source.address.side_effect = [
            ProviderResult(data=Address(parts=dict.fromkeys(names, 'x'), name='Spot', street=None, place=place))
            for names in parts
        ]

    def test_the_place_comes_with_an_address_from_whichever_source_shows_one(self):
        self.answers(self.first, ['city'], place=place('first', 'Museum'))

        self.assertEqual(engine.locate(48.0, 2.0, None)['location_name'], 'Museum')
        self.second.address.assert_not_called()

        self.answers(self.first, ['city'])
        self.answers(self.second, ['city'], place=place('second', 'Kiosk'))
        found = engine.locate(48.0, 2.0, None)
        self.assertEqual((found['provider'], found['location_name']), ('first', 'Kiosk'))

    def test_local_names_come_last_and_only_from_sources_that_answered(self):
        self.first.address.return_value = ProviderResult(error='down')
        self.answers(self.second, ['region'], ['city'])

        found = engine.locate(48.0, 2.0, None, with_place=False)

        self.assertEqual((found['provider'], found['place']), ('second', None))
        self.assertEqual(self.first.address.call_count, 1)
        self.assertEqual([call.kwargs for call in self.second.address.call_args_list], [{}, {'local_names': True}])

    def test_no_source_answering_is_an_error(self):
        self.first.address.return_value = ProviderResult(error='down')  # the second has no such lookup

        with self.assertRaises(ServiceError):
            engine.locate(48.0, 2.0, None)
