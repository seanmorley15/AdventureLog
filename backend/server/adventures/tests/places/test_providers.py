"""Which provider is asked for what, in which order: the table in the docs, one setup after the other."""

from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from adventures.services.places import descriptions, engine
from adventures.services.places.model import Address, Place
from adventures.services.places.sources import google, osm, photon
from core.errors import ServiceError
from core.results import ProviderResult

NO_KEYS = {'GOOGLE_MAPS_API_KEY': '', 'PHOTON_URL': '', 'NOMINATIM_BASE_URL': ''}
GOOGLE = {**NO_KEYS, 'GOOGLE_MAPS_API_KEY': 'k'}
PHOTON = {**GOOGLE, 'PHOTON_URL': 'http://photon'}
BOTH = {**PHOTON, 'NOMINATIM_BASE_URL': 'http://nominatim'}

# Who is asked when every provider works, finds nothing, and fails.
SEARCH = (
    (NO_KEYS, ['osm'], ['osm'], ['osm']),
    (GOOGLE, ['google'], ['google', 'osm'], ['google', 'osm']),
    (PHOTON, ['photon'], ['photon'], ['photon']),
    (BOTH, ['photon', 'osm'], ['photon', 'osm'], ['photon', 'osm']),
)
TYPING = (
    (NO_KEYS, ['osm'], ['osm'], ['osm']),
    (GOOGLE, ['google'], ['google'], ['google']),
    (PHOTON, ['photon'], ['photon'], ['photon']),
    (BOTH, ['photon'], ['photon'], ['photon']),
)
# One that knows no city there is asked again, for the names used locally.
POINT = (
    (NO_KEYS, ['osm'], ['osm', 'osm'], ['osm']),
    (GOOGLE, ['google'], ['google', 'osm', 'google', 'osm'], ['google', 'osm']),
    (PHOTON, ['photon'], ['photon', 'photon'], ['photon']),
    (BOTH, ['photon'], ['photon', 'osm', 'photon', 'osm'], ['photon', 'osm']),
)
NEARBY = (
    (NO_KEYS, ['osm'], ['osm'], ['osm']),
    (GOOGLE, ['google'], ['google', 'osm'], ['google', 'osm']),
    (PHOTON, ['google'], ['google', 'osm'], ['google', 'osm']),
    ({**BOTH, 'GOOGLE_MAPS_API_KEY': ''}, ['osm'], ['osm'], ['osm']),
)


class ProviderTableTests(SimpleTestCase):
    def setUp(self):
        self.asked = []
        for source in (google, osm, photon):
            for lookup in ('search', 'nearby', 'address'):
                if hasattr(source, lookup):
                    self.enterContext(patch.object(source, lookup, self.stand_in(source.NAME, lookup)))
        self.enterContext(patch.object(descriptions, 'known_place', return_value=None))
        self.enterContext(patch.object(engine, 'enrich'))
        self.enterContext(patch.object(
            engine, 'extract_iso_code', lambda *args, **options: {'whole_city': self.state == 'works', 'country_id': 'FR'}
        ))

    def stand_in(self, name, lookup):
        def answer(*args, **options):
            self.asked.append(name)
            if self.state == 'fails':
                return ProviderResult(error='down')
            if lookup == 'address':
                return ProviderResult(data=Address({}, None, None))
            places = [Place(name=f'Diner {i}', lat=48 + i / 100, lon=2.0, sources=[name]) for i in range(9)]
            return ProviderResult(data=places if self.state == 'works' else [])

        return answer

    def check(self, table, look_up):
        for settings, *expected in table:
            for self.state, wanted in zip(('works', 'empty', 'fails'), expected):
                self.asked.clear()
                with self.subTest(settings, state=self.state), override_settings(**settings):
                    try:
                        look_up()
                    except ServiceError:
                        self.assertEqual(self.state, 'fails')
                    self.assertEqual(self.asked, wanted)

    def test_search(self):
        self.check(SEARCH, lambda: engine.search('diner'))

    def test_search_while_typing(self):
        self.check(TYPING, lambda: engine.search('diner', typing=True))

    def test_what_is_at_a_point(self):
        self.check(POINT, lambda: engine.locate(48.0, 2.0, None, with_place=False))

    def test_nearby(self):
        self.check(NEARBY, lambda: engine.nearby(48.0, 2.0, 5000, 'food'))
