"""Things a backup used to lose or mix up, each pinned on its own."""

import io
import json
import shutil
import tempfile
import zipfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from adventures.models import (
    Activity, Collection, CollectionComment, ContentImage, Location, Transportation, Trail,
)
from adventures.tests.factories import build_rich_account
from users.models import CustomUser


class BackupFidelityTests(APITestCase):
    def setUp(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media_root)
        override.enable()
        self.addCleanup(override.disable)
        self.owner = CustomUser.objects.create_user(
            username='fid-owner', email='fid-owner@example.com', password='testpassword123'
        )
        self.client.force_authenticate(user=self.owner)

    def export_data(self):
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            return json.loads(archive.read('data.json')), response.content

    def restore(self, content):
        upload = SimpleUploadedFile('backup.zip', content, content_type='application/zip')
        response = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(response.status_code, 200, response.content)

    def test_records_of_same_named_collections_stay_with_their_own_collection(self):
        first = Collection.objects.create(user=self.owner, name='Weekend')
        second = Collection.objects.create(user=self.owner, name='Weekend')
        Transportation.objects.create(user=self.owner, collection=first, type='car', name='Drive A')
        Transportation.objects.create(user=self.owner, collection=second, type='car', name='Drive B')

        data, content = self.export_data()
        refs = {t['name']: t['collection_export_id'] for t in data['transportation']}
        self.assertEqual(sorted(refs.values()), [0, 1])
        self.assertNotEqual(refs['Drive A'], refs['Drive B'])

        self.restore(content)
        drive_a = Transportation.objects.get(name='Drive A')
        drive_b = Transportation.objects.get(name='Drive B')
        self.assertNotEqual(drive_a.collection_id, drive_b.collection_id)

    def test_a_place_with_a_creator_still_round_trips_and_the_import_names_no_creator(self):
        helper = CustomUser.objects.create_user(
            username='fid-helper', email='fid-helper@example.com', password='testpassword123'
        )
        Location.objects.create(user=self.owner, created_by=helper, name='Added by a helper')

        data, content = self.export_data()
        self.assertNotIn('fid-helper', json.dumps(data))
        self.assertNotIn('created_by', json.dumps(data))
        Location.objects.all().delete()
        self.restore(content)

        restored = Location.objects.get(name='Added by a helper')
        self.assertEqual(restored.user_id, self.owner.id)
        self.assertIsNone(restored.created_by_id)

    def test_zero_values_are_kept_not_turned_into_missing(self):
        trip = Collection.objects.create(user=self.owner, name='Flat day')
        Activity.objects.create(
            user=self.owner, collection=trip, name='Stroll', distance=0.0, elevation_gain=0.0,
            calories=0.0, moving_time=timedelta(0),
        )

        data, content = self.export_data()
        exported = data['day_activities'][0]
        self.assertEqual(
            (exported['distance'], exported['elevation_gain'], exported['calories'], exported['moving_time']),
            (0.0, 0.0, 0.0, 0.0),
        )

    def test_everything_the_rich_account_has_survives_a_restore(self):
        friend = CustomUser.objects.create_user(
            username='fid-friend', email='fid-friend@example.com', password='testpassword123', public_profile=True
        )
        build_rich_account(self.owner, friend)
        _, content = self.export_data()

        self.restore(content)

        train = Transportation.objects.get(name='TGV to Annecy')
        self.assertEqual((train.start_code, train.end_code), ('PAR', 'NCY'))
        trail = Trail.objects.get(name='Tête Rousse route')
        self.assertEqual(ContentImage.objects.filter(object_id=trail.id).count(), 1)
        ascent = Activity.objects.get(name='Ascent')
        self.assertEqual(ContentImage.objects.filter(object_id=ascent.id).count(), 1)
        self.assertEqual((ascent.average_heart_rate, ascent.max_heart_rate), (138.0, 171.0))
        run = Activity.objects.get(name='Morning run')
        self.assertEqual((run.external_service_id, run.start_point is not None, run.end_point is not None),
                         ('strava-7', True, True))
        self.assertEqual((run.calories, run.moving_time), (0.0, timedelta(0)))
        comment = CollectionComment.objects.get(body='Book the hut early')
        self.assertIsNotNone(comment.placement)
        self.assertEqual(comment.placement.collection_id, comment.collection_id)
        self.assertEqual(Location.objects.get(pk=comment.placement.object_id).name, 'Refuge du Goûter')

    def test_restored_visits_list_only_the_importer(self):
        # A regression guard: restore names no travelers from the file (it has none), so every visit
        # it creates must get its default traveler, the importer. Without it a visit counts for nobody.
        from adventures.models import Visit

        helper = CustomUser.objects.create_user(
            username='fid-traveler', email='fid-traveler@example.com', password='testpassword123'
        )
        place = Location.objects.create(user=self.owner, name='Shared hut')
        Visit.objects.create(location=place, start_date='2026-01-01T00:00:00Z').travelers.set([self.owner, helper])
        Visit.objects.create(location=place, start_date='2026-02-01T00:00:00Z').travelers.set([helper])

        data, content = self.export_data()
        self.assertNotIn('travelers', json.dumps(data))
        self.assertNotIn('fid-traveler', json.dumps(data))
        # Only the owner's own travel: the visit only the helper took is not theirs to carry.
        [hut] = [entry for entry in data['locations'] if entry['name'] == 'Shared hut']
        self.assertEqual([v['start_date'][:10] for v in hut['visits']], ['2026-01-01'])
        self.restore(content)

        restored = Visit.objects.filter(location__user=self.owner)
        self.assertEqual(restored.count(), 1)
        for visit in restored:
            self.assertEqual(list(visit.travelers.all()), [self.owner])
        self.assertTrue(Location.objects.get(user=self.owner, name='Shared hut').is_visited_status(self.owner))

    def _trip_with_a_visit(self, stop):
        from adventures.models import CollectionItineraryItem, Visit
        from django.contrib.contenttypes.models import ContentType

        trip = Collection.objects.create(user=self.owner, name='Hut trip', type='trip')
        place = Location.objects.create(user=self.owner, name='Trip hut')
        place.collections.add(trip)
        visit = Visit.objects.create(location=place, collection=trip, start_date='2026-01-01T00:00:00Z')
        visit.travelers.set([self.owner])
        if stop:
            CollectionItineraryItem.objects.create(
                collection=trip, content_type=ContentType.objects.get_for_model(Location),
                object_id=place.id, is_global=True, order=0, logged_visit=visit,
            )
        return trip

    def restored_visit_trip(self):
        from adventures.models import Visit
        visit = Visit.objects.get(location__user=self.owner, location__name='Trip hut')
        return visit.collection and visit.collection.name

    def test_a_visit_keeps_its_trip_through_a_restore_with_no_stop_left(self):
        # Removing the stop kept the visit in the trip; a restore must too.
        self._trip_with_a_visit(stop=False)
        _, content = self.export_data()
        Collection.objects.all().delete()
        Location.objects.all().delete()
        self.restore(content)
        self.assertEqual(self.restored_visit_trip(), 'Hut trip')

    def test_an_older_backup_gives_a_marked_visit_the_trip_of_its_stop(self):
        # Backups made before visits carried a trip: the stop it was marked from names it.
        self._trip_with_a_visit(stop=True)
        data, content = self.export_data()
        for location in data['locations']:
            for visit in location['visits']:
                visit.pop('collection_export_id', None)
        buffer = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(buffer, 'w') as target:
            for name in source.namelist():
                body = json.dumps(data) if name == 'data.json' else source.read(name)
                target.writestr(name, body)
        Collection.objects.all().delete()
        Location.objects.all().delete()
        self.restore(buffer.getvalue())
        self.assertEqual(self.restored_visit_trip(), 'Hut trip')

    def test_a_trip_with_no_zone_keeps_no_zone_and_a_file_without_zones_restores_none(self):
        # Q24: no zone is a value of its own, not 'UTC'. A file from before trips had zones has no
        # zone key: its trips come back with none.
        for name, zone in (('No zone', None), ('Chosen UTC', 'UTC'), ('Tokyo', 'Asia/Tokyo'), ('Old file', 'UTC')):
            Collection.objects.create(user=self.owner, name=name, type='trip', timezone=zone)
        data, content = self.export_data()
        self.assertEqual({c['name']: c['timezone'] for c in data['collections']}['No zone'], None)
        for collection in data['collections']:
            if collection['name'] == 'Old file':
                del collection['timezone']
        rewritten = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(rewritten, 'w') as target:
            for item in source.infolist():
                body = json.dumps(data).encode() if item.filename == 'data.json' else source.read(item)
                target.writestr(item, body)
        Collection.objects.all().delete()

        self.restore(rewritten.getvalue())

        self.assertEqual(
            dict(Collection.objects.filter(user=self.owner).values_list('name', 'timezone')),
            {'No zone': None, 'Chosen UTC': 'UTC', 'Tokyo': 'Asia/Tokyo', 'Old file': None},
        )

    def test_a_visit_zone_that_is_not_a_known_zone_restores_as_none(self):
        from adventures.models import Visit

        place = Location.objects.create(user=self.owner, name='Zoned hut')
        for day in (1, 2):
            Visit.objects.create(location=place, start_date=f'2026-01-0{day}T10:00:00Z', timezone='Asia/Tokyo')
        data, content = self.export_data()
        [hut] = [entry for entry in data['locations'] if entry['name'] == 'Zoned hut']
        [bad] = [v for v in hut['visits'] if v['start_date'].startswith('2026-01-02')]
        bad['timezone'] = 'Mars/Olympus_Mons'
        rewritten = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(content)) as source, zipfile.ZipFile(rewritten, 'w') as target:
            for item in source.infolist():
                target.writestr(item, json.dumps(data).encode() if item.filename == 'data.json' else source.read(item))
        Location.objects.all().delete()

        self.restore(rewritten.getvalue())

        zones = Visit.objects.filter(location__name='Zoned hut').order_by('start_date').values_list('timezone', flat=True)
        self.assertEqual(list(zones), ['Asia/Tokyo', None])

    def test_a_visit_cost_restores_with_its_currency_and_none_without_one(self):
        from djmoney.money import Money

        from adventures.models import Visit

        place = Location.objects.create(user=self.owner, name='Priced hut')
        Visit.objects.create(location=place, start_date='2026-01-01T10:00:00Z', cost=Money(12, 'EUR'))
        Visit.objects.create(location=place, start_date='2026-01-02T10:00:00Z')
        _, content = self.export_data()
        Location.objects.all().delete()

        self.restore(content)

        costs = Visit.objects.filter(location__name='Priced hut').order_by('start_date').values_list(
            'cost', 'cost_currency'
        )
        self.assertEqual([(str(a) if a is not None else None, c) for a, c in costs], [('12.00', 'EUR'), (None, None)])
