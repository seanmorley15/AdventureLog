import json
from io import StringIO
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from adventures.models import Location, Visit
from adventures.services.visited import sync_auto_visited, visits_explaining
from core.geo import make_point
from users.models import CustomUser
from worldtravel.management.commands.download_countries import Command
from worldtravel.models import City, CityAlias, Country, Region, VisitedCity, VisitedRegion
from worldtravel.replaced_regions import REPLACED_REGIONS
from worldtravel.services import resolve_city
from worldtravel.territories import pair_cities
from worldtravel.tests.test_download_json import TempStorageMixin


class PairCitiesTests(SimpleTestCase):
    def test_cities_with_the_same_name_once_on_each_side_are_paired(self):
        pairs = pair_cities([('a1', 'San Juan'), ('a2', 'Ponce')], [('b1', 'Ponce'), ('b2', 'San Juan')])

        self.assertEqual(sorted(pairs), [('a1', 'b2'), ('a2', 'b1')])

    def test_accents_and_case_do_not_matter(self):
        self.assertEqual(pair_cities([('a', 'Añasco')], [('b', 'anasco')]), [('a', 'b')])

    def test_a_name_that_appears_twice_on_either_side_is_not_paired(self):
        self.assertEqual(pair_cities([('a1', 'Ponce'), ('a2', 'Ponce')], [('b', 'Ponce')]), [])
        self.assertEqual(pair_cities([('a', 'Ponce')], [('b1', 'Ponce'), ('b2', 'Ponce')]), [])

    def test_cities_with_no_partner_or_no_name_are_not_paired(self):
        self.assertEqual(pair_cities([('a', 'Bayamón'), ('c', '')], [('b', 'Ponce'), ('d', '')]), [])


class MergeTerritoryCitiesTests(SimpleTestCase):
    """The importer step that keeps a territory's cities on the territory. Works on the temporary tables only."""

    def setUp(self):
        self.command = Command()
        self.command.stdout = StringIO()

    def _run(self, countries, regions, cities):
        with self.command._temp_db() as conn:
            for code, name, lon, lat in countries:
                conn.execute(
                    'INSERT INTO temp_countries (country_code, name, native, longitude, latitude) VALUES (?, ?, ?, ?, ?)',
                    (code, name, '', lon, lat),
                )
            for region_id, name, region_type, code, lon, lat in regions:
                conn.execute(
                    'INSERT INTO temp_regions (id, name, native, type, country_code, longitude, latitude) VALUES (?, ?, ?, ?, ?, ?, ?)',
                    (region_id, name, '', region_type, code, lon, lat),
                )
            for city_id, name, region_id, lon, lat in cities:
                conn.execute(
                    'INSERT INTO temp_cities (id, name, region_id, longitude, latitude) VALUES (?, ?, ?, ?, ?)',
                    (city_id, name, region_id, lon, lat),
                )
            self.command._merge_territory_cities(conn)
            where = dict(conn.execute('SELECT id, region_id FROM temp_cities').fetchall())
            aliases = dict(conn.execute('SELECT old_id, new_id FROM temp_city_aliases').fetchall())
            return where, aliases

    COUNTRIES = [('US', 'United States', -97.0, 38.0), ('PR', 'Puerto Rico', -66.5, 18.25)]
    REGIONS = [
        ('US-AL', 'Alabama', 'state', 'US', -86.8, 32.8),
        ('US-GA', 'Georgia', 'state', 'US', -83.6, 33.0),
        ('US-AK', 'Alaska', 'state', 'US', -149.5, 64.2),
        ('US-PR', 'Puerto Rico', 'outlying area', 'US', -66.5, 18.25),
        ('PR-SJ', 'San Juan', 'municipality', 'PR', -66.1, 18.45),
        ('PR-PO', 'Ponce', 'municipality', 'PR', -66.6, 18.0),
    ]

    def test_a_city_listed_on_both_sides_is_dropped_from_the_parent_and_aliased(self):
        where, aliases = self._run(self.COUNTRIES, self.REGIONS, [
            ('US-PR-1', 'San Juan', 'US-PR', -66.1, 18.45),
            ('PR-SJ-1', 'San Juan', 'PR-SJ', -66.1, 18.45),
        ])

        self.assertEqual(where, {'PR-SJ-1': 'PR-SJ'})
        self.assertEqual(aliases, {'US-PR-1': 'PR-SJ-1'})

    def test_two_cities_with_one_name_are_the_same_town_even_when_the_dataset_places_them_far_apart(self):
        # The dataset puts some of them thousands of kilometres from their own island.
        where, aliases = self._run(self.COUNTRIES, self.REGIONS, [
            ('US-PR-1', 'Ponce', 'US-PR', 20.0, 45.0),
            ('PR-PO-1', 'Ponce', 'PR-PO', -66.6, 18.0),
        ])

        self.assertEqual(aliases, {'US-PR-1': 'PR-PO-1'})
        self.assertNotIn('US-PR-1', where)

    def test_any_other_city_moves_to_the_nearest_region_of_the_country(self):
        where, aliases = self._run(self.COUNTRIES, self.REGIONS, [
            ('US-PR-2', 'Bayamón', 'US-PR', -66.17, 18.4),
            ('US-PR-3', 'Yauco', 'US-PR', -66.85, 18.04),
        ])

        self.assertEqual(where, {'US-PR-2': 'PR-SJ', 'US-PR-3': 'PR-PO'})
        self.assertEqual(aliases, {})

    def test_a_city_with_no_position_or_far_from_every_region_stays_where_it_is(self):
        where, _ = self._run(self.COUNTRIES, self.REGIONS, [
            ('US-PR-4', 'Nowhere', 'US-PR', None, None),
            ('US-PR-5', 'Far away', 'US-PR', 10.0, 50.0),
        ])

        self.assertEqual(where, {'US-PR-4': 'US-PR', 'US-PR-5': 'US-PR'})

    def test_ordinary_regions_are_left_alone(self):
        where, aliases = self._run(self.COUNTRIES, self.REGIONS, [
            ('US-AL-1', 'San Juan', 'US-AL', -86.8, 32.8),
            ('US-GA-1', 'Atlanta', 'US-GA', -84.4, 33.7),
            ('PR-SJ-1', 'San Juan', 'PR-SJ', -66.1, 18.45),
        ])

        self.assertEqual(where, {'US-AL-1': 'US-AL', 'US-GA-1': 'US-GA', 'PR-SJ-1': 'PR-SJ'})
        self.assertEqual(aliases, {})

    def test_merging_twice_changes_nothing_more(self):
        cities = [
            ('US-PR-1', 'San Juan', 'US-PR', -66.1, 18.45),
            ('US-PR-2', 'Bayamón', 'US-PR', -66.17, 18.4),
            ('PR-SJ-1', 'San Juan', 'PR-SJ', -66.1, 18.45),
        ]
        with self.command._temp_db() as conn:
            for code, name, lon, lat in self.COUNTRIES:
                conn.execute('INSERT INTO temp_countries (country_code, name, native, longitude, latitude) VALUES (?, ?, ?, ?, ?)', (code, name, '', lon, lat))
            for region_id, name, region_type, code, lon, lat in self.REGIONS:
                conn.execute('INSERT INTO temp_regions (id, name, native, type, country_code, longitude, latitude) VALUES (?, ?, ?, ?, ?, ?, ?)', (region_id, name, '', region_type, code, lon, lat))
            for city_id, name, region_id, lon, lat in cities:
                conn.execute('INSERT INTO temp_cities (id, name, region_id, longitude, latitude) VALUES (?, ?, ?, ?, ?)', (city_id, name, region_id, lon, lat))
            self.command._merge_territory_cities(conn)
            first = conn.execute('SELECT id, region_id FROM temp_cities ORDER BY id').fetchall()
            self.command._merge_territory_cities(conn)
            second = conn.execute('SELECT id, region_id FROM temp_cities ORDER BY id').fetchall()

        self.assertEqual(first, second)


class RemapMergedCitiesTests(TestCase):
    """What happens to a user's visits and places when the duplicate they pointed at is dropped."""

    def setUp(self):
        self.command = Command()
        self.command.stdout = StringIO()
        self.user = CustomUser.objects.create_user(username='remap', email='remap@example.com', password='testpassword123')
        self.other = CustomUser.objects.create_user(username='remap-other', email='remap-other@example.com', password='testpassword123')
        us = Country.objects.create(name='United States', country_code='US')
        pr = Country.objects.create(name='Puerto Rico', country_code='PR')
        us_pr = Region.objects.create(id='US-PR', name='Puerto Rico', country=us, territory=pr)
        san_juan = Region.objects.create(id='PR-SJ', name='San Juan', country=pr)
        self.old = City.objects.create(id='US-PR-1', name='San Juan', region=us_pr)
        self.new = City.objects.create(id='PR-SJ-1', name='San Juan', region=san_juan)

    def _remap(self, aliases):
        with self.command._temp_db() as conn:
            for old_id, new_id in aliases.items():
                conn.execute('INSERT INTO temp_city_aliases (old_id, new_id) VALUES (?, ?)', (old_id, new_id))
            self.command._remap_merged_cities(conn)

    def test_a_visit_to_the_dropped_city_moves_to_the_one_it_was_merged_into(self):
        VisitedCity.objects.create(user=self.user, city=self.old)

        self._remap({'US-PR-1': 'PR-SJ-1'})

        self.assertEqual(list(VisitedCity.objects.filter(user=self.user).values_list('city_id', flat=True)), ['PR-SJ-1'])

    def test_a_user_who_visited_both_keeps_one_visit(self):
        VisitedCity.objects.create(user=self.user, city=self.old)
        VisitedCity.objects.create(user=self.user, city=self.new)
        VisitedCity.objects.create(user=self.other, city=self.old)

        self._remap({'US-PR-1': 'PR-SJ-1'})

        self.assertEqual(list(VisitedCity.objects.filter(user=self.user).values_list('city_id', flat=True)), ['PR-SJ-1'])
        self.assertEqual(list(VisitedCity.objects.filter(user=self.other).values_list('city_id', flat=True)), ['PR-SJ-1'])

    def test_a_place_in_the_dropped_city_is_pointed_at_the_merged_one(self):
        place = Location.objects.create(user=self.user, name='Fort', coordinates=make_point(-66.1, 18.45), city=self.old)

        self._remap({'US-PR-1': 'PR-SJ-1'})

        place.refresh_from_db()
        self.assertEqual(place.city_id, 'PR-SJ-1')

    def test_nothing_is_touched_when_the_target_is_missing(self):
        VisitedCity.objects.create(user=self.user, city=self.old)

        self._remap({'US-PR-1': 'PR-XX-9'})

        self.assertEqual(list(VisitedCity.objects.filter(user=self.user).values_list('city_id', flat=True)), ['US-PR-1'])

    def test_an_empty_alias_table_does_nothing(self):
        VisitedCity.objects.create(user=self.user, city=self.old)

        self._remap({})

        self.assertTrue(VisitedCity.objects.filter(user=self.user, city=self.old).exists())

    def test_the_dropped_id_is_remembered_as_an_alias(self):
        self._remap({'US-PR-1': 'PR-SJ-1'})

        self.assertEqual(CityAlias.objects.get(old_id='US-PR-1').city_id, 'PR-SJ-1')

    def test_remapping_twice_keeps_one_alias(self):
        self._remap({'US-PR-1': 'PR-SJ-1'})
        self._remap({'US-PR-1': 'PR-SJ-1'})

        self.assertEqual(CityAlias.objects.filter(old_id='US-PR-1').count(), 1)

    def test_an_alias_the_data_no_longer_has_is_dropped(self):
        CityAlias.objects.create(old_id='US-PR-7', city=self.new)

        self._remap({'US-PR-1': 'PR-SJ-1'})

        self.assertFalse(CityAlias.objects.filter(old_id='US-PR-7').exists())
        self.assertTrue(CityAlias.objects.filter(old_id='US-PR-1').exists())

    def test_no_alias_is_made_for_a_missing_target(self):
        self._remap({'US-PR-1': 'PR-XX-9'})

        self.assertFalse(CityAlias.objects.exists())


class ResolveCityTests(TestCase):
    def setUp(self):
        pr = Country.objects.create(name='Puerto Rico', country_code='PR')
        region = Region.objects.create(id='PR-SJ', name='San Juan', country=pr)
        self.city = City.objects.create(id='PR-SJ-1', name='San Juan', region=region)
        CityAlias.objects.create(old_id='US-PR-1', city=self.city)

    def test_a_current_id_finds_its_city(self):
        self.assertEqual(resolve_city('PR-SJ-1'), self.city)

    def test_an_id_from_before_the_merge_finds_the_city_it_was_merged_into(self):
        self.assertEqual(resolve_city('US-PR-1'), self.city)

    def test_an_unknown_or_empty_id_finds_nothing(self):
        self.assertIsNone(resolve_city('US-PR-999'))
        self.assertIsNone(resolve_city(''))
        self.assertIsNone(resolve_city(None))


class WorldDataUpdateTests(TempStorageMixin, TestCase):
    """A new dataset version moves, replaces and drops places. What people marked and saved goes along."""

    def setUp(self):
        super().setUp()
        self.country = Country.objects.create(name='Italy', country_code='IT')
        self.old_region = Region.objects.create(id='IT-45', name='Emilia-Romagna', country=self.country)
        self.new_region = Region.objects.create(id='IT-FC', name='Forlì-Cesena', country=self.country)
        self.old = City.objects.create(id='IT-45-137611', name='Cesena', region=self.old_region)
        self.new = City.objects.create(id='IT-FC-137611', name='Cesena', region=self.new_region)
        self.user = CustomUser.objects.create_user(username='mover', email='mover@example.com', password='testpassword123')
        self.other = CustomUser.objects.create_user(username='both', email='both@example.com', password='testpassword123')

    REGIONS = {'IT-45': 'Emilia-Romagna', 'IT-FC': 'Forlì-Cesena'}

    def _import(self, regions=REGIONS, cities=(('IT-FC', 137611, 'Cesena'),), replaced=None, version='v2'):
        """Run the whole command on a small dataset."""
        data = [{
            'name': 'Italy', 'iso2': 'IT', 'subregion': '', 'capital': 'Rome', 'longitude': '12.8', 'latitude': '42.8',
            'states': [
                {
                    'name': name, 'iso2': region_id.split('-', 1)[1],
                    'cities': [{'id': number, 'name': city} for at, number, city in cities if at == region_id],
                }
                for region_id, name in regions.items()
            ],
        }]

        def download(command, path):
            self.storage.save(path, ContentFile(json.dumps(data).encode()))
            return True

        module = 'worldtravel.management.commands.download_countries'
        with (
            patch(f'{module}.COUNTRY_REGION_JSON_VERSION', version), patch(f'{module}.save_country_flag'),
            patch.object(Command, '_download_json', download), patch.dict(REPLACED_REGIONS, replaced or {}, clear=True),
        ):
            out = StringIO()
            call_command('download_countries', stdout=out)
        return out.getvalue()

    def test_visited_marks_and_locations_move_with_the_city(self):
        VisitedCity.objects.create(user=self.user, city=self.old)
        VisitedCity.objects.create(user=self.other, city=self.old)
        VisitedCity.objects.create(user=self.other, city=self.new)
        location = Location.objects.create(user=self.user, name='Rocca', city=self.old, region=self.old_region)

        self._import()

        self.assertEqual(
            sorted(VisitedCity.objects.values_list('user__username', 'city_id')),
            [('both', 'IT-FC-137611'), ('mover', 'IT-FC-137611')],
        )
        location.refresh_from_db()
        self.assertEqual((location.city_id, location.region_id), ('IT-FC-137611', 'IT-45'))
        self.assertFalse(City.objects.filter(id='IT-45-137611').exists())

    def test_the_region_a_visited_city_moved_to_is_marked_and_the_old_mark_stays(self):
        VisitedCity.objects.create(user=self.user, city=self.old, source='auto')
        VisitedRegion.objects.create(user=self.user, region=self.old_region)

        self._import()

        self.assertEqual(
            dict(VisitedRegion.objects.values_list('region_id', 'source')), {'IT-45': 'manual', 'IT-FC': 'auto'}
        )

    def test_both_regions_stay_marked_when_the_city_of_a_visited_location_moves(self):
        location = Location.objects.create(user=self.user, name='Duomo', city=self.old, region=self.old_region)
        visit = Visit.objects.create(location=location, start_date='2020-05-01T12:00Z', end_date='2020-05-01T12:00Z')
        visit.travelers.add(self.user)
        sync_auto_visited(self.user.id)

        self._import()
        sync_auto_visited(self.user.id)

        self.assertEqual(
            set(VisitedRegion.objects.values_list('region_id', 'source')), {('IT-45', 'auto'), ('IT-FC', 'auto')}
        )
        for region_id in ('IT-45', 'IT-FC'):
            self.assertEqual([found['location'] for found in visits_explaining(self.user, region_id=region_id)], ['Duomo'])

    def test_marks_and_locations_move_to_the_region_that_replaced_theirs(self):
        old = Region.objects.create(id='IT-OLD', name='Forlì', country=self.country)
        gone = Region.objects.create(id='IT-GONE', name='Nowhere', country=self.country)
        VisitedRegion.objects.create(user=self.user, region=old, source='manual')
        VisitedRegion.objects.create(user=self.user, region=self.new_region, source='auto')
        VisitedRegion.objects.create(user=self.other, region=old, source='auto')
        VisitedRegion.objects.create(user=self.other, region=self.old_region)
        VisitedRegion.objects.create(user=self.other, region=gone)
        location = Location.objects.create(user=self.user, name='Rocca', region=old)

        self._import(replaced={'IT-OLD': 'IT-FC', 'IT-45': 'IT-FC', 'IT-GONE': 'IT-NONE'})

        self.assertEqual(
            set(VisitedRegion.objects.values_list('user__username', 'region_id', 'source')),
            {
                ('mover', 'IT-FC', 'manual'), ('both', 'IT-FC', 'auto'),
                # Still in the data, and one whose replacement is not: both stay.
                ('both', 'IT-45', 'manual'), ('both', 'IT-GONE', 'manual'),
            },
        )
        location.refresh_from_db()
        self.assertEqual(location.region_id, 'IT-FC')
        self.assertFalse(Region.objects.filter(id='IT-OLD').exists())

    def test_a_location_in_a_region_that_was_split_goes_where_its_city_went(self):
        old = Region.objects.create(id='IT-OLD', name='Romagna', country=self.country)
        dropped = City.objects.create(id='IT-OLD-5', name='Dropped', region=old)
        self.old.region = old
        self.old.save()
        for name, city in (('moved', self.old), ('dropped', dropped), ('none', None)):
            Location.objects.create(user=self.user, name=name, region=old, city=city)

        self._import(replaced={'IT-OLD': 'IT-45'})

        self.assertEqual(
            dict(Location.objects.values_list('name', 'region_id')),
            {'moved': 'IT-FC', 'dropped': 'IT-45', 'none': 'IT-45'},
        )
        dropped.refresh_from_db()
        self.assertEqual(dropped.region_id, 'IT-45')
        self.assertFalse(Region.objects.filter(id='IT-OLD').exists())

    def test_a_region_not_on_the_list_is_found_by_its_name_or_by_where_its_cities_went(self):
        old = {
            'IT-F': 'Forlì Cesena',  # the same name under a new id
            'IT-X': 'Romagna',  # another name, and its city is in Forlì-Cesena now
            'IT-Y': 'Nowhere',  # nothing to go by
        }
        for region_id, name in old.items():
            Region.objects.create(id=region_id, name=name, country=self.country)
            VisitedRegion.objects.create(user=self.user if region_id == 'IT-X' else self.other, region_id=region_id)
        City.objects.filter(id='IT-45-137611').update(region_id='IT-X')
        City.objects.create(id='IT-X-8', name='Dropped', region_id='IT-X')

        out = self._import()

        self.assertEqual(
            set(VisitedRegion.objects.values_list('user__username', 'region_id')),
            {('both', 'IT-FC'), ('mover', 'IT-FC'), ('both', 'IT-Y')},
        )
        self.assertIn("['IT-Y']", out)

    def test_regions_that_swapped_codes_keep_their_marks_and_locations(self):
        for region_id, user in (('IT-45', self.user), ('IT-FC', self.other)):
            VisitedRegion.objects.create(user=user, region_id=region_id)
            Location.objects.create(user=user, name=region_id, region_id=region_id)
        VisitedCity.objects.create(user=self.user, city=self.new)
        kept = City.objects.create(id='IT-45-8', name='Dropped', region=self.old_region)
        VisitedCity.objects.create(user=self.other, city=kept)
        swapped = {'IT-45': 'Forlì-Cesena', 'IT-FC': 'Emilia-Romagna'}
        cities = [('IT-45', 137611, 'Cesena')]

        for version in ('v2', 'v3'):  # The second time there is nothing left to swap.
            self._import(regions=swapped, cities=cities, version=version)

            self.assertEqual(
                set(VisitedRegion.objects.values_list('user__username', 'region__name')),
                {('mover', 'Emilia-Romagna'), ('mover', 'Forlì-Cesena'), ('both', 'Forlì-Cesena')},
            )
            self.assertEqual(
                dict(Location.objects.values_list('user__username', 'region__name')),
                {'mover': 'Emilia-Romagna', 'both': 'Forlì-Cesena'},
            )
            kept.refresh_from_db()
            self.assertEqual(kept.region.name, 'Emilia-Romagna')

    def test_a_mark_made_by_hand_stays_one_when_a_visit_marked_the_new_city(self):
        VisitedCity.objects.create(user=self.user, city=self.old, source='manual')
        VisitedCity.objects.create(user=self.user, city=self.new, source='auto')

        self._import()

        self.assertEqual(list(VisitedCity.objects.values_list('city_id', 'source')), [('IT-FC-137611', 'manual')])

    def test_an_import_that_was_interrupted_changes_nothing_and_runs_again(self):
        self._import(regions={**self.REGIONS, 'IT-OLD': 'Romagna'}, version='v1')
        VisitedRegion.objects.create(user=self.user, region_id='IT-OLD')
        regions = {'IT-45': 'New name', 'IT-FC': 'Forlì-Cesena'}
        with patch.object(Command, '_cleanup_obsolete_records', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self._import(regions=regions, replaced={'IT-OLD': 'IT-FC'})
        self.assertEqual(Region.objects.get(id='IT-45').name, 'Emilia-Romagna')
        self.assertEqual(VisitedRegion.objects.get().region_id, 'IT-OLD')

        self.assertNotIn('already imported', self._import(regions=regions, replaced={'IT-OLD': 'IT-FC'}))

        self.assertEqual(Region.objects.get(id='IT-45').name, 'New name')
        self.assertEqual(VisitedRegion.objects.get().region_id, 'IT-FC')
        self.assertIn('already imported', self._import())

    def test_a_damaged_file_is_downloaded_again_on_the_next_start(self):
        path = 'countries+regions+states-v2.json'
        self.storage.save(path, ContentFile(b'[{"name": "Ital'))
        Country.objects.update(native_name=None)

        self.assertIn('damaged', self._import())

        self.assertFalse(self.storage.exists(path))
        self.assertIn('imported successfully', self._import())

    def test_only_what_nobody_uses_is_deleted_when_the_dataset_drops_it(self):
        atlantis = Country.objects.create(name='Atlantis', country_code='XA')
        ids = {}
        for use in ('city', 'region', 'location', 'nobody'):
            region = Region.objects.create(id=f'IT-{use}', name=use, country=self.country)
            ids[use] = City.objects.create(id=f'IT-{use}-9{len(ids)}', name=use, region=region)
        VisitedCity.objects.create(user=self.user, city=ids['city'])
        VisitedRegion.objects.create(user=self.user, region=ids['region'].region)
        VisitedRegion.objects.create(
            user=self.user, region=Region.objects.create(id='XA-00', name='Atlantis', country=atlantis)
        )
        location = Location.objects.create(
            user=self.user, name='Bar', city=ids['location'], region=ids['location'].region
        )
        Country.objects.create(name='Nowhere', country_code='XN')

        self._import()

        self.assertEqual(VisitedCity.objects.count(), 1)
        self.assertEqual(VisitedRegion.objects.count(), 2)
        location.refresh_from_db()
        self.assertEqual((location.city_id, location.region_id), ('IT-location-92', 'IT-location'))
        self.assertEqual(
            set(Region.objects.values_list('id', flat=True)),
            {'IT-45', 'IT-FC', 'IT-city', 'IT-region', 'IT-location', 'XA-00'},
        )
        self.assertEqual(
            set(City.objects.values_list('id', flat=True)), {'IT-FC-137611', 'IT-city-90', 'IT-location-92'}
        )
        self.assertEqual(set(Country.objects.values_list('country_code', flat=True)), {'IT', 'XA'})
        # A country with no stored native name makes every start import again.
        self.assertFalse(Country.objects.filter(country_code='XA', native_name=None).exists())

    def test_an_old_backup_finds_the_moved_city(self):
        self.old.delete()

        self.assertEqual(resolve_city('IT-45-137611'), self.new)
        # Only the whole number counts, and only in the same country.
        self.assertIsNone(resolve_city('IT-45-37611'))
        self.assertIsNone(resolve_city('FR-45-137611'))
        self.assertIsNone(resolve_city('137611'))
