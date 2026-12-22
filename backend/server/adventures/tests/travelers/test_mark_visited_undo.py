"""
Mark visited can be undone (Q8): for a short while the person who marked a visit deletes it for
everyone, and the people they put on it are e-mailed only once that has passed, so Undo leaves no
visit, no notification and no e-mail. Whoever marked a visit may also fix its travelers, like the
location owner; other editors may still only take themselves off.
"""
from datetime import timedelta

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from adventures.models import Notification, Visit
from adventures.services import travelers
from adventures.services.notifications import MARK_VISITED_UNDO_SECONDS
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TravelerTestBase, utc
from jobs.testing import queued_jobs, run_pending_jobs

EMAIL_TASK = 'adventures.send_traveler_added_email'


@override_settings(SMTP_CONFIGURED=True, FRONTEND_URL='https://trips.example.com')
class MarkVisitedUndoTests(TravelerTestBase):
    def setUp(self):
        super().setUp()
        self.other_editor = make_user('other-editor')
        self.trip.shared_with.add(self.other_editor)

    def _mark(self, user, people):
        """``user`` marks the hut's stop visited with ``people`` on it, from the planner."""
        self.as_user(user)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/',
            {'traveler_uuids': [str(u.uuid) for u in people]}, format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return Visit.objects.get(pk=response.data['visit']['id'])

    def _undo(self, user, visit):
        self.as_user(user)
        return self.client.delete(f'/api/visits/{visit.id}/?for_everyone=true')

    def _set_travelers(self, user, visit, people):
        self.as_user(user)
        return self.client.patch(
            f'/api/visits/{visit.id}/', {'traveler_uuids': [str(u.uuid) for u in people]}, format='json',
        )

    def test_undo_removes_visit_and_no_email_sent(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])
        self.assertEqual(visit.created_by, self.editor)
        job = queued_jobs(EMAIL_TASK).get()
        # The e-mail waits out the undo window.
        self.assertGreaterEqual(job.scheduled_at, timezone.now() + timedelta(seconds=MARK_VISITED_UNDO_SECONDS - 5))

        response = self._undo(self.editor, visit)

        self.assertEqual(response.status_code, 204, getattr(response, 'data', None))
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())
        self.assertFalse(Notification.objects.filter(user=self.viewer).exists())
        self.stop.refresh_from_db()
        self.assertIsNone(self.stop.logged_visit_id)
        run_pending_jobs()
        self.assertEqual(mail.outbox, [])

    def test_creator_can_remove_travelers_they_added(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])

        response = self._set_travelers(self.editor, visit, [self.editor])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.names(visit), ['editor'])

    def test_creator_can_fix_travelers_after_the_undo_window(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])
        Visit.objects.filter(pk=visit.pk).update(created_at=timezone.now() - timedelta(days=3))

        response = self._set_travelers(self.editor, visit, [self.editor, self.other_editor])

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(self.names(visit), ['editor', 'other-editor'])

    def test_other_editor_cannot_remove_travelers(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])

        response = self._set_travelers(self.other_editor, visit, [self.editor])

        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data['code'], 'traveler_removal_not_allowed')
        self.assertEqual(self.names(visit), ['editor', 'viewer'])

    def test_other_editor_cannot_undo_someone_elses_mark(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])

        response = self._undo(self.other_editor, visit)

        self.assertEqual(response.status_code, 403, response.data)
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())

    def test_creator_cannot_delete_for_everyone_after_the_window(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])
        Visit.objects.filter(pk=visit.pk).update(
            created_at=timezone.now() - timedelta(seconds=MARK_VISITED_UNDO_SECONDS + 1)
        )

        response = self._undo(self.editor, visit)

        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data['code'], 'permission_denied')
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())

    def test_marking_again_after_undo_emails_again(self):
        """Undo forgets the e-mail it cancelled, so marking the right visit again is e-mailed."""
        with self.captureOnCommitCallbacks(execute=True):
            visit = self._mark(self.editor, [self.editor, self.viewer])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self._undo(self.editor, visit).status_code, 204)
        run_pending_jobs()
        self.assertEqual(mail.outbox, [])

        with self.captureOnCommitCallbacks(execute=True):
            self._mark(self.editor, [self.editor, self.viewer])
        run_pending_jobs()

        self.assertEqual([m.to for m in mail.outbox], [['viewer@example.com']])

    def test_every_way_of_adding_a_visit_records_who_added_it(self):
        planner = self._mark(self.editor, [self.editor])
        planner.delete()

        self.as_user(self.editor)
        response = self.client.post('/api/visits/', {
            'location': str(self.hut.id), 'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Visit.objects.get(pk=response.data['id']).created_by, self.editor)

        self.as_user(self.other_editor)
        response = self.client.patch(f'/api/locations/{self.hut.id}/', {'visits': [
            {'id': response.data['id'], 'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z'},
            {'start_date': '2026-06-03T00:00:00Z', 'end_date': '2026-06-03T00:00:00Z'},
        ]}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        added = Visit.objects.get(location=self.hut, start_date=utc(2026, 6, 3))
        self.assertEqual(added.created_by, self.other_editor)


@override_settings(SMTP_CONFIGURED=True, FRONTEND_URL='https://trips.example.com')
class TravelerAddedEmailRecheckTests(TravelerTestBase):
    def test_email_task_skips_a_traveler_taken_off_since(self):
        first = self.visit([self.owner], utc(2026, 6, 1, 12))
        second = self.visit([self.owner], utc(2026, 6, 2, 12))
        self.as_user(self.owner)
        self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [str(self.editor.uuid)]}, format='json',
        )
        self.assertEqual(queued_jobs(EMAIL_TASK).count(), 1)
        # The summary notification names no single visit, so it stays when they leave both.
        travelers.leave(first, self.editor)
        travelers.leave(second, self.editor)
        self.assertTrue(Notification.objects.filter(user=self.editor).exists())

        run_pending_jobs()

        self.assertEqual(mail.outbox, [])

    def test_email_task_skips_visits_that_are_gone(self):
        first = self.visit([self.owner], utc(2026, 6, 1, 12))
        second = self.visit([self.owner], utc(2026, 6, 2, 12))
        self.as_user(self.owner)
        self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [str(self.editor.uuid)]}, format='json',
        )
        first.delete()
        second.delete()

        run_pending_jobs()

        self.assertEqual(mail.outbox, [])

    def test_email_still_sent_while_one_of_its_visits_has_them(self):
        first = self.visit([self.owner], utc(2026, 6, 1, 12))
        self.visit([self.owner], utc(2026, 6, 2, 12))
        self.as_user(self.owner)
        self.client.post(
            f'/api/collections/{self.trip.id}/add-travelers/', {'user_uuids': [str(self.editor.uuid)]}, format='json',
        )
        travelers.leave(first, self.editor)

        run_pending_jobs()

        self.assertEqual([m.to for m in mail.outbox], [['editor@example.com']])
