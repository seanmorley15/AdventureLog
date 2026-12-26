"""
Mark visited can be undone (Q8): for a short while the person who marked a visit undoes it
(``POST /api/visits/<id>/undo/``), and the people they put on it are e-mailed only once that has
passed, so Undo leaves no visit, no notification and no e-mail. Undo also takes back what the mark
did to the plan: a stop it placed goes, a stop it moved out of Ideas goes back. Whoever marked a
visit may also fix its travelers, like the location owner; other editors may still only take
themselves off.
"""
from datetime import timedelta

from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from adventures.models import CollectionItineraryItem, Location, Notification, Visit
from adventures.services.day_plan import get_day_by_index, place_object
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

    def _mark(self, user, people, stop=None, **body):
        """``user`` marks a stop (the hut's) visited with ``people`` on it, from the planner."""
        self.as_user(user)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{(stop or self.stop).id}/log-visit/',
            {'traveler_uuids': [str(u.uuid) for u in people], **body}, format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        return Visit.objects.get(pk=response.data['visit']['id'])

    def _undo(self, user, visit, **body):
        self.as_user(user)
        return self.client.post(f'/api/visits/{visit.id}/undo/', body, format='json')

    def _trip_location(self, name, day=None):
        """Another location of the trip, with a stop on ``day`` (an index), in Ideas (0), or none (None)."""
        place = Location.objects.create(user=self.owner, name=name, is_public=False)
        place.collections.add(self.trip)
        if day is None:
            return place, None
        stop, _ = place_object(
            self.trip, ContentType.objects.get_for_model(Location), place.id,
            day=get_day_by_index(self.trip, day) if day else None,
        )
        return place, stop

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

        self.assertEqual(response.status_code, 200, getattr(response, 'data', None))
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())
        self.assertFalse(Notification.objects.filter(user=self.viewer).exists())
        # The stop was on the plan before the mark: it stays, no longer visited.
        self.stop.refresh_from_db()
        self.assertIsNone(self.stop.logged_visit_id)
        self.assertEqual(response.data['removed_items'], [])
        self.assertEqual(response.data['location'], str(self.hut.id))
        self.assertEqual(
            response.data['trip_visit'], {'you': False, 'others': [], 'dates': [], 'visit_ids': []}
        )
        run_pending_jobs()
        self.assertEqual(mail.outbox, [])

    def _mark_unplaced(self, place):
        """The editor marks ``place`` (no stop yet) visited on day 2; the server places a stop there."""
        self.as_user(self.editor)
        response = self.client.post('/api/visits/', {
            'location': str(place.id), 'collection': str(self.trip.id), 'place_on_day': True,
            'start_date': '2026-06-02T00:00:00Z', 'end_date': '2026-06-02T00:00:00Z',
        }, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        return Visit.objects.get(pk=response.data['id']), response.data['placed_item']['id']

    def test_undo_removes_the_stop_the_mark_placed(self):
        cabin, _ = self._trip_location('Cabin')
        visit, placed = self._mark_unplaced(cabin)

        response = self._undo(self.editor, visit, placed_item=placed)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())
        self.assertFalse(CollectionItineraryItem.objects.filter(object_id=cabin.id).exists())
        self.assertEqual(response.data['removed_items'], [placed])
        self.assertEqual(response.data['items'], [])
        self.assertEqual(response.data['trip_visit']['visit_ids'], [])

    def test_undo_keeps_another_stop_linked_to_the_same_visit(self):
        # A co-traveler linked their own stop of the cabin (day 3) to the visit just after the mark.
        cabin, _ = self._trip_location('Cabin')
        visit, placed = self._mark_unplaced(cabin)
        theirs, _ = place_object(
            self.trip, ContentType.objects.get_for_model(Location), cabin.id, day=get_day_by_index(self.trip, 3)
        )
        CollectionItineraryItem.objects.filter(pk=theirs.pk).update(logged_visit=visit)

        response = self._undo(self.editor, visit, placed_item=placed)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['removed_items'], [placed])
        theirs.refresh_from_db()
        self.assertEqual((theirs.day_id, theirs.logged_visit_id), (get_day_by_index(self.trip, 3).id, None))

    def test_placed_item_must_be_a_stop_this_visit_logs(self):
        visit = self._mark(self.editor, [self.editor])
        _, other = self._trip_location('Pier', day=2)

        response = self._undo(self.editor, visit, placed_item=str(other.id))

        self.assertEqual(response.status_code, 400, response.data)
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())
        self.assertTrue(CollectionItineraryItem.objects.filter(pk=other.pk).exists())

    def test_a_return_to_ideas_stop_that_is_gone_is_ignored(self):
        _, idea = self._trip_location('Pier', day=0)
        visit = self._mark(self.editor, [self.editor], stop=idea, date='2026-06-02')
        gone = str(idea.id)
        idea.delete()

        response = self._undo(self.editor, visit, return_to_ideas=gone)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())
        self.assertEqual(response.data['items'], [])

    def test_undo_puts_an_ideas_stop_back_in_ideas(self):
        _, idea = self._trip_location('Pier', day=0)
        visit = self._mark(self.editor, [self.editor], stop=idea, date='2026-06-02')
        idea.refresh_from_db()
        self.assertEqual(idea.day_id, get_day_by_index(self.trip, 2).id)

        response = self._undo(self.editor, visit, return_to_ideas=str(idea.id))

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())
        idea.refresh_from_db()
        self.assertEqual((idea.day_id, idea.is_global, idea.logged_visit_id), (None, False, None))
        self.assertEqual(response.data['removed_items'], [])
        self.assertEqual([(row['id'], row['day']) for row in response.data['items']], [(str(idea.id), None)])

    def test_return_to_ideas_must_be_a_stop_this_visit_marked(self):
        visit = self._mark(self.editor, [self.editor])
        _, other = self._trip_location('Pier', day=2)

        response = self._undo(self.editor, visit, return_to_ideas=str(other.id))

        self.assertEqual(response.status_code, 400, response.data)
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())
        other.refresh_from_db()
        self.assertEqual(other.day_id, get_day_by_index(self.trip, 2).id)

    def test_the_creator_cannot_delete_a_visit_for_everyone(self):
        """Undo is its own action; ``for_everyone`` is the location owner's again."""
        visit = self._mark(self.editor, [self.editor, self.viewer])

        self.as_user(self.editor)
        response = self.client.delete(f'/api/visits/{visit.id}/?for_everyone=true')

        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data['code'], 'permission_denied')
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())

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

    def test_creator_cannot_undo_after_the_window(self):
        visit = self._mark(self.editor, [self.editor, self.viewer])
        Visit.objects.filter(pk=visit.pk).update(
            created_at=timezone.now() - timedelta(seconds=MARK_VISITED_UNDO_SECONDS + 1)
        )

        response = self._undo(self.editor, visit)

        self.assertEqual(response.status_code, 403, response.data)
        self.assertEqual(response.data['code'], 'permission_denied')
        self.assertTrue(Visit.objects.filter(pk=visit.pk).exists())

    def test_marking_again_after_undo_emails_again(self):
        """The undone mark's e-mail never went, so marking the right visit again is e-mailed."""
        with self.captureOnCommitCallbacks(execute=True):
            visit = self._mark(self.editor, [self.editor, self.viewer])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self._undo(self.editor, visit).status_code, 200)
        run_pending_jobs()
        self.assertEqual(mail.outbox, [])

        with self.captureOnCommitCallbacks(execute=True):
            self._mark(self.editor, [self.editor, self.viewer])
        run_pending_jobs()

        self.assertEqual([m.to for m in mail.outbox], [['viewer@example.com']])

    def test_undoing_one_mark_keeps_the_email_of_a_later_one(self):
        """Undo cancels the undone mark's e-mail only: a mark made just after it is still e-mailed."""
        _, pier_stop = self._trip_location('Pier', day=2)
        with self.captureOnCommitCallbacks(execute=True):
            first = self._mark(self.editor, [self.editor, self.viewer])
        with self.captureOnCommitCallbacks(execute=True):
            self._mark(self.editor, [self.editor, self.viewer], stop=pier_stop)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self._undo(self.editor, first).status_code, 200)

        run_pending_jobs()

        self.assertEqual([m.to for m in mail.outbox], [['viewer@example.com']])
        self.assertIn('Pier', mail.outbox[0].body)

    def test_two_marks_within_the_hour_send_one_email(self):
        _, pier_stop = self._trip_location('Pier', day=2)
        with self.captureOnCommitCallbacks(execute=True):
            self._mark(self.editor, [self.editor, self.viewer])
        with self.captureOnCommitCallbacks(execute=True):
            self._mark(self.editor, [self.editor, self.viewer], stop=pier_stop)

        run_pending_jobs()

        self.assertEqual([m.to for m in mail.outbox], [['viewer@example.com']])
        self.assertEqual(Notification.objects.filter(user=self.viewer).count(), 2)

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
