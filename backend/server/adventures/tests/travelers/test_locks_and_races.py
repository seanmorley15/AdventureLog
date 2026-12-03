"""
Locks and races: the traveler rules lock what they change (visits in pk order, a collection with
FOR NO KEY UPDATE) before reading it, and every path finishes cleanly when someone else got there
first: two leaves make one copy, a visit deleted or left meanwhile is skipped, never a 500.
"""
from unittest import mock

from django.db import connection
from django.db.models.signals import m2m_changed, post_save
from django.test.utils import CaptureQueriesContext

from adventures.models import CollectionActivity, CollectionItineraryItem, Location, Visit
from adventures.services import travelers
from adventures.services.day_plan import visits as day_visits
from adventures.services.locations import copy as copying
from adventures.services.travelers import TravelerError
from adventures.tests.travelers.helpers import TravelerTestBase, utc
from adventures.views.collections.sharing import SharingActionsMixin


class VisitLockTests(TravelerTestBase):
    def _locks(self, call):
        with CaptureQueriesContext(connection) as queries:
            call()
        locks = [q['sql'] for q in queries if 'FOR UPDATE' in q['sql']]
        # Only the visit row: locking its location too would invert the order a location save takes.
        self.assertTrue(all('FOR UPDATE OF "adventures_visit"' in sql for sql in locks), locks)
        return locks

    def test_leave_join_and_delete_lock_the_visit(self):
        visit = self.visit([self.owner, self.editor])
        self.assertTrue(self._locks(lambda: travelers.leave(visit, self.editor)))
        self.assertTrue(self._locks(lambda: travelers.join(visit, self.viewer)))
        self.assertTrue(self._locks(lambda: travelers.remove_or_delete(visit, self.viewer)))

    def test_the_lenient_path_locks_the_visit_once(self):
        visit = self.visit([self.owner, self.editor])
        self.assertEqual(len(self._locks(lambda: travelers.detach_if_traveler(visit, self.editor))), 1)
        self.assertEqual(len(self._locks(lambda: travelers.remove_or_delete(visit, self.owner))), 1)

    def test_join_a_visit_deleted_meanwhile_is_404_not_a_database_error(self):
        visit = self.visit([self.editor])
        Visit.objects.filter(pk=visit.pk).delete()
        with self.assertRaises(TravelerError) as ctx:
            travelers.join(visit, self.viewer)
        self.assertEqual(ctx.exception.status, 404)

    def test_leave_reads_the_travelers_after_the_lock(self):
        # Another request took the owner off since this instance was loaded: leaving now empties it.
        visit = self.visit([self.owner, self.editor])
        stale = Visit.objects.get(pk=visit.pk)
        list(stale.travelers.all())  # loaded before the change
        Visit.objects.get(pk=visit.pk).travelers.remove(self.owner)
        self.assertTrue(travelers.leave(stale, self.editor))
        self.assertFalse(Visit.objects.filter(pk=visit.pk).exists())


class AddToTripLockTests(TravelerTestBase):
    """Adding people locks the visits first (pk order) and skips one deleted meanwhile, never a database error."""

    def test_locks_the_visits_in_pk_order_before_adding(self):
        for day in (1, 2, 3):
            self.visit([self.owner], utc(2026, 6, day, 12))
        with CaptureQueriesContext(connection) as queries:
            travelers.add_to_trip(self.trip, [self.editor], actor=self.owner)
        sql = [q['sql'] for q in queries]
        lock = next(i for i, q in enumerate(sql) if 'FOR UPDATE OF "adventures_visit"' in q)
        insert = next(i for i, q in enumerate(sql) if q.startswith('INSERT INTO "adventures_visit_travelers"'))
        self.assertLess(lock, insert)
        self.assertIn('ORDER BY "adventures_visit"."id" ASC', sql[lock])

    def test_a_visit_deleted_meanwhile_is_skipped(self):
        kept = self.visit([self.owner], utc(2026, 6, 1, 12))
        gone = self.visit([self.owner], utc(2026, 6, 2, 12))
        stale = list(Visit.objects.filter(pk__in=[kept.pk, gone.pk]).prefetch_related('travelers'))
        Visit.objects.filter(pk=gone.pk).delete()
        real = travelers._trip_gains
        with mock.patch.object(travelers, '_trip_gains', side_effect=lambda c, u, ids=None: (stale, real(c, u)[1], [])):
            result = travelers.add_to_trip(self.trip, [self.editor], actor=self.owner)
        self.assertEqual(result, {'visits': 1, 'locations': 1})
        self.assertEqual(self.names(kept), ['editor', 'owner'])

    def test_adding_to_a_visit_deleted_meanwhile_is_not_found(self):
        visit = self.visit([self.owner], utc(2026, 6, 1, 12))
        Visit.objects.filter(pk=visit.pk).delete()
        with self.assertRaises(TravelerError) as ctx:
            travelers.add_travelers(visit, [self.editor], self.owner, self.trip)
        self.assertEqual((ctx.exception.code, ctx.exception.status), ('not_found', 404))

    def test_log_visit_on_a_stop_whose_visit_was_deleted_meanwhile_is_not_a_500(self):
        visit = self.visit([self.owner], utc(2026, 6, 1, 12))
        self.stop.logged_visit = visit
        self.stop.save()
        stale = CollectionItineraryItem.objects.select_related('logged_visit').get(pk=self.stop.pk)
        Visit.objects.filter(pk=visit.pk).delete()
        with self.assertRaises(Exception) as ctx:
            day_visits.log_visited(stale, travelers=[self.editor], actor=self.owner)
        self.assertEqual(getattr(ctx.exception, 'code', None), 'not_found')


class LeaveRaceTests(TravelerTestBase):
    """
    Two leaves (or a leave and a removal) at once make one copy: releasing a member locks the collection
    first and reads their places and visits only after the lock, so the second one finds nothing to copy.
    """

    def setUp(self):
        super().setUp()
        self.shared = self.visit([self.owner, self.editor])

    def _copies(self):
        return Location.objects.filter(user=self.editor, name='Hut').count()

    def test_release_locks_the_collection_before_reading_anything(self):
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(travelers.release_member(self.trip, self.editor, keep_copies=True), 1)
        sql = [q['sql'] for q in queries]
        lock = next(i for i, q in enumerate(sql) if 'FOR NO KEY UPDATE OF' in q and 'adventures_collection' in q)
        first_read = next(i for i, q in enumerate(sql) if 'adventures_visit_travelers' in q)
        self.assertLess(lock, first_read, sql[:first_read + 1])

    def test_the_collection_lock_lets_rows_that_point_at_it_be_written(self):
        # A plain FOR UPDATE would block the KEY SHARE lock that inserting a row pointing at the
        # collection takes (add-travelers records an activity while holding visit locks a leave waits
        # on): FOR NO KEY UPDATE still makes two leaves wait for each other, but not that insert.
        with CaptureQueriesContext(connection) as queries:
            travelers.release_member(self.trip, self.editor, keep_copies=True)
        collection_locks = [q['sql'] for q in queries if 'adventures_collection"' in q['sql'] and 'FOR ' in q['sql']]
        self.assertTrue(collection_locks)
        for sql in collection_locks:
            self.assertIn('FOR NO KEY UPDATE OF', sql)

    def test_release_locks_every_visit_it_needs_at_once_in_pk_order(self):
        """A member on visits at two places: one lock statement, in pk order, before anything is written."""
        second = Location.objects.create(user=self.owner, name='Second', is_public=False)
        second.collections.add(self.trip)
        later = self.visit([self.owner, self.editor], '2026-06-02T00:00:00Z', location=second)
        self._assert_one_ordered_visit_lock(
            lambda: travelers.release_member(self.trip, self.editor, keep_copies=True), {self.shared.pk, later.pk}
        )

    def test_carry_out_locks_every_visit_at_once_in_pk_order(self):
        """Two people at two places (the later place first in the plan): one lock, in global pk order."""
        second = Location.objects.create(user=self.owner, name='Second', is_public=False)
        early = self.visit([self.viewer], '2026-06-02T00:00:00Z', location=second)
        # Make the hut's visit the higher pk, and plan it first, so per-place locking would go high then low.
        late = self.visit([self.editor], '2026-06-03T00:00:00Z')
        plan = [(self.hut, [self.editor]), (second, [self.viewer])]
        self._assert_one_ordered_visit_lock(lambda: travelers.carry_out(plan), {self.shared.pk, late.pk, early.pk})

    def _assert_one_ordered_visit_lock(self, run, expected):
        real = travelers._lock_visits
        calls = []

        def spy(visits):
            pks = real(visits)
            calls.append(pks)
            return pks

        with mock.patch.object(travelers, '_lock_visits', side_effect=spy), \
                CaptureQueriesContext(connection) as queries:
            run()
        self.assertEqual(calls[0], sorted(expected))
        sql = [q['sql'] for q in queries]
        first_lock = next(i for i, q in enumerate(sql) if 'FOR UPDATE OF "adventures_visit"' in q)
        first_write = next(i for i, q in enumerate(sql) if q.startswith(('INSERT', 'UPDATE', 'DELETE')))
        self.assertLess(first_lock, first_write)
        # Selecting only the pk, Django orders by the first column: the pk.
        self.assertRegex(sql[first_lock], r'^SELECT "adventures_visit"\."id" AS "pk" .* ORDER BY 1 ASC FOR UPDATE OF')

    def test_take_my_visits_locks_the_visits_before_reading_them(self):
        with CaptureQueriesContext(connection) as queries:
            travelers.take_my_visits(self.hut, self.editor)
        sql = [q['sql'] for q in queries]
        first_visit_query = next(i for i, q in enumerate(sql) if 'adventures_visit' in q)
        self.assertIn('FOR UPDATE OF "adventures_visit"', sql[first_visit_query])

    def test_a_release_that_finds_them_already_gone_copies_nothing(self):
        # What the second of two leaves sees once it holds the lock: the first one has removed them.
        self.trip.shared_with.remove(self.editor)
        self.assertEqual(travelers.release_member(self.trip, self.editor, keep_copies=True), 0)
        self.assertEqual(self._copies(), 0)
        self.assertIn(self.editor, self.shared.travelers.all())

    def test_leaving_twice_through_the_api_makes_one_copy(self):
        self.as_user(self.editor)
        url = f'/api/collections/{self.trip.id}/leave/'
        self.assertEqual(self.client.post(url, {'keep_copies': True}, format='json').status_code, 204)
        self.assertNotEqual(self.client.post(url, {'keep_copies': True}, format='json').status_code, 204)
        self.assertEqual(self._copies(), 1)


class SecondLeaveTests(TravelerTestBase):
    """
    What the second of two leaves or removals at once sees: it checked membership before the first
    committed, then finds them gone once it holds the lock. It is a clean no-op, not a second entry.
    """

    def setUp(self):
        super().setUp()
        self.visit([self.owner, self.editor])

    def _removed_entries(self):
        return CollectionActivity.objects.filter(collection=self.trip, verb=CollectionActivity.Verb.MEMBER_REMOVED).count()

    def _stale(self, name, value):
        """Make the check before the lock answer as it did before the first one committed."""
        return mock.patch.object(SharingActionsMixin, name, side_effect=value)

    def test_a_second_leave_after_the_lock_is_a_no_op(self):
        self.as_user(self.editor)
        url = f'/api/collections/{self.trip.id}/leave/'
        self.assertEqual(self.client.post(url, {'keep_copies': True}, format='json').status_code, 204)
        self.assertEqual(self._removed_entries(), 1)
        with self._stale('_member_leaving', lambda request, pk: self.trip):
            self.assertEqual(self.client.post(url, {'keep_copies': True}, format='json').status_code, 204)
        self.assertEqual(self._removed_entries(), 1)
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), 1)

    def test_a_removal_after_they_left_is_a_no_op(self):
        self.as_user(self.editor)
        self.client.post(f'/api/collections/{self.trip.id}/leave/', {'keep_copies': False}, format='json')
        self.as_user(self.owner)
        with self._stale('_member_named', lambda collection, uuid: self.editor):
            response = self.client.delete(f'/api/collections/{self.trip.id}/members/{self.editor.uuid}/')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self._removed_entries(), 1)
        # The removal always keeps copies; it did nothing, so none was made.
        self.assertFalse(Location.objects.filter(user=self.editor).exists())

    def test_a_place_delete_whose_plan_went_stale_still_deletes(self):
        # The delete planned to release the editor, who then left (taking their copy) before its locks.
        plan = travelers.place_release_plan([self.hut])
        self.assertEqual([u.pk for _, users in plan for u in users], [self.editor.pk])
        travelers.release_member(self.trip, self.editor, keep_copies=True)
        self.assertEqual(travelers.carry_out(plan), 0)
        self.assertEqual(Location.objects.filter(user=self.editor, name='Hut').count(), 1)


class InternalPathRaceTests(TravelerTestBase):
    """
    Paths that take someone off visits they read a moment earlier (copies, leaving, saving a location)
    finish when that already happened meanwhile, instead of failing the whole change.
    """

    def test_detach_if_traveler_tolerates_a_visit_already_left_or_gone(self):
        visit = self.visit([self.owner])
        self.assertEqual(travelers.detach_if_traveler(visit, self.editor), 'kept')
        Visit.objects.filter(pk=visit.pk).delete()
        self.assertEqual(travelers.detach_if_traveler(visit, self.editor), 'deleted')

    def test_take_my_visits_when_taken_off_meanwhile(self):
        visit = self.visit([self.owner, self.editor])
        real = copying.copy_visit_uploads

        def and_someone_removes_them(original, moved, user):
            real(original, moved, user)
            Visit.objects.get(pk=original.pk).travelers.remove(user)

        with mock.patch.object(copying, 'copy_visit_uploads', side_effect=and_someone_removes_them):
            copy = travelers.take_my_visits(self.hut, self.editor)
        self.assertEqual(copy.visits.count(), 1)
        self.assertEqual(self.names(visit), ['owner'])

    def test_leaving_without_copies_when_taken_off_one_visit_meanwhile(self):
        first = self.visit([self.owner, self.editor])
        second = self.visit([self.owner, self.editor], '2026-06-02T00:00:00Z')

        def also_take_them_off_the_other(sender, instance, action, pk_set=None, **kwargs):
            if action == 'post_remove' and self.editor.pk in (pk_set or ()):
                other = second if instance.pk == first.pk else first
                m2m_changed.disconnect(also_take_them_off_the_other, sender=Visit.travelers.through)
                Visit.objects.get(pk=other.pk).travelers.remove(self.editor)

        m2m_changed.connect(also_take_them_off_the_other, sender=Visit.travelers.through)
        try:
            travelers.release_member(self.trip, self.editor, keep_copies=False)
        finally:
            m2m_changed.disconnect(also_take_them_off_the_other, sender=Visit.travelers.through)
        self.assertFalse(Visit.objects.filter(travelers=self.editor).exists())
        self.assertEqual(Visit.objects.filter(location=self.hut).count(), 2)

    def test_saving_a_location_when_a_dropped_visit_was_deleted_meanwhile(self):
        kept = self.visit([self.owner])
        dropped = self.visit([self.owner], '2026-06-02T00:00:00Z')

        def delete_the_other(sender, instance, created=False, **kwargs):
            if instance.pk == kept.pk:
                post_save.disconnect(delete_the_other, sender=Visit)
                Visit.objects.filter(pk=dropped.pk).delete()

        post_save.connect(delete_the_other, sender=Visit)
        try:
            self.as_user(self.owner)
            response = self.client.patch(
                f'/api/locations/{self.hut.id}/',
                {'visits': [{'id': str(kept.id), 'start_date': '2026-06-01T00:00:00Z'}]}, format='json',
            )
        finally:
            post_save.disconnect(delete_the_other, sender=Visit)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(list(Location.objects.get(pk=self.hut.pk).visits.values_list('pk', flat=True)), [kept.pk])
