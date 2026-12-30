from io import BytesIO
from unittest.mock import patch

import requests
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, override_settings
from PIL import Image

from adventures.models import Location, Lodging, Transportation
from adventures.services.map_pictures import drawing, spot_of, tiles
from adventures.tests.base import AudienceTestBase
from core.geo import make_point
from jobs.testing import queued_jobs, run_pending_jobs

TASK = 'adventures.draw_map_picture'
SOURCE = 'https://maps.example.com/SECRET/style.json'
IN_MEMORY = {
    'default': {'BACKEND': 'django.core.files.storage.InMemoryStorage'},
    'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
}


@override_settings(MAP_PICTURES=True, MAP_PICTURE_SOURCE_URL=SOURCE)
class MapPictureTests(AudienceTestBase):
    def setUp(self):
        super().setUp()
        # A new, empty storage for each test.
        self.enterContext(self.settings(STORAGES=IN_MEMORY))
        cache.clear()
        Location.objects.filter(pk=self.hut.pk).update(coordinates=make_point(13.0, 67.9))
        self.url = f'/api/locations/{self.hut.pk}/map-picture/'

    def get(self, user):
        self.client.force_authenticate(user)
        return self.client.get(self.url)

    @patch('adventures.services.map_pictures.draw_map', return_value=b'a map')
    def test_it_is_drawn_once_in_the_background_and_kept(self, draw_map):
        self.assertEqual(self.get(self.owner).status_code, 204)
        self.assertEqual(self.get(self.viewer).status_code, 204)
        draw_map.assert_not_called()
        self.assertEqual(queued_jobs(TASK).count(), 1)

        run_pending_jobs(TASK)
        self.assertEqual(self.get(self.viewer).content, b'a map')
        self.assertEqual(self.get(self.owner).content, b'a map')
        self.assertEqual(draw_map.call_count, 1)
        self.assertFalse(self.hut.images.exists())

        for name in default_storage.listdir('map-pictures')[1]:
            default_storage.delete(f'map-pictures/{name}')
        self.get(self.owner)
        self.assertEqual(queued_jobs(TASK).count(), 1)

    def test_a_stranger_gets_nothing(self):
        self.assertEqual(self.get(self.stranger).status_code, 404)
        self.assertEqual(queued_jobs(TASK).count(), 0)

    def test_stays_and_journeys_have_one_for_whoever_can_read_them(self):
        stay = Lodging.objects.create(
            user=self.owner, name='Cabin', collection=self.trip, coordinates=make_point(13.1, 67.8)
        )
        journey = Transportation.objects.create(
            user=self.owner, name='Ferry', type='boat', collection=self.trip,
            origin=make_point(14.4, 67.3), destination=make_point(13.1, 67.9),
        )
        self.assertEqual(spot_of(journey), (67.9, 13.1))
        for path in (f'lodgings/{stay.pk}', f'transportations/{journey.pk}'):
            url = f'/api/{path}/map-picture/'
            self.client.force_authenticate(self.stranger)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.force_authenticate(self.viewer)
            self.assertEqual(self.client.get(url).status_code, 204)
        self.assertEqual(queued_jobs(TASK).count(), 2)

        journey.destination = None
        self.assertEqual(spot_of(journey), (67.3, 14.4))

    @patch('adventures.services.map_pictures.draw_map', side_effect=tiles.MapSourceError('maps.example.com: 503'))
    def test_a_map_server_that_is_down_is_not_asked_again_right_away(self, draw_map):
        self.get(self.owner)
        run_pending_jobs(TASK)

        self.assertEqual(self.get(self.owner).status_code, 204)
        self.assertEqual(queued_jobs(TASK).count(), 0)

    def test_nothing_is_drawn_when_turned_off_or_without_coordinates(self):
        with self.settings(MAP_PICTURES=False):
            self.assertEqual(self.get(self.owner).status_code, 204)
        Location.objects.filter(pk=self.hut.pk).update(coordinates=None)
        self.assertEqual(self.get(self.owner).status_code, 204)
        self.assertEqual(queued_jobs(TASK).count(), 0)

    @patch('adventures.services.map_pictures.draw_map', return_value=b'a map')
    def test_the_command_draws_all_but_never_from_the_free_server(self, draw_map):
        with self.settings(MAP_PICTURE_SOURCE_URL='https://tiles.openfreemap.org/styles/liberty'):
            with self.assertRaises(CommandError):
                call_command('draw_map_pictures')
        draw_map.assert_not_called()

        call_command('draw_map_pictures', verbosity=0)
        call_command('draw_map_pictures', verbosity=0)
        self.assertEqual(draw_map.call_count, 1)


    def test_the_command_goes_on_after_a_spot_that_fails(self):
        for name in ('North', 'South'):
            Location.objects.create(user=self.owner, name=name, coordinates=make_point(10, len(name)))
        Location.objects.filter(name='South').update(coordinates=make_point(10, -5))
        failure = tiles.MapSourceError('maps.example.com: 404')
        with patch('adventures.services.map_pictures.draw_map', side_effect=[failure, b'a map', b'a map']):
            call_command('draw_map_pictures', verbosity=0)
        self.assertEqual(len(default_storage.listdir('map-pictures')[1]), 2)


def number(value):
    out = bytearray()
    while value > 127:
        out.append(value & 127 | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def field(at, value):
    if isinstance(value, int):
        return number(at << 3) + number(value)
    return number(at << 3 | 2) + number(len(value)) + value


def line_tile(layer, key, value):
    """A vector tile with one line along its middle, from edge to edge."""
    commands = [9, 0, 4096, 10, 8192, 0]  # move to (0, 2048), line to (4096, 2048)
    feature = field(2, b'\x00\x00') + field(3, 2) + field(4, b''.join(map(number, commands)))
    return field(3, field(1, layer) + field(2, feature) + field(3, key) + field(4, field(1, value)) + field(5, 4096))


def strength(picture, x, y):
    with Image.open(BytesIO(picture)) as image:
        return image.getchannel('A').getpixel((x, y))


@override_settings(MAP_PICTURE_SOURCE_URL=SOURCE)
class MapDrawingTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def draw(self, tile):
        # The top of the picture is the top of a tile, whose middle is then 256 points (512 pixels) down.
        with patch('adventures.services.map_pictures.drawing.map_source', return_value={'tiles': '', 'credit': 'Me'}), \
                patch('adventures.services.map_pictures.drawing.elevation_tile', return_value=Image.new('F', (256, 256))), \
                patch('adventures.services.map_pictures.drawing._world', return_value=(512 * 100, 512 * 100 + drawing.HEIGHT / 2)), \
                patch('adventures.services.map_pictures.drawing.vector_tile', return_value=tiles.read_vector_tile(tile)):
            return drawing.draw_map(0, 0)

    def test_roads_are_drawn_from_both_common_tile_layouts(self):
        for tile in (line_tile(b'transportation', b'class', b'primary'), line_tile(b'roads', b'kind', b'major_road')):
            picture = self.draw(tile)
            road, land = strength(picture, 100, 512), strength(picture, 100, 300)
            self.assertAlmostEqual(land, 51, delta=4)
            self.assertLess(road, 30)

    def test_a_broken_tile_is_an_error_of_the_map_server(self):
        for read in (
            lambda: tiles.vector_tile('https://maps.example.com/{z}/{x}/{y}', 14, 1, 1),
            lambda: tiles.elevation_tile(13, 1, 1),
        ):
            with patch('adventures.services.map_pictures.tiles._get') as get, self.assertRaises(tiles.MapSourceError):
                get.return_value.content = b'\x1a\xff'
                read()

    def _answers(self, pages):
        def get(url, **kwargs):
            response = requests.Response()
            response.status_code = 200 if url in pages else 503
            response.json = lambda: pages[url]
            return response
        return patch('adventures.services.map_pictures.tiles.requests.get', side_effect=get)

    def test_a_style_leads_to_the_tiles_its_roads_come_from(self):
        pages = {
            SOURCE: {
                'sources': {'hills': {'url': 'https://maps.example.com/hills'}, 'base': {'url': 'base.json'}},
                'layers': [{'id': 'bg'}, {'source': 'hills', 'source-layer': 'contour'},
                           {'source': 'base', 'source-layer': 'roads'}],
            },
            'https://maps.example.com/SECRET/base.json': {
                'tiles': ['https://maps.example.com/{z}/{x}/{y}'], 'attribution': '<a href="x">&copy; Someone</a>',
            },
        }
        with self._answers(pages):
            self.assertEqual(
                tiles.map_source(), {'tiles': 'https://maps.example.com/{z}/{x}/{y}', 'credit': '© Someone'}
            )

    def test_an_error_never_shows_the_key_in_the_address(self):
        with self._answers({}), self.assertRaises(tiles.MapSourceError) as caught:
            tiles.map_source()
        self.assertEqual(str(caught.exception), 'maps.example.com: 503')
