"""
The rules of a single visit: who sees it, who may change it or take someone off it, when it has
started (by its own time zone), and "Did you go?" for someone named on a planned visit.
"""
import itertools
from datetime import date, datetime, timedelta, timezone as tz
from unittest import mock

from django.contrib.contenttypes.models import ContentType
from django.core.files.base import ContentFile
from django.utils import timezone

from adventures.access.file_permissions import check_file_permission
from adventures.models import (
    Activity, Collection, CollectionGuestLink, CollectionItineraryItem, ContentAttachment, ContentImage, Location,
    Notification, Visit, VisitTravelerPending,
)
from adventures.services.day_plan import convert_collection, place_object
from adventures.services.travelers import mark_regions_for_travelers, visited_by
from adventures.services.user_stats import UserStatsService
from adventures.services.visit_confirm import ask_due
from adventures.services.visited import has_started, started_q
from adventures.tests.base import make_user
from adventures.tests.factories import PNG, ensure_geography
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, utc
from jobs.testing import queued_jobs
from worldtravel.models import VisitedRegion


class RemovalRuleTests(TravelerTestBase):
    """Only the location owner takes someone else off (and they are told); everyone else only themselves."""

    def setUp(self):
        super().setUp()
        self.trip_visit = self.visit([self.owner, self.editor, self.viewer], utc(2026, 6, 1), end_date=utc(2026, 6, 2))

    def _set(self, user, people):
        self.as_user(user)
        return self.client.patch(
            f'/api/visits/{self.trip_visit.id}/', {'traveler_uuids': [str(p.uuid) for p in people]}, format='json'
        )

    def test_an_editor_cannot_take_someone_else_off(self):
        response = self._set(self.editor, [self.owner, self.editor])
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.data['code'], 'traveler_removal_not_allowed')
        self.assertEqual(self.names(self.trip_visit), ['editor', 'owner', 'viewer'])

    def test_an_editor_may_take_themself_off_and_add_people(self):
        newcomer = make_user('newcomer')
        self.trip.shared_with.add(newcomer)
        response = self._set(self.editor, [self.owner, self.viewer, newcomer])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.names(self.trip_visit), ['newcomer', 'owner', 'viewer'])
        self.assertFalse(Notification.objects.filter(kind='visit_traveler_removed').exists())

    def test_the_owner_takes_someone_off_and_they_are_told_in_the_app(self):
        response = self._set(self.owner, [self.owner, self.editor])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.names(self.trip_visit), ['editor', 'owner'])
        note = Notification.objects.get(user=self.viewer, kind='visit_traveler_removed')
        self.assertEqual(note.actor_user, self.owner)
        self.assertEqual(note.data['location_name'], 'Hut')
        self.assertEqual(note.data['visit_id'], str(self.trip_visit.id))
        self.assertEqual((note.data['start_date'], note.data['end_date']), ('2026-06-01', '2026-06-02'))
        self.assertEqual(queued_jobs('adventures.send_traveler_added_email').count(), 0)
        self.assertFalse(Notification.objects.filter(user=self.editor).exists())

    def test_leaving_still_works_for_anyone(self):
        self.as_user(self.viewer)
        self.assertEqual(self.client.post(f'/api/visits/{self.trip_visit.id}/leave/').status_code, 200)
        self.assertEqual(self.names(self.trip_visit), ['editor', 'owner'])
        self.assertFalse(Notification.objects.filter(kind='visit_traveler_removed').exists())


class NotEditableTests(TravelerTestBase):
    """A visit on the work trip's dates whose only traveler is on another trip the editor is not on."""

    def setUp(self):
        super().setUp()
        self.partner = make_user('partner')
        other = Collection.objects.create(user=self.owner, name='Private', type='trip')
        other.shared_with.add(self.partner)
        self.hut.collections.add(other)
        self.theirs = self.visit([self.partner], utc(2026, 6, 2), end_date=utc(2026, 6, 2), notes='Theirs')

    def test_the_editor_sees_it_but_cannot_change_it(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.get(f'/api/visits/{self.theirs.id}/').status_code, 200)
        response = self.client.patch(f'/api/visits/{self.theirs.id}/', {'notes': 'Mine'}, format='json')
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.data['code'], 'visit_not_editable')
        activity = self.client.post('/api/activities/', {'visit': str(self.theirs.id), 'name': 'Run'}, format='json')
        self.assertEqual(activity.data['code'], 'visit_not_editable')
        image = self.client.post(
            '/api/images/', {'content_type': 'visit', 'object_id': str(self.theirs.id), 'immich_id': 'x'},
            format='json',
        )
        self.assertEqual(image.status_code, 403, image.content)
        self.assertEqual(image.data['code'], 'visit_not_editable')
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.notes, 'Theirs')

    def test_saving_the_place_with_it_unchanged_is_fine_but_changing_it_is_not(self):
        self.as_user(self.editor)
        place = self.client.get(f'/api/locations/{self.hut.id}/').data
        visits = [{k: v[k] for k in ('id', 'start_date', 'end_date', 'timezone', 'notes')} for v in place['visits']]
        same = self.client.patch(f'/api/locations/{self.hut.id}/', {'visits': visits}, format='json')
        self.assertEqual(same.status_code, 200, same.content)
        visits[0]['notes'] = 'Mine'
        changed = self.client.patch(f'/api/locations/{self.hut.id}/', {'visits': visits}, format='json')
        self.assertEqual(changed.status_code, 403, changed.content)
        self.theirs.refresh_from_db()
        self.assertEqual(self.theirs.notes, 'Theirs')

    def test_the_owner_and_an_editor_who_sees_a_traveler_may(self):
        self.as_user(self.owner)
        response = self.client.patch(f'/api/visits/{self.theirs.id}/', {'notes': 'Fixed'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.theirs.travelers.add(self.viewer)
        self.as_user(self.editor)
        response = self.client.patch(f'/api/visits/{self.theirs.id}/', {'notes': 'Ok'}, format='json')
        self.assertEqual(response.status_code, 200, response.content)


def _logged(collection, location, visit):
    """Mark ``visit`` as logged by ``collection``'s itinerary, the way Log visit leaves it."""
    item, _ = place_object(collection, ContentType.objects.get_for_model(Location), location.pk)
    CollectionItineraryItem.objects.filter(pk=item.pk).update(logged_visit=visit)
    return item


class VisitVisibilityTests(TempMedia, TravelerTestBase):
    """
    Visits at a shared place are shown only to their travelers, to members of the trip they belong to,
    and to the place owner (``services/visit_access``). Everyone else gets nothing: not listed, a 404.

    ``self.trip`` (Lofoten, June 1-3) is the work trip: owner, editor (the coworker) and viewer.
    ``self.home`` is the owner's personal trip with the spouse, which also holds the hut.
    """

    def setUp(self):
        super().setUp()
        self.spouse = make_user('spouse')
        self.home = Collection.objects.create(
            user=self.owner, name='Anniversary', type='trip', start_date=date(2026, 5, 9), end_date=date(2026, 5, 11),
        )
        convert_collection(self.home)
        self.home.shared_with.add(self.spouse)
        self.hut.collections.add(self.home)

        self.work = self.visit([self.owner, self.editor], utc(2026, 6, 1), notes='Offsite')
        CollectionItineraryItem.objects.filter(pk=self.stop.pk).update(logged_visit=self.work)
        self.personal = self.visit([self.owner, self.spouse], utc(2026, 5, 10), notes='Secret')
        _logged(self.home, self.hut, self.personal)

        self.secret_photo = ContentImage.objects.create(
            user=self.owner, content_type=ContentType.objects.get_for_model(Visit), object_id=self.personal.pk,
            image=ContentFile(PNG, name='secret.png'),
        )
        self.file = ContentAttachment.objects.create(
            user=self.owner, content_type=ContentType.objects.get_for_model(Visit), object_id=self.personal.pk,
            file=ContentFile(b'ticket', name='ticket.pdf'),
        )
        self.track = Activity.objects.create(user=self.owner, visit=self.personal, name='Sunset walk')

    def _ids(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.content)
        rows = response.data['results'] if isinstance(response.data, dict) and 'results' in response.data else response.data
        return {str(row['id']) for row in rows}

    def test_a_coworker_sees_only_the_work_trips_visit(self):
        self.as_user(self.editor)
        self.assertEqual(self._ids('/api/visits/'), {str(self.work.id)})
        self.assertEqual(self.client.get(f'/api/visits/{self.personal.id}/').status_code, 404)
        place = self.client.get(f'/api/locations/{self.hut.id}/').data
        self.assertEqual({v['id'] for v in place['visits']}, {str(self.work.id)})
        self.assertNotIn('Secret', str(place))

    def test_a_coworker_gets_none_of_its_photos_files_or_activities(self):
        self.as_user(self.editor)
        self.assertNotIn(str(self.secret_photo.id), self._ids('/api/images/'))
        self.assertNotIn(str(self.file.id), self._ids('/api/attachments/'))
        self.assertNotIn(str(self.track.id), self._ids('/api/activities/'))
        self.assertEqual(self.client.get(f'/api/activities/{self.track.id}/').status_code, 404)
        self.assertEqual(self.client.get(f'/api/images/{self.secret_photo.id}/').status_code, 404)
        name = self.secret_photo.image.name.split('/', 1)[1]
        self.assertFalse(check_file_permission(name, self.editor, 'images/'))
        self.assertTrue(check_file_permission(name, self.spouse, 'images/'))
        self.assertTrue(check_file_permission(name, self.owner, 'images/'))

    def test_a_coworker_cannot_write_to_it(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.patch(
            f'/api/visits/{self.personal.id}/', {'notes': 'Mine now'}, format='json'
        ).status_code, 404)
        upload = self.client.post('/api/activities/', {'visit': str(self.personal.id), 'name': 'Run'}, format='json')
        self.assertEqual(upload.status_code, 403, upload.content)
        self.personal.refresh_from_db()
        self.assertEqual(self.personal.notes, 'Secret')

    def test_the_owner_sees_every_visit(self):
        self.as_user(self.owner)
        self.assertEqual(self._ids('/api/visits/'), {str(self.work.id), str(self.personal.id)})
        place = self.client.get(f'/api/locations/{self.hut.id}/').data
        self.assertEqual({v['id'] for v in place['visits']}, {str(self.work.id), str(self.personal.id)})

    def test_the_spouse_sees_the_personal_visit_and_not_the_work_one(self):
        self.as_user(self.spouse)
        self.assertEqual(self._ids('/api/visits/'), {str(self.personal.id)})
        self.assertIn(str(self.secret_photo.id), self._ids('/api/images/'))

    def test_a_traveler_still_sees_their_visit_after_leaving_its_trip(self):
        # The spouse also joins the work trip, so the hut stays theirs to reach when they leave Anniversary.
        self.trip.shared_with.add(self.spouse)
        self.as_user(self.spouse)
        left = self.client.post(f'/api/collections/{self.home.id}/leave/', {'keep_copies': False}, format='json')
        self.assertEqual(left.status_code, 204, left.content)
        self.assertIn(str(self.personal.id), self._ids('/api/visits/'))
        self.assertEqual(self.client.get(f'/api/visits/{self.personal.id}/').status_code, 200)

    def test_an_unlogged_visit_on_the_trips_dates_belongs_to_it(self):
        loose = self.visit([self.owner], utc(2026, 6, 2, 9))
        before = self.visit([self.owner], utc(2026, 4, 1))
        self.as_user(self.editor)
        ids = self._ids('/api/visits/')
        self.assertIn(str(loose.id), ids)
        self.assertNotIn(str(before.id), ids)

    def test_a_guest_link_sees_only_its_trips_visits(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Client')
        self.as_anonymous()
        trip = self.client.get(f'/api/collections/{self.trip.id}/', HTTP_X_GUEST_TOKEN=link.token)
        self.assertEqual(trip.status_code, 200, trip.content)
        place = next(row for row in trip.data['locations'] if row['id'] == str(self.hut.id))
        self.assertEqual({v['id'] for v in place.get('visits', [])}, {str(self.work.id)})
        self.assertNotIn('Secret', str(trip.data))

    def test_a_public_place_shows_every_visit_as_before(self):
        self.hut.is_public = True
        self.hut.save()
        self.as_user(self.stranger)
        place = self.client.get(f'/api/locations/{self.hut.id}/').data
        self.assertEqual({v['id'] for v in place['visits']}, {str(self.work.id), str(self.personal.id)})


class StartedRuleTests(TravelerTestBase):
    """A visit has started by its own time zone, in Python (``has_started``) and in the database (``started_q``)."""

    def _visit(self, start, zone=None):
        return self.visit([self.owner], start, end_date=start, timezone=zone)

    def test_auckland_visit_logged_this_morning_counts(self):
        # 20:00 UTC on Nov 29 is 09:00 on Nov 30 in Auckland.
        now = utc(2026, 11, 29, 20)
        visit = self._visit(utc(2026, 11, 30), 'Pacific/Auckland')
        self.assertTrue(has_started(visit, now))
        self.assertTrue(Visit.objects.filter(started_q(now), pk=visit.pk).exists())
        # In UTC it is still the 29th: the old rule did not count it.
        self.assertFalse(has_started(self._visit(utc(2026, 11, 30)), now))

    def test_a_timed_visit_tomorrow_in_utc_but_today_in_los_angeles_counts(self):
        # 03:00 UTC on Nov 30 is 19:00 on Nov 29 in Los Angeles; the visit starts at 20:00 there.
        now = utc(2026, 11, 30, 3)
        visit = self._visit(utc(2026, 11, 30, 4), 'America/Los_Angeles')
        self.assertTrue(has_started(visit, now))
        self.assertTrue(Visit.objects.filter(started_q(now), pk=visit.pk).exists())

    def test_an_all_day_visit_dated_today_in_utc_waits_in_los_angeles(self):
        now = utc(2026, 11, 30, 3)
        visit = self._visit(utc(2026, 11, 30), 'America/Los_Angeles')
        self.assertFalse(has_started(visit, now))
        self.assertFalse(Visit.objects.filter(started_q(now), pk=visit.pk).exists())

    def test_the_database_agrees_with_python_everywhere(self):
        zones = [None, 'UTC', 'Pacific/Auckland', 'Pacific/Kiritimati', 'America/Los_Angeles', 'Pacific/Pago_Pago',
                 'Asia/Kolkata', 'Not/A_Zone']
        base = utc(2026, 11, 29)
        starts = [base + timedelta(hours=h) for h in range(-26, 74, 5)]
        starts += [base, base + timedelta(days=1), base + timedelta(days=2) - timedelta(microseconds=1)]
        visits = [self._visit(start, zone) for start, zone in itertools.product(starts, zones)]
        for hour in (0, 5, 11, 13, 23):
            now = base + timedelta(hours=hour, minutes=30)
            with self.subTest(now=now):
                expected = {v.pk for v in visits if has_started(v, now)}
                found = set(Visit.objects.filter(started_q(now), pk__in=[v.pk for v in visits]).values_list('pk', flat=True))
                self.assertEqual(found, expected)

    def test_visited_flags_stats_and_regions_follow_the_visits_zone(self):
        now = utc(2026, 11, 29, 20)
        _, region, _ = ensure_geography()
        place = Location.objects.create(user=self.owner, name='Ferry', region=region)
        self.visit([self.owner], utc(2026, 11, 30), location=place, end_date=utc(2026, 11, 30), timezone='Pacific/Auckland')
        with mock.patch('django.utils.timezone.now', return_value=now):
            self.assertTrue(Location.objects.filter(pk=place.pk).annotate(v=visited_by(self.owner)).get().v)
            self.assertTrue(place.is_visited_status(self.owner))
            self.assertEqual(UserStatsService().get_visited_locations_count(self.owner), 1)
            mark_regions_for_travelers(place)
        self.assertTrue(VisitedRegion.objects.filter(user=self.owner, region=region).exists())


def day(offset):
    """All-day ``offset`` days from today (UTC)."""
    today = timezone.now().astimezone(tz.utc).date() + timedelta(days=offset)
    return datetime(today.year, today.month, today.day, tzinfo=tz.utc)


class VisitConfirmTests(TravelerTestBase):
    """"Did you go?": someone named by another person on a planned visit counts as visited only once they confirm."""

    def setUp(self):
        super().setUp()
        _, self.region, _ = ensure_geography()
        self.spouse = self.editor
        self.place = Location.objects.create(user=self.owner, name='Cabin', region=self.region)
        self.place.collections.add(self.trip)
        # The trip runs around today, so its members see the visits on its dates.
        Collection.objects.filter(pk=self.trip.pk).update(start_date=day(-30).date(), end_date=day(30).date())

    def _plan(self, offset=10, who=None):
        """The owner logs a visit ``offset`` days away naming the spouse (and themself)."""
        self.as_user(self.owner)
        response = self.client.post('/api/visits/', {
            'location': str(self.place.id), 'start_date': day(offset).isoformat(),
            'traveler_uuids': [str(u.uuid) for u in (who or [self.owner, self.spouse])],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return Visit.objects.get(pk=response.data['id'])

    def _visited(self, user):
        return Location.objects.prefetch_related('visits__travelers', 'visits__pending').get(
            pk=self.place.pk
        ).is_visited_status(user)

    def _after(self, days):
        return mock.patch('django.utils.timezone.now', return_value=timezone.now() + timedelta(days=days))

    def test_the_spouse_waits_until_they_confirm(self):
        visit = self._plan()
        self.assertTrue(VisitTravelerPending.objects.filter(visit=visit, user=self.spouse).exists())
        self.assertFalse(VisitTravelerPending.objects.filter(visit=visit, user=self.owner).exists())
        with self._after(11):
            self.assertTrue(self._visited(self.owner))
            self.assertFalse(self._visited(self.spouse))
            self.assertEqual(UserStatsService().get_visited_locations_count(self.spouse), 0)
            self.as_user(self.spouse)
            self.assertIn(str(visit.id), {v['id'] for v in self.client.get('/api/visits/').data})
            row = self.client.get(f'/api/visits/{visit.id}/').data
            self.assertTrue(row['needs_confirmation'])
            self.assertEqual({t['username']: t['pending'] for t in row['travelers']}, {'owner': False, 'editor': True})

    def test_the_question_is_asked_once_after_the_date(self):
        visit = self._plan()
        self.assertEqual(ask_due(), 0)
        with self._after(11):
            self.assertEqual(ask_due(), 1)
            self.assertEqual(ask_due(), 0)
        note = Notification.objects.get(user=self.spouse, kind='visit_confirm')
        self.assertEqual(note.actor_user, self.owner)
        self.assertEqual(note.data['visit_id'], str(visit.id))
        self.assertEqual(note.data['location_name'], 'Cabin')
        self.assertEqual(note.data['start_date'], day(10).date().isoformat())
        self.assertFalse(Notification.objects.filter(user=self.owner, kind='visit_confirm').exists())

    def test_going_counts_it_and_marks_the_region(self):
        visit = self._plan()
        with self._after(11):
            ask_due()
            self.as_user(self.spouse)
            response = self.client.post(f'/api/visits/{visit.id}/confirm/', {'went': True}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            self.assertFalse(response.data['needs_confirmation'])
            self.assertTrue(self._visited(self.spouse))
        self.assertTrue(VisitedRegion.objects.filter(user=self.spouse, region=self.region).exists())
        self.assertFalse(Notification.objects.filter(user=self.spouse, kind='visit_confirm').exists())

    def test_not_going_takes_them_off(self):
        visit = self._plan()
        with self._after(11):
            self.as_user(self.spouse)
            response = self.client.post(f'/api/visits/{visit.id}/confirm/', {'went': False}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.names(visit), ['owner'])
        self.assertFalse(VisitTravelerPending.objects.exists())

    def test_not_going_as_the_only_traveler_deletes_the_visit(self):
        visit = self._plan(who=[self.spouse])
        self.as_user(self.spouse)
        response = self.client.post(f'/api/visits/{visit.id}/confirm/', {'went': False}, format='json')
        self.assertEqual(response.status_code, 204, response.content)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())

    def test_someone_with_nothing_to_confirm_is_refused(self):
        visit = self._plan()
        self.as_user(self.owner)
        response = self.client.post(f'/api/visits/{visit.id}/confirm/', {'went': True}, format='json')
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.data['code'], 'not_pending')

    def test_a_visit_logged_after_the_fact_counts_at_once(self):
        visit = self._plan(offset=-3)
        self.assertFalse(VisitTravelerPending.objects.filter(visit=visit).exists())
        self.assertTrue(self._visited(self.spouse))
        self.assertTrue(VisitedRegion.objects.filter(user=self.spouse, region=self.region).exists())

    def test_adding_yourself_never_waits(self):
        visit = self.visit([self.owner], day(10), location=self.place)
        self.as_user(self.spouse)
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/join/').status_code, 200)
        self.as_user(self.editor)
        self.client.patch(f'/api/visits/{visit.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)],
        }, format='json')
        self.assertFalse(VisitTravelerPending.objects.filter(user=self.editor).exists())

    def test_leaving_drops_the_wait(self):
        visit = self._plan()
        self.as_user(self.spouse)
        self.client.post(f'/api/visits/{visit.id}/leave/')
        self.assertFalse(VisitTravelerPending.objects.exists())
        with self._after(11):
            self.assertEqual(ask_due(), 0)

    def test_the_nightly_job_asks(self):
        from adventures.tasks import sync_visited_regions_nightly

        self._plan()
        with self._after(11), mock.patch('adventures.tasks.call_command'):
            sync_visited_regions_nightly(0)
        self.assertEqual(Notification.objects.filter(user=self.spouse, kind='visit_confirm').count(), 1)
