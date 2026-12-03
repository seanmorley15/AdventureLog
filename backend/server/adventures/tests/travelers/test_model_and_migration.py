"""A visit's travelers default to the location owner, and migration 0092 backfills that, a chunk at a time."""
import importlib
from unittest import mock

from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from adventures.models import Location, Visit
from adventures.tests.travelers.helpers import TravelerTestBase, june

migration = importlib.import_module('adventures.migrations.0092_visit_travelers')


class VisitTravelersDefaultTests(TravelerTestBase):
    def test_a_visit_saved_without_travelers_is_the_owners_until_set(self):
        visit = Visit.objects.create(location=self.hut, start_date=june(1))
        self.assertEqual(list(visit.travelers.all()), [self.owner])
        visit.travelers.set([self.editor])
        self.assertEqual(list(visit.travelers.all()), [self.editor])


class BackfillTravelersTests(TravelerTestBase):
    def _bare_visits(self, count):
        visits = []
        for n in range(count):
            visit = Visit.objects.create(location=self.hut, start_date='2026-06-01T00:00:00Z')
            visit.travelers.clear()
            visits.append(visit)
        return visits

    def test_backfills_the_owner_in_chunks(self):
        bare = self._bare_visits(5)
        kept = self.visit([self.viewer], location=Location.objects.create(user=self.editor, name='Mine'))
        with mock.patch.object(migration, 'CHUNK', 2), CaptureQueriesContext(connection) as queries:
            migration.backfill_travelers(apps, None)
        inserts = [q for q in queries if q['sql'].startswith('INSERT INTO "adventures_visit_travelers"')]
        self.assertEqual(len(inserts), 3)  # 2 + 2 + 1
        for visit in bare:
            self.assertEqual(list(visit.travelers.all()), [self.owner])
        self.assertEqual(list(kept.travelers.all()), [self.viewer])

    def test_running_it_again_adds_nothing(self):
        self._bare_visits(2)
        migration.backfill_travelers(apps, None)
        before = Visit.travelers.through.objects.count()
        migration.backfill_travelers(apps, None)
        self.assertEqual(Visit.travelers.through.objects.count(), before)
