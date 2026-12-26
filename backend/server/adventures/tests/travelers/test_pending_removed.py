"""Removing "Did you go?": people waiting to confirm become ordinary travelers, and the questions go."""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

BEFORE = [('adventures', '0100_visit_collection')]
AFTER = [('adventures', '0101_remove_pending_travelers')]


class PendingRemovedMigrationTests(TransactionTestCase):
    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        # The state of every migration applied now: other apps stay at their latest.
        executor = MigrationExecutor(connection)
        return executor._create_project_state(with_applied_migrations=True).apps

    def tearDown(self):
        self.migrate(executor_leaf_nodes())
        super().tearDown()

    def test_a_formerly_pending_traveler_counts_once_started(self):
        apps = self.migrate(BEFORE)
        User = apps.get_model('users', 'CustomUser')
        Location = apps.get_model('adventures', 'Location')
        Visit = apps.get_model('adventures', 'Visit')
        Pending = apps.get_model('adventures', 'VisitTravelerPending')
        Notification = apps.get_model('adventures', 'Notification')
        owner = User.objects.create(username='pr-owner', email='pr-owner@example.com')
        spouse = User.objects.create(username='pr-spouse', email='pr-spouse@example.com')
        hut = Location.objects.create(user=owner, name='Hut')
        visit = Visit.objects.create(location=hut, start_date='2026-06-01T00:00:00Z', end_date='2026-06-01T00:00:00Z')
        visit.travelers.set([owner, spouse])
        Pending.objects.create(visit=visit, user=spouse, added_by=owner)
        Notification.objects.create(user=spouse, kind='visit_confirm', data={'visit_id': str(visit.id)})
        Notification.objects.create(user=spouse, kind='visit_traveler_added', data={'visit_id': str(visit.id)})

        self.migrate(AFTER)
        # The live models below have every later column (``Visit.created_by``, 0104), so read them at the latest.
        self.migrate(executor_leaf_nodes())

        from adventures.models import Notification as Note, Visit as LiveVisit
        from adventures.services.visited import counts_for
        live = LiveVisit.objects.get(pk=visit.pk)
        self.assertTrue(counts_for(live, spouse.pk))
        self.assertEqual(list(Note.objects.filter(user_id=spouse.pk).values_list('kind', flat=True)),
                         ['visit_traveler_added'])


def executor_leaf_nodes():
    executor = MigrationExecutor(connection)
    return executor.loader.graph.leaf_nodes()
