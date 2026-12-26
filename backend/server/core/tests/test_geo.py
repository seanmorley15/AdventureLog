from django.test import TestCase

from core.geo import make_point, point_to_lat_lon, first_usable_lat_lon, parse_lon_lat


class GeoUtilsTests(TestCase):
    def test_make_point_and_point_to_lat_lon(self):
        point = make_point(-73.968285, 40.785091)
        self.assertIsNotNone(point)
        self.assertEqual(point.srid, 4326)
        lat, lon = point_to_lat_lon(point)
        self.assertAlmostEqual(lat, 40.785091)
        self.assertAlmostEqual(lon, -73.968285)

    def test_make_point_returns_none_for_incomplete_coords(self):
        self.assertIsNone(make_point(None, 40.0))
        self.assertIsNone(make_point(-70.0, None))

    def test_first_usable_lat_lon_skips_missing_and_null_island(self):
        self.assertEqual(first_usable_lat_lon(None, None), (None, None))
        self.assertEqual(first_usable_lat_lon(make_point(0, 0)), (None, None))
        lat, lon = first_usable_lat_lon(None, make_point(0, 0), make_point(12.45, 41.9))
        self.assertAlmostEqual(lat, 41.9)
        self.assertAlmostEqual(lon, 12.45)

    def test_parse_lon_lat_treats_empty_and_null_island_as_missing(self):
        self.assertEqual(parse_lon_lat(None, None), (None, None))
        self.assertEqual(parse_lon_lat('', ''), (None, None))
        self.assertEqual(parse_lon_lat(0, 0), (None, None))
        self.assertEqual(parse_lon_lat('0', '0'), (None, None))
        lon, lat = parse_lon_lat('12.453389', '41.902916')
        self.assertAlmostEqual(lon, 12.453389)
        self.assertAlmostEqual(lat, 41.902916)
