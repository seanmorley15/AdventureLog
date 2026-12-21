"""Q24: the 'UTC' that trips made before trips had a time zone were given becomes no zone."""
from datetime import datetime, timezone as dt_timezone

from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import TransactionTestCase

BEFORE = [('adventures', '0102_activity_trail_set_null')]
AFTER = [('adventures', '0103_legacy_utc_trip_zone')]
ZONES_ADDED = '0078_itinerary_days_placements'


def utc(year, month, day):
    return datetime(year, month, day, 12, tzinfo=dt_timezone.utc)


def leaf_nodes():
    return MigrationExecutor(connection).loader.graph.leaf_nodes()


class LegacyZoneMigrationTests(TransactionTestCase):
    def migrate(self, targets):
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(targets)
        executor = MigrationExecutor(connection)
        return executor._create_project_state(with_applied_migrations=True).apps

    def setUp(self):
        super().setUp()
        self.zones_added = MigrationRecorder.Migration.objects.get(app='adventures', name=ZONES_ADDED)
        self.applied = self.zones_added.applied

    def tearDown(self):
        MigrationRecorder.Migration.objects.filter(pk=self.zones_added.pk).update(applied=self.applied)
        self.migrate(leaf_nodes())
        super().tearDown()

    def trips(self, apps, **created):
        User = apps.get_model('users', 'CustomUser')
        Collection = apps.get_model('adventures', 'Collection')
        owner = User.objects.create(username='lz-owner', email='lz-owner@example.com')
        made = {}
        for name, when in created.items():
            trip = Collection.objects.create(user=owner, name=name, type='trip', timezone='UTC')
            if when is not None:
                Collection.objects.filter(pk=trip.pk).update(created_at=when)
            made[name] = trip.pk
        return made

    def zones(self, made):
        from adventures.models import Collection

        return {name: Collection.objects.get(pk=pk).timezone for name, pk in made.items()}

    def test_an_old_utc_trip_loses_its_placeholder_and_a_new_one_keeps_utc(self):
        apps = self.migrate(BEFORE)
        made = self.trips(apps, old=utc(2026, 9, 1), new=None)
        Collection = apps.get_model('adventures', 'Collection')
        tokyo = Collection.objects.create(
            user_id=Collection.objects.get(pk=made['old']).user_id, name='tokyo', type='trip', timezone='Asia/Tokyo',
        )
        Collection.objects.filter(pk=tokyo.pk).update(created_at=utc(2026, 9, 1))

        self.migrate(AFTER)

        self.assertEqual(self.zones(made), {'old': None, 'new': 'UTC'})
        self.assertEqual(self.zones({'tokyo': tokyo.pk}), {'tokyo': 'Asia/Tokyo'})

    def test_the_cutoff_is_when_this_server_added_trip_zones(self):
        # A server that upgraded on 30 Nov 2026 gave every trip made until then the placeholder,
        # even those made after the zone feature was written (5 Oct 2026).
        MigrationRecorder.Migration.objects.filter(pk=self.zones_added.pk).update(applied=utc(2026, 11, 30))
        apps = self.migrate(BEFORE)
        made = self.trips(apps, before_upgrade=utc(2026, 11, 1), after_upgrade=utc(2026, 12, 2))

        self.migrate(AFTER)

        self.assertEqual(self.zones(made), {'before_upgrade': None, 'after_upgrade': 'UTC'})
