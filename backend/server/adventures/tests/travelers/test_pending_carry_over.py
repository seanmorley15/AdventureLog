"""A visit someone has not confirmed stays unconfirmed: on their copy, and in what they are told."""
from django.core import mail
from django.utils import timezone

from adventures.models import Notification, VisitTravelerPending
from adventures.services import notifications, travelers
from adventures.tests.travelers.helpers import TravelerTestBase, utc


class PendingTestBase(TravelerTestBase):
    def planned(self, start=None):
        """A visit the owner planned and put the editor on, so the editor has yet to confirm it."""
        visit = self.visit([self.owner], start or utc(2099, 6, 1))
        travelers.add_travelers(visit, [self.editor], actor=self.owner)
        return visit

    def rows(self):
        return notifications.serialize_notifications(Notification.objects.filter(user=self.editor), self.editor)


class CopyKeepsPendingTests(PendingTestBase):
    def test_the_moved_visit_is_still_waiting_for_confirmation(self):
        self.planned()
        copy = travelers.take_my_visits(self.hut, self.editor)
        row = VisitTravelerPending.objects.get(user=self.editor)
        self.assertEqual(row.visit, copy.visits.get())
        self.assertEqual(row.added_by, self.owner)
        self.assertEqual(row.added_by_name, 'owner')

    def test_someone_already_asked_is_asked_again_about_the_copy(self):
        # The old question goes with the old visit, so the copy has to be asked about anew.
        self.planned()
        VisitTravelerPending.objects.update(asked_at=timezone.now())
        travelers.take_my_visits(self.hut, self.editor)
        self.assertIsNone(VisitTravelerPending.objects.get(user=self.editor).asked_at)

    def test_a_confirmed_visit_stays_confirmed(self):
        self.visit([self.owner, self.editor])
        travelers.take_my_visits(self.hut, self.editor)
        self.assertFalse(VisitTravelerPending.objects.exists())


class NotificationSaysPendingTests(PendingTestBase):
    def test_an_addition_to_a_planned_visit_counts_it_as_pending(self):
        self.planned()
        self.assertEqual(self.rows()[0]['pending'], 1)

    def test_an_addition_to_a_past_visit_has_nothing_pending(self):
        self.planned(utc(2020, 6, 1))
        self.assertEqual(self.rows()[0]['pending'], 0)

    def test_a_summary_counts_each_pending_visit(self):
        visits = [self.visit([self.owner], utc(2099, 6, day)) for day in (1, 2)]
        with notifications.batch(self.owner):
            for visit in visits:
                travelers.add_travelers(visit, [self.editor], actor=self.owner)
        self.assertEqual(self.rows()[0]['pending'], 2)

    def test_the_api_returns_pending(self):
        self.planned()
        self.as_user(self.editor)
        response = self.client.get('/api/notifications/')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['results'][0]['pending'], 1)

    def test_the_email_says_confirmation_is_needed(self):
        self.planned()
        notifications.send_traveler_added_email(Notification.objects.get(user=self.editor))
        self.assertIn('confirm', mail.outbox[0].body)
        self.assertIn('planned visit', mail.outbox[0].subject)
        self.assertIn('not going', mail.outbox[0].body)
        self.assertNotIn('were not there', mail.outbox[0].body)

    def test_the_email_for_a_past_visit_does_not(self):
        self.planned(utc(2020, 6, 1))
        notifications.send_traveler_added_email(Notification.objects.get(user=self.editor))
        self.assertNotIn('confirm', mail.outbox[0].body)
