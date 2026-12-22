"""
Trip e-mails: someone added to a visit (or a mention) gets one e-mail job, worded for one visit or a
summary, never more than one an hour from the same person for the same trip, and none when they have
turned ``email_trip_notifications`` off (the in-app notification is still written).
"""
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.db import transaction
from django.test import override_settings

from adventures.models import Collection, CollectionGuestLink, Location, Notification
from adventures.services import notifications, travelers
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TravelerTestBase, utc
from jobs.testing import discard_pending_jobs, queued_jobs, run_pending_jobs

FOOTER = 'You can turn these emails off in Settings: https://trips.example.com/settings'


def _queued():
    return queued_jobs('adventures.send_traveler_added_email').count()


class AddEditorMixin:
    def _add_editor(self):
        """The owner adds the editor to a visit of the trip."""
        visit = self.visit([self.owner], utc(2026, 6, 2, 12))
        self.as_user(self.owner)
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'traveler_uuids': [str(self.owner.uuid), str(self.editor.uuid)],
        }, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        return visit


@override_settings(SMTP_CONFIGURED=True, FRONTEND_URL='https://trips.example.com')
class TravelerAddedEmailTests(AddEditorMixin, TravelerTestBase):
    def test_one_email_job_per_recipient_with_a_link_and_no_traveler_list(self):
        self._add_editor()
        self.assertEqual(_queued(), 1)
        run_pending_jobs()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ['editor@example.com'])
        self.assertIn('owner', message.body)
        self.assertIn('Hut', message.body)
        self.assertIn(f'/locations/{self.hut.id}', message.body)
        self.assertIn('remove yourself from the visit on that page', message.body)
        self.assertIn(FOOTER, message.body)
        self.assertNotIn('viewer', message.body)

    def test_summary_email_names_the_trip_and_count(self):
        self.visit([self.owner], utc(2026, 6, 1, 12))
        self.visit([self.owner], utc(2026, 6, 2, 12))
        self.as_user(self.owner)
        self.client.post(f'/api/collections/{self.trip.id}/add-travelers/',
                         {'user_uuids': [str(self.editor.uuid)]}, format='json')
        self.assertEqual(_queued(), 1)
        run_pending_jobs()
        body = mail.outbox[0].body
        self.assertIn('2 visits', body)
        self.assertIn('Lofoten', body)
        self.assertIn('open each location and choose "I wasn\'t there"', body)
        self.assertNotIn('remove yourself from the visit on that page', body)

    def test_a_failure_to_queue_the_email_keeps_the_notification(self):
        with patch('adventures.tasks.send_traveler_added_email_task.configure', side_effect=RuntimeError('queue down')):
            self._add_editor()
        self.assertEqual(Notification.objects.filter(user=self.editor).count(), 1)

    def test_line_breaks_in_a_place_name_do_not_break_the_subject(self):
        self.hut.name = 'Hut\r\nBcc: someone@example.com'
        self.hut.save()
        self._add_editor()
        run_pending_jobs()
        self.assertEqual(len(mail.outbox), 1)
        subject = mail.outbox[0].subject
        self.assertNotIn('\n', subject)
        self.assertNotIn('\r', subject)
        self.assertIn('Hut', subject)

    @override_settings(SMTP_CONFIGURED=False)
    def test_no_email_without_smtp(self):
        self._add_editor()
        self.assertEqual(queued_jobs().count(), 0)
        self.assertEqual(Notification.objects.count(), 1)

    def test_no_email_without_an_address(self):
        self.editor.email = ''
        self.editor.save()
        self._add_editor()
        self.assertEqual(queued_jobs().count(), 0)
        self.assertEqual(Notification.objects.count(), 1)

    def test_a_deleted_notification_is_skipped(self):
        self._add_editor()
        Notification.objects.all().delete()
        run_pending_jobs()
        self.assertEqual(len(mail.outbox), 0)
        discard_pending_jobs()


@override_settings(SMTP_CONFIGURED=True, FRONTEND_URL='https://trips.example.com')
class EmailOptOutTests(AddEditorMixin, TravelerTestBase):
    """``email_trip_notifications``: on by default, a setting of your own account; off sends no trip e-mail."""

    def _turn_off(self, user):
        user.email_trip_notifications = False
        user.save(update_fields=['email_trip_notifications'])

    def _mention(self, body='@editor and @viewer, look'):
        self.as_user(self.owner)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/comments/', {'thread': 'plan', 'body': body}, format='json'
        )
        self.assertEqual(response.status_code, 201, response.content)

    def test_on_by_default_and_yours_to_change(self):
        self.assertTrue(make_user('newcomer').email_trip_notifications)
        self.as_user(self.editor)
        self.assertIs(self.client.get('/api/account/').json()['user']['email_trip_notifications'], True)
        response = self.client.patch('/api/account/', {'email_trip_notifications': False}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIs(response.json()['email_trip_notifications'], False)
        self.editor.refresh_from_db()
        self.assertFalse(self.editor.email_trip_notifications)
        # Nobody else sees it.
        shown = self.client.get(f'/api/users/{self.owner.username}/').json()['user']
        self.assertIn('username', shown)
        self.assertNotIn('email_trip_notifications', shown)

    def test_added_to_a_visit_with_emails_off(self):
        self._turn_off(self.editor)
        self._add_editor()
        self.assertEqual(_queued(), 0)
        self.assertEqual(Notification.objects.filter(user=self.editor).count(), 1)

    def test_turned_off_after_the_email_was_queued(self):
        self._add_editor()
        self._turn_off(self.editor)
        run_pending_jobs()
        self.assertEqual(len(mail.outbox), 0)

    def test_mentions(self):
        self._turn_off(self.viewer)
        self._mention()
        self.assertEqual(queued_jobs('adventures.send_mention_email').count(), 1)
        run_pending_jobs()
        self.assertEqual([m.to[0] for m in mail.outbox], ['editor@example.com'])
        self.assertIn(FOOTER, mail.outbox[0].body)

    def test_mention_turned_off_after_it_was_queued(self):
        self._mention('@editor look')
        self._turn_off(self.editor)
        run_pending_jobs()
        self.assertEqual(len(mail.outbox), 0)


@override_settings(SMTP_CONFIGURED=True)
class RepeatedAdditionTests(TravelerTestBase):
    """
    Repeated additions do not spam: one e-mail an hour from the same person for the same trip. Every
    addition queues its e-mail; the limit is applied when it is sent, so these count e-mails sent.
    """

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.first = self.visit([self.owner])
        self.as_user(self.owner)

    def _set(self, *people, visit=None):
        response = self.client.patch(
            f'/api/visits/{(visit or self.first).id}/', {'traveler_uuids': [str(p.uuid) for p in people]},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.data)

    def _sent(self):
        """Send what is queued, as the worker would once the undo minute has passed; e-mails sent so far."""
        run_pending_jobs()
        return len(mail.outbox)

    def test_the_repeat_window_is_an_hour(self):
        self.assertEqual(notifications.REPEAT_SECONDS, 60 * 60)

    def test_removing_and_adding_again_tells_them_once(self):
        for _ in range(3):
            self._set(self.owner, self.editor)
            self._set(self.owner)
        self._set(self.owner, self.editor)
        self.assertEqual(self._sent(), 1)
        self.assertEqual(Notification.objects.filter(user=self.editor).count(), 1)

    def test_one_email_an_hour_from_the_same_person(self):
        self._set(self.owner, self.editor)
        self._set(self.owner, self.editor, self.viewer)
        self._set(self.owner, self.editor, visit=self.visit([self.owner], '2026-06-02T00:00:00Z'))
        # Another visit from the same person within the hour: in the app, but no second e-mail.
        self.assertEqual(self._sent(), 2)
        self.assertEqual(Notification.objects.filter(user=self.editor).count(), 2)
        # Someone else adding them is told by e-mail too.
        self._set(self.owner)
        self.as_user(self.editor)
        self._set(self.owner, self.viewer)
        self.assertEqual(self._sent(), 3)
        self.assertEqual(Notification.objects.get(user=self.viewer).actor_user, self.editor)

    def test_after_an_hour_they_are_e_mailed_again(self):
        self._set(self.owner, self.editor)
        self.assertEqual(self._sent(), 1)
        other = self.visit([self.owner], '2026-06-02T00:00:00Z')
        cache.clear()  # the hour has passed
        self._set(self.owner, self.editor, visit=other)
        self.assertEqual(self._sent(), 2)

    def test_another_trip_within_the_hour_is_e_mailed(self):
        other_trip = Collection.objects.create(user=self.owner, name='Other trip')
        other_trip.shared_with.add(self.editor)
        pier = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        pier.collections.add(other_trip)
        there = self.visit([self.owner], '2026-07-01T00:00:00Z', location=pier)
        travelers.add_travelers(self.first, [self.editor], self.owner, self.trip)
        travelers.add_travelers(there, [self.editor], self.owner, other_trip)
        self.assertEqual(self._sent(), 2)
        # The same trip again within the hour is not.
        again = self.visit([self.owner], '2026-06-02T00:00:00Z')
        travelers.add_travelers(again, [self.editor], self.owner, self.trip)
        self.assertEqual(self._sent(), 2)

    def test_a_rolled_back_change_does_not_hold_back_the_next_e_mail(self):
        try:
            with transaction.atomic():
                travelers.add_travelers(self.first, [self.editor], self.owner, self.trip)
                raise RuntimeError('the change failed')
        except RuntimeError:
            pass
        self.assertEqual(self._sent(), 0)
        travelers.add_travelers(self.first, [self.editor], self.owner, self.trip)
        self.assertEqual(self._sent(), 1)

    def test_a_mail_server_error_does_not_use_up_the_hour(self):
        """A send that fails is retried, and the retry is not taken for a repeat."""
        travelers.add_travelers(self.first, [self.editor], self.owner, self.trip)
        job = queued_jobs('adventures.send_traveler_added_email').get()
        from smtplib import SMTPException

        from adventures.tasks import send_traveler_added_email_task

        with patch('adventures.services.notifications.send_mail', side_effect=SMTPException('down')):
            with self.assertRaises(SMTPException):
                send_traveler_added_email_task.func(**job.args)
        send_traveler_added_email_task.func(**job.args)
        self.assertEqual([m.to for m in mail.outbox], [['editor@example.com']])

    def test_a_guest_link_naming_the_owner_again_and_again_e_mails_once(self):
        link = CollectionGuestLink.objects.create(collection=self.trip, role='editor', label='Grandma')
        self.as_anonymous()
        for day in (1, 2, 3):
            response = self.client.post(
                '/api/visits/',
                {'location': str(self.hut.id), 'start_date': f'2026-06-0{day}T00:00:00Z',
                 'traveler_uuids': [str(self.owner.uuid)]},
                format='json', HTTP_X_GUEST_TOKEN=link.token,
            )
            self.assertEqual(response.status_code, 201, response.content)
        # A guest link has no account, so only the place owner can be named; they are told each time.
        self.assertEqual(Notification.objects.filter(user=self.owner).count(), 3)
        self.assertEqual(self._sent(), 1)
        # Named by the link, as on the trip's own pages.
        self.assertEqual(set(Notification.objects.values_list('actor_name', flat=True)), {'Grandma'})

