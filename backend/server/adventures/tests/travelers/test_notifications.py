"""
In-app notifications: someone named on a visit by another person is told (once per visit, or one
summary per trip), only they read it, it goes when they are off the visit, and a summary lets them
leave the visits they choose. Someone removed from a trip is told how many places were copied to them.
"""
import uuid
from unittest.mock import patch

from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.db import connection, transaction
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from adventures.models import CollectionGuestLink, CollectionInvite, Location, Notification, Visit
from adventures.services import notifications, travelers
from adventures.services.day_plan import get_day_by_index, place_object
from adventures.services.location_collections import unlink_location
from adventures.tests.travelers.helpers import TravelerTestBase, utc
from jobs.testing import queued_jobs
from users.services.account_deletion import delete_user_account


def at(y, m, d, hour=12):
    return utc(y, m, d, hour)


class NotificationTestBase(TravelerTestBase):
    def _notes(self, user):
        return Notification.objects.filter(user=user)

    def _visit(self, who, when=None, location=None):
        return self.visit(who, when or at(2026, 6, 2), location=location)

    def _second_stop(self):
        other = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        other.collections.add(self.trip)
        place_object(
            self.trip, ContentType.objects.get_for_model(Location), other.id, day=get_day_by_index(self.trip, 1)
        )
        return other

    def _log_url(self):
        return f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'


class CreationTests(NotificationTestBase):
    def test_log_visit_notifies_the_named_collaborator_not_the_actor(self):
        self.as_user(self.editor)
        response = self.client.post(self._log_url(), {'traveler_uuids': [str(self.owner.uuid)]}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        note = self._notes(self.owner).get()
        self.assertEqual(note.kind, Notification.Kind.VISIT_TRAVELER_ADDED)
        self.assertEqual(note.actor_user, self.editor)
        self.assertEqual(note.actor_name, 'editor')
        self.assertEqual(note.data['visit_id'], response.data['visit']['id'])
        self.assertEqual(note.data['location_name'], 'Hut')
        self.assertEqual(note.data['collection_id'], str(self.trip.id))
        self.assertEqual(note.data['count'], 1)
        self.assertIsNone(note.read_at)
        self.assertFalse(self._notes(self.editor).exists())

    def test_logging_alone_notifies_nobody(self):
        self.as_user(self.editor)
        self.client.post(self._log_url(), {}, format='json')
        self.assertFalse(Notification.objects.exists())

    def test_already_logged_path_notifies_only_the_new_people(self):
        self.as_user(self.owner)
        self.client.post(self._log_url(), {}, format='json')
        self.as_user(self.editor)
        self.client.post(self._log_url(), {'traveler_uuids': [str(self.viewer.uuid)]}, format='json')
        self.assertEqual(self._notes(self.viewer).count(), 1)
        self.assertFalse(self._notes(self.owner).exists())  # not named, only the ones added
        self.assertFalse(self._notes(self.editor).exists())
        self.client.post(self._log_url(), {'traveler_uuids': [str(self.viewer.uuid)]}, format='json')
        self.assertEqual(self._notes(self.viewer).count(), 1)  # already a traveler

    def test_visit_post_names_people(self):
        self.as_user(self.editor)
        response = self.client.post('/api/visits/', {
            'location': str(self.hut.id), 'start_date': '2026-06-02T00:00:00Z',
            'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)],
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        # The owner is on the visit by default but was still named by someone else.
        self.assertEqual(self._notes(self.owner).count(), 1)
        self.assertFalse(self._notes(self.editor).exists())

    def test_owner_creating_a_visit_gets_no_notification_for_the_default(self):
        self.as_user(self.owner)
        self.client.post('/api/visits/', {'location': str(self.hut.id), 'start_date': '2026-06-02T00:00:00Z'},
                         format='json')
        self.assertFalse(Notification.objects.exists())

    def test_visit_patch_notifies_only_people_added(self):
        visit = self._visit([self.owner, self.editor])
        self.as_user(self.editor)
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid), str(self.viewer.uuid)],
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self._notes(self.viewer).count(), 1)
        self.assertFalse(self._notes(self.owner).exists())

    def test_join_notifies_nobody(self):
        visit = self._visit([self.owner])
        self.as_user(self.viewer)
        self.assertEqual(self.client.post(f'/api/visits/{visit.id}/join/').status_code, 200)
        self.assertFalse(Notification.objects.exists())

    def test_leave_copies_notify_nobody(self):
        def copies_of(user, name):
            return Location.objects.filter(user=user, name=name).exclude(pk__in=[self.hut.pk]).count()

        # take_my_visits
        visit = self._visit([self.owner, self.editor])
        travelers.take_my_visits(self.hut, self.editor)
        self.assertEqual(copies_of(self.editor, 'Hut'), 1)
        self.assertEqual(self.names(visit), ['owner'])
        self.assertFalse(Notification.objects.exists())

        # release_member (leaving or being removed)
        self._visit([self.owner, self.viewer], at(2026, 6, 3))
        travelers.release_member(self.trip, self.viewer, keep_copies=True)
        self.assertEqual(copies_of(self.viewer, 'Hut'), 1)
        self.assertFalse(Notification.objects.exists())

        # release_lost_access (a place leaving its trip)
        pier = self._second_stop()
        self._visit([self.owner, self.editor], at(2026, 6, 2), location=pier)
        unlink_location(pier, self.trip)
        self.assertEqual(copies_of(self.editor, 'Pier'), 1)
        self.assertFalse(Notification.objects.exists())

        # account deletion releasing co-members
        self.trip.shared_with.add(self.stranger)
        self._visit([self.owner, self.stranger], at(2026, 6, 4))
        delete_user_account(self.owner)
        self.assertEqual(copies_of(self.stranger, 'Hut'), 1)
        self.assertFalse(Notification.objects.exists())

    def test_add_travelers_sends_one_summary_per_person_with_the_count(self):
        self._visit([self.owner], at(2026, 6, 1))
        self._visit([self.owner], at(2026, 6, 2))
        self._visit([self.owner], at(2026, 6, 3), location=self._second_stop())
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/',
            {'user_uuids': [str(self.editor.uuid), str(self.viewer.uuid), str(self.owner.uuid)]}, format='json',
        )
        self.assertEqual(response.json(), {'visits': 3, 'locations': 2})
        for user in (self.editor, self.viewer):
            note = self._notes(user).get()
            self.assertEqual(note.data['count'], 3)
            self.assertEqual(note.data['locations'], 2)
            self.assertEqual(note.data['collection_name'], 'Lofoten')
            self.assertNotIn('visit_id', note.data)
        self.assertFalse(self._notes(self.owner).exists())

    def test_add_travelers_to_one_visit_is_the_single_form(self):
        visit = self._visit([self.owner])
        self.as_user(self.owner)
        self.client.post(f'/api/collections/{self.trip.id}/add-travelers/',
                         {'user_uuids': [str(self.editor.uuid)]}, format='json')
        note = self._notes(self.editor).get()
        self.assertEqual(note.data['visit_id'], str(visit.id))
        self.assertEqual(note.data['count'], 1)

    def test_preview_notifies_nobody(self):
        self._visit([self.owner])
        self.as_user(self.owner)
        self.client.get(f'/api/collections/{self.trip.id}/add-travelers-preview/?user_uuids={self.editor.uuid}')
        self.assertFalse(Notification.objects.exists())

    def test_log_day_sends_one_notification_per_person(self):
        self._second_stop()
        self.as_user(self.editor)
        day = get_day_by_index(self.trip, 1)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/',
            {'traveler_uuids': [str(self.viewer.uuid), str(self.owner.uuid)]}, format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)
        for user in (self.viewer, self.owner):
            self.assertEqual(self._notes(user).get().data['count'], 2)
        self.assertFalse(self._notes(self.editor).exists())

    def test_same_visit_twice_in_one_batch_counts_once(self):
        visit = self._visit([self.owner])
        with notifications.batch(self.owner, self.trip):
            travelers.add_travelers(visit, [self.editor], self.owner, collection=self.trip)
            visit.travelers.remove(self.editor)
            travelers.add_travelers(visit, [self.editor], self.owner, collection=self.trip)
        self.assertEqual(self._notes(self.editor).get().data['count'], 1)

    def test_no_actor_means_no_notification(self):
        travelers.add_travelers(self._visit([self.owner]), [self.editor])
        self.assertFalse(Notification.objects.exists())

    def test_failure_to_notify_does_not_break_the_visit_change(self):
        visit = self._visit([self.owner])
        self.as_user(self.owner)
        with patch.object(Notification.objects, 'create', side_effect=RuntimeError('boom')):
            response = self.client.patch(f'/api/visits/{visit.id}/', {
                'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)],
            }, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.names(visit), ['editor', 'owner'])


class ApiTests(NotificationTestBase):
    def _add(self, visit=None):
        visit = visit or self._visit([self.owner])
        self.as_user(self.owner)
        self.client.patch(f'/api/visits/{visit.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)],
        }, format='json')
        return visit

    def test_list_newest_first_with_unread_count_and_filter(self):
        first = self._add()
        second = self._add(self._visit([self.owner], at(2026, 6, 3)))
        self.as_user(self.editor)
        body = self.client.get('/api/notifications/').json()
        self.assertEqual(body['unread_count'], 2)
        self.assertEqual(body['count'], 2)
        self.assertEqual([r['visit_id'] for r in body['results']], [str(second.id), str(first.id)])
        row = body['results'][0]
        self.assertEqual(row['actor']['name'], 'owner')
        self.assertEqual(row['location_name'], 'Hut')
        self.assertFalse(row['read'])
        self.assertEqual(self.client.get('/api/notifications/?unread=1').json()['count'], 2)

    def test_mark_read_all_and_by_id(self):
        self._add()
        self._add(self._visit([self.owner], at(2026, 6, 3)))
        self.as_user(self.editor)
        one = self._notes(self.editor).first()
        response = self.client.post('/api/notifications/mark-read/', {'ids': [str(one.id)]}, format='json')
        self.assertEqual(response.json(), {'unread_count': 1})
        self.assertEqual(self.client.get('/api/notifications/?unread=1').json()['count'], 1)
        self.assertEqual(self.client.post('/api/notifications/mark-read/', {}, format='json').json(),
                         {'unread_count': 0})
        self.assertEqual(self.client.get('/api/notifications/?unread=1').json()['count'], 0)

    def test_mark_read_ids_must_be_uuids_and_at_most_1000(self):
        self.as_user(self.editor)
        url = '/api/notifications/mark-read/'
        self.assertEqual(self.client.post(url, {'ids': ['nope']}, format='json').status_code, 400)
        response = self.client.post(url, {'ids': [str(uuid.uuid4()) for _ in range(1001)]}, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('no more than 1000', str(response.data['fields']['ids']))
        response = self.client.post(url, {'ids': [str(uuid.uuid4()) for _ in range(1000)]}, format='json')
        self.assertEqual(response.status_code, 200)

    def test_only_the_recipient_reads_or_marks(self):
        self._add()
        note = self._notes(self.editor).get()
        self.as_user(self.viewer)
        self.assertEqual(self.client.get('/api/notifications/').json()['count'], 0)
        self.client.post('/api/notifications/mark-read/', {'ids': [str(note.id)]}, format='json')
        note.refresh_from_db()
        self.assertIsNone(note.read_at)
        self.as_user(self.owner)  # the actor does not see it either
        self.assertEqual(self.client.get('/api/notifications/').json()['count'], 0)

    def test_anonymous_is_refused(self):
        self.as_anonymous()
        self.assertIn(self.client.get('/api/notifications/').status_code, (401, 403))
        self.assertIn(self.client.post('/api/notifications/mark-read/', {}, format='json').status_code, (401, 403))

    def test_place_name_hidden_after_losing_access(self):
        self._add()
        self.trip.shared_with.remove(self.editor)
        self.as_user(self.editor)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual(row['location_name'], '')
        self.assertIsNone(row['location_id'])
        self.assertEqual(row['collection_name'], '')

    def test_account_unread_count_includes_notifications(self):
        self._add()
        self.as_user(self.editor)
        self.assertEqual(self.client.get('/api/account/').json()['unread_notification_count'], 1)
        self.client.post('/api/notifications/mark-read/', {}, format='json')
        self.assertEqual(self.client.get('/api/account/').json()['unread_notification_count'], 0)

    def test_a_guest_link_naming_a_member_names_the_link_and_never_the_guest(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='editor', label='Camp friend')
        self.as_anonymous()
        response = self.client.post(
            self._log_url(), {'traveler_uuids': [str(self.editor.uuid)]}, format='json', HTTP_X_GUEST_TOKEN=link.token,
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.names(Visit.objects.get(pk=response.data['visit']['id'])), ['editor'])
        note = self._notes(self.editor).get()
        self.assertIsNone(note.actor_user)
        # A guest link has no account; it is named by its label.
        self.assertEqual(note.actor_name, 'Camp friend')
        self.assertEqual(Notification.objects.count(), 1)  # the guest is not a person, and the owner default is silent
        self.as_user(self.editor)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual(row['actor']['name'], 'Camp friend')
        self.assertIsNone(row['actor']['uuid'])
        with override_settings(SMTP_CONFIGURED=True):
            notifications.send_traveler_added_email(note)
        self.assertTrue(mail.outbox[-1].body.startswith('Camp friend added you'))

    def test_a_guest_logging_an_already_logged_stop_is_named_by_its_link(self):
        visit = self._visit([self.owner], '2026-06-01T00:00:00Z')
        self.stop.logged_visit = visit
        self.stop.save()
        link = CollectionGuestLink.objects.create(collection=self.trip, role='editor', label='Grandma')
        self.as_anonymous()
        response = self.client.post(
            self._log_url(), {'traveler_uuids': [str(self.viewer.uuid)]}, format='json',
            HTTP_X_GUEST_TOKEN=link.token,
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(Notification.objects.get(user=self.viewer).actor_name, 'Grandma')
        self.assertEqual(self.names(visit), ['owner', 'viewer'])


class CleanupTests(NotificationTestBase):
    """A notification goes when the person is off the visit, however that came about."""

    def setUp(self):
        super().setUp()
        self.first = self._visit([self.owner])
        travelers.add_travelers(self.first, [self.editor, self.viewer], self.owner)
        self.other = self._visit([self.owner], at(2026, 6, 3))
        travelers.add_travelers(self.other, [self.editor], self.owner)

    def _visit_ids(self, user):
        return {n.data['visit_id'] for n in self._notes(user).filter(kind='visit_traveler_added')}

    def _only_the_first_visits_went_for_the_editor(self):
        self.assertEqual(self._visit_ids(self.editor), {str(self.other.id)})
        self.assertEqual(self._visit_ids(self.viewer), {str(self.first.id)})

    def test_leave_endpoint_removes_that_visits_notification_only(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.post(f'/api/visits/{self.first.id}/leave/').status_code, 200)
        self._only_the_first_visits_went_for_the_editor()

    def test_editing_travelers_out_removes_it(self):
        self.as_user(self.owner)
        response = self.client.patch(f'/api/visits/{self.first.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.viewer.uuid)]}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        self._only_the_first_visits_went_for_the_editor()

    def test_reverse_remove_clears_only_that_visit(self):
        self.editor.visits_traveled.remove(self.first)
        self._only_the_first_visits_went_for_the_editor()

    def test_remove_or_delete_removes_it(self):
        travelers.remove_or_delete(self.first, self.viewer)
        self.assertFalse(self._notes(self.viewer).exists())
        self.assertEqual(len(self._visit_ids(self.editor)), 2)

    def test_deleting_the_visit_removes_it_for_everyone(self):
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/visits/{self.first.id}/?for_everyone=1').status_code, 204)
        self.assertFalse(self._notes(self.viewer).exists())
        self.assertEqual(self._visit_ids(self.editor), {str(self.other.id)})

    def test_detaching_by_release_removes_it(self):
        travelers.take_my_visits(self.hut, self.viewer)
        self.assertFalse(self._notes(self.viewer).exists())

    def test_summary_notifications_stay(self):
        self._visit([self.owner], at(2026, 6, 1))
        self.as_user(self.owner)
        self.client.post(f'/api/collections/{self.trip.id}/add-travelers/',
                         {'user_uuids': [str(self.viewer.uuid)]}, format='json')
        summary = self._notes(self.viewer).get(data__count__gt=1)
        self.as_user(self.viewer)
        self.client.post(f'/api/visits/{self.first.id}/leave/')
        self.assertTrue(self._notes(self.viewer).filter(pk=summary.pk).exists())

    def test_a_failing_cleanup_does_not_break_leaving(self):
        self.as_user(self.editor)
        with transaction.atomic():
            with patch.object(Notification.objects, 'filter', side_effect=RuntimeError('boom')):
                self.first.travelers.remove(self.editor)
            # The surrounding transaction is still usable after the swallowed error.
            Notification.objects.create(user=self.editor, kind=Notification.Kind.VISIT_TRAVELER_ADDED, data={})
        self.assertFalse(self.first.travelers.filter(pk=self.editor.pk).exists())
        self.assertTrue(Notification.objects.filter(user=self.editor, data={}).exists())

    def test_reverse_clear_clears_all_of_that_persons(self):
        self.editor.visits_traveled.clear()
        self.assertFalse(self._notes(self.editor).exists())
        self.assertEqual(self._visit_ids(self.viewer), {str(self.first.id)})

    def test_forward_clear_clears_every_recipient_of_the_visit(self):
        self.first.travelers.clear()
        self.assertFalse(self._notes(self.viewer).exists())
        self.assertEqual(self._visit_ids(self.editor), {str(self.other.id)})

    def test_adding_never_deletes(self):
        before = Notification.objects.count()
        self.first.travelers.add(self.stranger)
        self.assertEqual(Notification.objects.count(), before)

    def test_deleting_the_location_clears_everyone(self):
        self.hut.delete()
        self.assertFalse(Notification.objects.exists())

    def test_deleting_an_account_clears_its_places_visit_notifications(self):
        self.owner.delete()
        self.assertFalse(Notification.objects.exists())

    def test_the_deleted_visit_cleanup_looks_up_by_recipient(self):
        with CaptureQueriesContext(connection) as queries:
            self.first.delete()
        deletes = [q['sql'] for q in queries if 'adventures_notification' in q['sql'] and 'visit_id' in q['sql']]
        self.assertTrue(deletes)
        self.assertTrue(all('"user_id" IN' in sql for sql in deletes), deletes)


class NotificationReviewTests(NotificationTestBase):
    """A summary notification names its visits, and its recipient can leave the ones they choose at once."""

    def setUp(self):
        super().setUp()
        self.pier = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        self.pier.collections.add(self.trip)
        self.shared = self.visit([self.owner], utc(2026, 6, 1), end_date=utc(2026, 6, 2))
        self.alone = self.visit([self.owner], utc(2026, 6, 3), location=self.pier)
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [str(self.editor.uuid)]}, format='json'
        )
        self.assertEqual(response.json(), {'visits': 2, 'locations': 2})
        # The editor is now the only traveler on one of them.
        self.alone.travelers.remove(self.owner)
        self.note = Notification.objects.get(user=self.editor, kind='visit_traveler_added')

    def _inbox(self):
        self.as_user(self.editor)
        return self.client.get('/api/notifications/').data['results'][0]

    def _leave(self, ids, user=None):
        self.as_user(user or self.editor)
        return self.client.post(
            f'/api/notifications/{self.note.id}/leave-visits/', {'visit_ids': [str(i) for i in ids]}, format='json',
        )

    def test_the_summary_stores_and_shows_its_visits(self):
        self.assertEqual(set(self.note.data['visit_ids']), {str(self.shared.id), str(self.alone.id)})
        row = self._inbox()
        self.assertEqual(row['count'], 2)
        self.assertEqual(row['visits'], [
            {'id': str(self.shared.id), 'location_name': 'Hut', 'start_date': '2026-06-01', 'end_date': '2026-06-02',
             'still_on': True, 'only_traveler': False},
            {'id': str(self.alone.id), 'location_name': 'Pier', 'start_date': '2026-06-03', 'end_date': '2026-06-03',
             'still_on': True, 'only_traveler': True},
        ])

    def test_leaving_the_chosen_visits_reports_the_deleted_one(self):
        stranger_visit = self.visit([self.owner, self.editor], utc(2026, 6, 2))
        response = self._leave([self.shared.id, self.alone.id, stranger_visit.id])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {
            'left': [str(self.shared.id)], 'deleted': [str(self.alone.id)], 'skipped': [str(stranger_visit.id)],
        })
        self.assertEqual(self.names(self.shared), ['owner'])
        self.assertFalse(Visit.objects.filter(pk=self.alone.pk).exists())
        self.assertIn('editor', self.names(stranger_visit))

    def test_afterwards_the_rows_say_they_are_off_or_gone(self):
        self._leave([self.shared.id])
        row = self._inbox()
        self.assertEqual([(v['id'], v['still_on']) for v in row['visits']], [
            (str(self.shared.id), False), (str(self.alone.id), True),
        ])
        self.assertEqual(self._leave([self.shared.id]).json()['skipped'], [str(self.shared.id)])

    def test_a_hidden_visit_is_not_shown(self):
        Visit.objects.filter(pk=self.shared.pk).update(start_date=utc(2025, 1, 1))
        self.shared.travelers.remove(self.editor)
        self.assertEqual([v['id'] for v in self._inbox()['visits']], [str(self.alone.id)])

    def test_only_the_recipient_may(self):
        self.assertEqual(self._leave([self.shared.id], user=self.viewer).status_code, 404)
        self.assertIn('editor', self.names(self.shared))

    def test_other_kinds_have_no_visits(self):
        Notification.objects.create(
            user=self.editor, kind='collection_member_removed', data={'collection_name': 'Old', 'copied': 0}
        )
        self.assertEqual(self._inbox()['visits'], [])


class MemberRemovedNoticeTests(NotificationTestBase):
    """Someone the owner removes from a trip is told, with how many locations were copied to them."""

    def setUp(self):
        super().setUp()
        pier = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        pier.collections.add(self.trip)
        for place in (self.hut, pier):
            self.visit([self.owner, self.editor], at(2026, 6, 1), location=place)

    def _remove(self, user):
        self.as_user(self.owner)
        return self.client.delete(f'/api/collections/{self.trip.id}/members/{user.uuid}/')

    def test_the_removed_member_is_told_with_the_copies_made(self):
        self.assertEqual(self._remove(self.editor).status_code, 204)
        note = Notification.objects.get(user=self.editor)
        self.assertEqual(note.kind, 'collection_member_removed')
        self.assertEqual(note.actor_user, self.owner)
        self.assertEqual(note.data['copied'], 2)
        self.assertEqual(Location.objects.filter(user=self.editor).count(), 2)
        self.assertEqual(queued_jobs('adventures.send_traveler_added_email').count(), 0)

    def test_the_inbox_keeps_the_trip_name_but_not_the_link(self):
        self._remove(self.editor)
        self.as_user(self.editor)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual(row['kind'], 'collection_member_removed')
        self.assertEqual((row['collection_name'], row['collection_id'], row['copied']), ('Lofoten', None, 2))
        self.assertEqual(row['actor']['name'], 'owner')
        self.assertIsNone(row['visit_id'])

    def test_a_member_with_no_visits_is_told_nothing_was_copied(self):
        self._remove(self.viewer)
        self.assertEqual(Notification.objects.get(user=self.viewer).data['copied'], 0)

    def test_leaving_by_choice_sends_nothing(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/leave/', {}, format='json').status_code, 204)
        self.assertFalse(Notification.objects.filter(user=self.editor).exists())

    def test_other_kinds_have_no_copied_count(self):
        visit = self._visit([self.owner], at(2026, 6, 2))
        self.as_user(self.owner)
        self.client.patch(f'/api/visits/{visit.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.viewer.uuid)],
        }, format='json')
        self.as_user(self.viewer)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual((row['kind'], row['copied']), ('visit_traveler_added', None))


class InviteNoticeTests(NotificationTestBase):
    """An invitation lands in the invitee's inbox, in the app only, until it is answered."""

    def _invite(self):
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/invites/', {'user': str(self.stranger.uuid), 'role': 'editor'}, format='json'
        )
        self.assertEqual(response.status_code, 201)

    def _invite_notes(self):
        return Notification.objects.filter(user=self.stranger, kind='collection_invite')

    def test_inviting_makes_one_notification_and_no_email(self):
        self._invite()
        note = self._invite_notes().get()
        self.assertEqual(note.actor_user, self.owner)
        self.assertEqual(note.data['collection_id'], str(self.trip.pk))
        self.assertEqual(queued_jobs('adventures.send_traveler_added_email').count(), 0)

    def test_the_invitee_sees_the_inviter_and_collection_name_though_not_a_member(self):
        self._invite()
        self.as_user(self.stranger)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual(row['kind'], 'collection_invite')
        self.assertEqual(row['collection_name'], 'Lofoten')
        self.assertEqual(row['actor']['name'], 'owner')
        self.assertIsNone(row['collection_id'])

    def test_accepting_deletes_it(self):
        self._invite()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/invitation/accept/').status_code, 200)
        self.assertFalse(self._invite_notes().exists())

    def test_declining_deletes_it(self):
        self._invite()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/invitation/decline/').status_code, 204)
        self.assertFalse(self._invite_notes().exists())

    def test_revoking_deletes_it(self):
        self._invite()
        self.as_user(self.owner)
        response = self.client.delete(f'/api/collections/{self.trip.id}/invites/{self.stranger.uuid}/')
        self.assertEqual(response.status_code, 204)
        self.assertFalse(self._invite_notes().exists())

    def test_deleting_the_collection_deletes_the_notification(self):
        self._invite()
        self.trip.delete()
        self.assertFalse(self._invite_notes().exists())

    def test_deleting_the_invite_directly_deletes_the_notification(self):
        self._invite()
        CollectionInvite.objects.filter(invited_user=self.stranger).delete()
        self.assertFalse(self._invite_notes().exists())

    def test_other_kinds_still_blank_the_collection_name_for_non_members(self):
        Notification.objects.create(
            user=self.stranger, kind='visit_traveler_added', data={'collection_id': str(self.trip.pk)}
        )
        self.as_user(self.stranger)
        row = self.client.get('/api/notifications/').json()['results'][0]
        self.assertEqual(row['collection_name'], '')


class TripNoticeTests(NotificationTestBase):
    """
    Members are told when the owner deletes the trip, and the owner when an invitation is answered or
    a member leaves. In the app only; each keeps the trip's name.
    """

    def _invite(self):
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/invites/', {'user': str(self.stranger.uuid), 'role': 'editor'}, format='json'
        )
        self.assertEqual(response.status_code, 201)

    def _row(self, user):
        self.as_user(user)
        return self.client.get('/api/notifications/').json()['results'][0]

    def test_members_notified_when_trip_deleted(self):
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/collections/{self.trip.id}/').status_code, 204)
        for member in (self.editor, self.viewer):
            note = Notification.objects.get(user=member)
            self.assertEqual((note.kind, note.actor_user), ('collection_deleted', self.owner))
        self.assertFalse(Notification.objects.filter(user=self.owner).exists())
        self.assertEqual(queued_jobs('adventures.send_traveler_added_email').count(), 0)
        # The trip is gone: the row still names it, with no link.
        row = self._row(self.editor)
        self.assertEqual((row['kind'], row['collection_name'], row['collection_id']), ('collection_deleted', 'Lofoten', None))
        self.assertEqual(row['actor']['name'], 'owner')

    def test_owner_notified_on_accept(self):
        self._invite()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/invitation/accept/').status_code, 200)
        note = Notification.objects.get(user=self.owner)
        self.assertEqual((note.kind, note.actor_user), ('invite_accepted', self.stranger))
        row = self._row(self.owner)
        self.assertEqual((row['collection_name'], row['collection_id']), ('Lofoten', str(self.trip.id)))
        self.assertEqual(row['actor']['name'], 'stranger')

    def test_owner_notified_on_decline(self):
        self._invite()
        self.as_user(self.stranger)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/invitation/decline/').status_code, 204)
        note = Notification.objects.get(user=self.owner)
        self.assertEqual((note.kind, note.actor_user, note.data['collection_name']), ('invite_declined', self.stranger, 'Lofoten'))

    def test_owner_notified_when_a_member_leaves(self):
        self.as_user(self.editor)
        self.assertEqual(self.client.post(f'/api/collections/{self.trip.id}/leave/', {}, format='json').status_code, 204)
        note = Notification.objects.get(user=self.owner)
        self.assertEqual((note.kind, note.actor_user, note.data['collection_name']), ('member_left', self.editor, 'Lofoten'))
        self.assertFalse(Notification.objects.filter(user=self.editor).exists())

    def test_removing_a_member_tells_only_them(self):
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/').status_code, 204)
        self.assertEqual(list(Notification.objects.values_list('user__username', 'kind')), [('editor', 'collection_member_removed')])
