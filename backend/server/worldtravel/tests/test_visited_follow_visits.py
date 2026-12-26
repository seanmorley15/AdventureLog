"""
Q6, Q22, Q31: World Travel follows visits.

A region or city a visit marked (``auto``) goes when the last visit that explains it goes; one the
person marked themselves (``manual``) stays. Unmarking a region a visit explains is refused with
that visit. Every row from before this change is ``manual``.
"""
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

from adventures.models import Location, Visit
from adventures.services import travelers
from adventures.tests.travelers.helpers import TravelerTestBase, june
from core.geo import make_point
from core.testing import make_user
from jobs.testing import run_pending_jobs
from worldtravel.models import City, Country, Region, VisitedCity, VisitedRegion
from worldtravel.services import mark_regions_visited
from worldtravel.visited import visited_totals

BEFORE = [('worldtravel', '0021_cityalias')]
AFTER = [('worldtravel', '0022_visited_source_unique')]


class FollowVisitsTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.norway = Country.objects.create(name='Norway', country_code='NO', coordinates=make_point(8, 61))
        self.nordland = Region.objects.create(id='NO-18', name='Nordland', country=self.norway)
        self.troms = Region.objects.create(id='NO-54', name='Troms', country=self.norway)
        self.reine = City.objects.create(id='NO-18-1', name='Reine', region=self.nordland)
        self.hut.region = self.nordland
        self.hut.city = self.reine
        self.hut.save()

    def rows(self, user, model=VisitedRegion):
        return dict(model.objects.filter(user=user).values_list(
            'region_id' if model is VisitedRegion else 'city_id', 'source'
        ))

    def test_auto_region_removed_when_last_visit_deleted(self):
        first = self.visit([self.owner], june(1))
        second = self.visit([self.owner], june(2))
        travelers.mark_regions_for_travelers(self.hut)
        self.assertEqual(self.rows(self.owner), {'NO-18': 'auto'})
        self.assertEqual(self.rows(self.owner, VisitedCity), {'NO-18-1': 'auto'})

        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/visits/{first.id}/').status_code, 204)
        run_pending_jobs()
        self.assertEqual(self.rows(self.owner), {'NO-18': 'auto'}, 'another visit still explains it')

        self.assertEqual(self.client.delete(f'/api/visits/{second.id}/').status_code, 204)
        run_pending_jobs()
        self.assertEqual(self.rows(self.owner), {})
        self.assertEqual(self.rows(self.owner, VisitedCity), {})

    def test_manual_region_survives(self):
        self.as_user(self.owner)
        response = self.client.post('/api/visited-regions/', {'region': 'NO-18'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        visit = self.visit([self.owner], june(1))
        travelers.mark_regions_for_travelers(self.hut)
        self.assertEqual(self.rows(self.owner), {'NO-18': 'manual'}, 'no auto row beside a manual one')

        self.assertEqual(self.client.delete(f'/api/visits/{visit.id}/').status_code, 204)
        run_pending_jobs()

        self.assertEqual(self.rows(self.owner), {'NO-18': 'manual'})

    def test_hand_marked_city_keeps_the_region_a_visit_marked(self):
        visit = self.visit([self.owner], june(1))
        travelers.mark_regions_for_travelers(self.hut)
        self.assertEqual(self.rows(self.owner), {'NO-18': 'auto'})
        City.objects.create(id='NO-18-2', name='Bodø', region=self.nordland)

        self.as_user(self.owner)
        response = self.client.post('/api/visited-cities/', {'city': 'NO-18-2'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.client.delete(f'/api/visits/{visit.id}/').status_code, 204)
        run_pending_jobs()

        self.assertEqual(self.rows(self.owner), {'NO-18': 'manual'})
        self.assertEqual(self.rows(self.owner, VisitedCity), {'NO-18-2': 'manual'})

    def test_marking_a_visit_marked_region_by_hand_keeps_it(self):
        visit = self.visit([self.owner], june(1))
        travelers.mark_regions_for_travelers(self.hut)

        self.as_user(self.owner)
        response = self.client.post('/api/visited-regions/', {'region': 'NO-18'}, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['source'], 'manual')
        self.assertEqual(self.client.post('/api/visited-regions/', {'region': 'NO-18'}, format='json').status_code, 409)
        self.assertEqual(self.client.delete(f'/api/visits/{visit.id}/').status_code, 204)
        run_pending_jobs()

        self.assertEqual(self.rows(self.owner), {'NO-18': 'manual'})

    def test_nightly_summary_counts_a_user_whose_only_change_is_a_removal(self):
        from io import StringIO

        from django.core.management import call_command

        visit = self.visit([self.owner], june(1))
        travelers.mark_regions_for_travelers(self.hut)
        visit.delete()  # the sync it queues is left unrun: the nightly command does the removing
        out = StringIO()

        call_command('sync_visited_regions', stdout=out)

        self.assertIn('Users with changes: 1', out.getvalue())
        self.assertIn('Removed 2 visited regions and cities', out.getvalue())
        self.assertEqual(self.rows(self.owner), {})

    def test_cotraveler_leaving_drops_their_auto_country(self):
        self.visit([self.owner, self.editor], june(1))
        travelers.mark_regions_for_travelers(self.hut)
        self.as_user(self.editor)
        self.assertEqual(self.client.get('/api/countries/NO/').json()['num_visits'], 1)
        self.assertEqual(visited_totals(self.editor.id), (1, 1))

        response = self.client.post(f'/api/collections/{self.trip.id}/leave/', {'keep_copies': False}, format='json')
        self.assertEqual(response.status_code, 204, response.content)
        run_pending_jobs()

        self.assertEqual(self.rows(self.editor), {})
        self.assertEqual(self.rows(self.editor, VisitedCity), {})
        self.assertEqual(self.client.get('/api/countries/NO/').json()['num_visits'], 0)
        self.assertEqual(visited_totals(self.editor.id), (0, 0))
        # The owner still travelled there.
        self.assertEqual(self.rows(self.owner), {'NO-18': 'auto'})

    def test_unmark_explained_region_refused_with_visit_link(self):
        self.visit([self.owner], june(1), timezone='Europe/Oslo')
        travelers.mark_regions_for_travelers(self.hut)
        self.as_user(self.owner)

        response = self.client.delete('/api/visited-regions/NO-18/')

        self.assertEqual(response.status_code, 409, response.content)
        body = response.json()
        self.assertEqual(body['code'], 'region_has_visits')
        self.assertEqual(body['visits'], [{'location': 'Hut', 'date': '2026-06-01', 'url': f'/locations/{self.hut.id}'}])
        self.assertEqual(self.rows(self.owner), {'NO-18': 'auto'})

        # A manual mark a visit explains is refused the same way; nothing is hidden behind it.
        VisitedRegion.objects.filter(user=self.owner).update(source='manual')
        self.assertEqual(self.client.delete('/api/visited-regions/NO-18/').status_code, 409)
        city = self.client.delete('/api/visited-cities/NO-18-1/')
        self.assertEqual(city.status_code, 409, city.content)
        self.assertEqual(city.json()['code'], 'city_has_visits')

        # A region nothing explains is unmarked as before.
        mark_regions_visited(self.owner.id, ['NO-54'])
        self.assertEqual(self.client.delete('/api/visited-regions/NO-54/').status_code, 204)

    def test_unique_visited_region(self):
        VisitedRegion.objects.create(user=self.owner, region=self.nordland)
        with self.assertRaises(IntegrityError), transaction.atomic():
            VisitedRegion.objects.bulk_create([VisitedRegion(user=self.owner, region=self.nordland)])
        VisitedCity.objects.create(user=self.owner, city=self.reine)
        with self.assertRaises(IntegrityError), transaction.atomic():
            VisitedCity.objects.bulk_create([VisitedCity(user=self.owner, city=self.reine)])
        # The markers never raise on a row that is already there.
        self.assertEqual(mark_regions_visited(self.owner.id, ['NO-18']), set())
        self.assertEqual(VisitedRegion.objects.filter(user=self.owner).count(), 1)

    def test_moving_the_pin_moves_the_auto_region(self):
        self.visit([self.owner, self.editor], june(1))
        travelers.mark_regions_for_travelers(self.hut)

        hut = Location.objects.get(pk=self.hut.pk)
        hut.region = self.troms
        hut.city = None
        hut.save()
        run_pending_jobs()

        for user in (self.owner, self.editor):
            self.assertEqual(self.rows(user), {'NO-54': 'auto'})
            self.assertEqual(self.rows(user, VisitedCity), {})

    def test_visit_moved_to_the_future_stops_counting(self):
        visit = self.visit([self.owner], june(1))
        travelers.mark_regions_for_travelers(self.hut)

        visit = Visit.objects.get(pk=visit.pk)
        visit.start_date = june(1).replace(year=2099)
        visit.save()
        run_pending_jobs()

        self.assertEqual(self.rows(self.owner), {})


class MigrationKeepsRowsManualTests(TransactionTestCase):
    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        return MigrationExecutor(connection)._create_project_state(with_applied_migrations=True).apps

    def tearDown(self):
        self.migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
        super().tearDown()

    def test_migration_keeps_existing_rows_manual(self):
        user = make_user('mig-owner')
        country = Country.objects.create(name='Norway', country_code='NO', coordinates=make_point(8, 61))
        region = Region.objects.create(id='NO-18', name='Nordland', country=country)
        city = City.objects.create(id='NO-18-1', name='Reine', region=region)

        old = self.migrate(BEFORE)
        OldRegion = old.get_model('worldtravel', 'VisitedRegion')
        OldCity = old.get_model('worldtravel', 'VisitedCity')
        # bulk_create skips save(), so old servers could hold the same mark twice.
        kept = OldRegion.objects.create(user_id=user.id, region_id=region.id)
        OldRegion.objects.bulk_create([OldRegion(user_id=user.id, region_id=region.id)])
        kept_city = OldCity.objects.create(user_id=user.id, city_id=city.id)
        OldCity.objects.bulk_create([OldCity(user_id=user.id, city_id=city.id)])

        self.migrate(AFTER)

        self.assertEqual(list(VisitedRegion.objects.values_list('id', 'source')), [(kept.id, 'manual')])
        self.assertEqual(list(VisitedCity.objects.values_list('id', 'source')), [(kept_city.id, 'manual')])

        # A visit explains it; deleting that visit leaves the old mark alone.
        hut = Location.objects.create(user=user, name='Hut', region=region, city=city)
        visit = Visit.objects.create(location=hut, start_date=june(1))
        visit.travelers.set([user])
        travelers.mark_regions_for_travelers(hut)
        visit.delete()
        run_pending_jobs()

        self.assertEqual(list(VisitedRegion.objects.values_list('id', 'source')), [(kept.id, 'manual')])
        self.assertEqual(list(VisitedCity.objects.values_list('id', 'source')), [(kept_city.id, 'manual')])
