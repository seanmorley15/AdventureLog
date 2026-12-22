"""Marking visited from a trip records the trip on the visit, also for a trip location not on the plan."""
from datetime import date
from decimal import Decimal
from unittest import mock

from django.contrib.contenttypes.models import ContentType

from adventures.models import Collection, Location, Visit
from adventures.services.day_plan import convert_collection, get_day_by_index, log_day, log_visited, place_object
from adventures.services.travelers import TravelerError
from adventures.services.visited import counts_for, has_started
from adventures.tests.day_plan.base import plan_request, utc
from adventures.tests.travelers.helpers import TravelerTestBase


class MarkVisitedTripTests(TravelerTestBase):
    def log_stop(self, user):
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )

    def add_visit(self, user, location, collection, start='2026-06-02T00:00:00Z', **extra):
        self.as_user(user)
        return self.client.post('/api/visits/', {
            'location': str(location.id), 'collection': str(collection.id), 'start_date': start, 'end_date': start,
            **extra,
        }, format='json')

    def stops_of(self, location, collection=None):
        from adventures.models import CollectionItineraryItem

        return CollectionItineraryItem.objects.filter(
            collection=collection or self.trip, content_type__model='location', object_id=location.id,
        )

    def test_planner_mark_accepts_rating_and_note(self):
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'
        self.as_user(self.editor)
        response = self.client.post(url, {'rating': 6}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())
        response = self.client.post(url, {'rating': 4.5, 'notes': 'Windy at the top'}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        visit = Visit.objects.get(pk=response.data['visit']['id'])
        self.assertEqual((visit.rating, visit.notes), (4.5, 'Windy at the top'))
        # Marked again by someone else: they join it, and what is there is never replaced.
        self.as_user(self.owner)
        response = self.client.post(url, {'rating': 1, 'notes': 'Other words'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        visit.refresh_from_db()
        self.assertEqual((visit.rating, visit.notes), (4.5, 'Windy at the top'))

    def test_planner_mark_accepts_a_cost(self):
        url = f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/'
        self.as_user(self.editor)
        response = self.client.post(url, {'cost': '12.50', 'cost_currency': 'EUR'}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        visit = Visit.objects.get(pk=response.data['visit']['id'])
        self.assertEqual((visit.cost.amount, str(visit.cost.currency)), (Decimal('12.50'), 'EUR'))
        # Marked again with another cost: the one there is kept.
        self.as_user(self.owner)
        response = self.client.post(url, {'cost': 99, 'cost_currency': 'USD'}, format='json')
        self.assertEqual(response.status_code, 200, response.data)
        visit.refresh_from_db()
        self.assertEqual((visit.cost.amount, str(visit.cost.currency)), (Decimal('12.50'), 'EUR'))

    def test_planner_mark_cost_without_a_currency_takes_the_users(self):
        self.editor.default_currency = 'GBP'
        self.editor.save()
        self.as_user(self.editor)
        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {'cost': 5}, format='json'
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual((response.data['visit']['cost'], response.data['visit']['cost_currency']), ('5.00', 'GBP'))

    def test_mark_visited_on_a_stop_sets_the_trip(self):
        response = self.log_stop(self.editor)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Visit.objects.get(pk=response.data['visit']['id']).collection_id, self.trip.id)
        self.assertEqual(str(response.data['visit']['collection']), str(self.trip.id))

    def test_mark_day_visited_sets_the_trip(self):
        self.as_user(self.editor)
        day = get_day_by_index(self.trip, 1)
        response = self.client.post(f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/', {}, format='json')
        self.assertIn(response.status_code, (200, 201), response.data)
        self.assertEqual(set(Visit.objects.filter(location=self.hut).values_list('collection_id', flat=True)),
                         {self.trip.id})

    def test_reusing_a_visit_with_no_trip_gives_it_this_trip(self):
        visit = self.visit([self.owner], end_date='2026-06-01T23:59:59Z')
        response = self.log_stop(self.editor)
        self.assertEqual(response.data['visit']['id'], str(visit.id))
        visit.refresh_from_db()
        self.assertEqual(visit.collection_id, self.trip.id)

    def test_another_trips_visit_on_the_same_dates_is_not_reused(self):
        other = Collection.objects.create(
            user=self.owner, name='Other', type='trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3)
        )
        self.hut.collections.add(other)
        theirs = self.visit([self.owner], end_date='2026-06-01T23:59:59Z', collection=other)

        response = self.log_stop(self.owner)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotEqual(response.data['visit']['id'], str(theirs.id))

    def test_mark_visited_on_a_location_not_on_the_plan(self):
        cabin = Location.objects.create(user=self.owner, name='Cabin')
        cabin.collections.add(self.trip)

        response = self.add_visit(self.editor, cabin, self.trip)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Visit.objects.get(pk=response.data['id']).collection_id, self.trip.id)
        self.assertFalse(self.stops_of(cabin).exists())

    def test_marking_unplaced_trip_location_places_it_on_that_day(self):
        cabin = Location.objects.create(user=self.owner, name='Cabin')
        cabin.collections.add(self.trip)

        response = self.add_visit(self.editor, cabin, self.trip, place_on_day=True)

        self.assertEqual(response.status_code, 201, response.data)
        stop = self.stops_of(cabin).get()
        self.assertEqual(stop.day_id, get_day_by_index(self.trip, 2).id)
        self.assertEqual(str(stop.logged_visit_id), response.data['id'])

    def test_marking_unplaced_trip_location_on_an_undated_trip_keeps_it_in_ideas(self):
        from adventures.services.day_plan import plan_by_days

        someday = Collection.objects.create(user=self.owner, name='Someday', type='trip')
        plan_by_days(someday, count=3)
        cabin = Location.objects.create(user=self.owner, name='Cabin')
        cabin.collections.add(someday)

        response = self.add_visit(self.owner, cabin, someday, place_on_day=True)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertFalse(self.stops_of(cabin, someday).exists())

    def test_placing_a_marked_location_leaves_a_location_already_on_the_plan_alone(self):
        from adventures.services.day_plan import move_placement

        move_placement(self.trip, self.stop, day=None)

        response = self.add_visit(self.owner, self.hut, self.trip, place_on_day=True)

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(list(self.stops_of(self.hut).values_list('pk', 'day_id')), [(self.stop.pk, None)])

    def test_collection_must_be_editable_and_hold_the_location(self):
        self.assertEqual(self.add_visit(self.viewer, self.hut, self.trip).status_code, 403)
        elsewhere = Collection.objects.create(user=self.owner, name='Elsewhere', type='trip')
        self.assertEqual(self.add_visit(self.owner, self.hut, elsewhere).status_code, 403)
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def mark_ideas_stop(self, user, day):
        from adventures.services.day_plan import move_placement

        move_placement(self.trip, self.stop, day=None)
        self.as_user(user)
        return self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {'date': day}, format='json'
        )

    def test_marking_from_a_dated_trip_keeps_the_visit_within_its_dates_for_the_owner_too(self):
        response = self.mark_ideas_stop(self.owner, '2026-05-15')
        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_outside_trip'))
        self.assertFalse(Visit.objects.filter(location=self.hut).exists())

    def test_marking_ideas_item_places_it_on_that_day(self):
        day_two = get_day_by_index(self.trip, 2)

        response = self.mark_ideas_stop(self.editor, '2026-06-02')

        self.assertEqual(response.status_code, 201, response.data)
        self.stop.refresh_from_db()
        self.assertEqual(self.stop.day_id, day_two.id)
        self.assertEqual(self.stop.date, date(2026, 6, 2))
        self.assertEqual(str(response.data['item']['day']), str(day_two.id))
        self.assertEqual(str(self.stop.logged_visit_id), response.data['visit']['id'])

    def test_marking_ideas_item_with_an_older_visit_places_it_on_that_day(self):
        older = self.visit([self.owner], start='2026-06-03T00:00:00Z', end_date='2026-06-03T00:00:00Z')

        response = self.mark_ideas_stop(self.owner, '2026-06-03')

        self.assertEqual(response.data['visit']['id'], str(older.id))
        self.stop.refresh_from_db()
        self.assertEqual(self.stop.day_id, get_day_by_index(self.trip, 3).id)

    def test_marking_ideas_item_on_an_undated_trip_keeps_it_in_ideas(self):
        from adventures.services.day_plan import plan_by_days

        someday = Collection.objects.create(user=self.owner, name='Someday', type='trip')
        plan_by_days(someday, count=3)
        self.hut.collections.add(someday)
        idea, _ = place_object(someday, ContentType.objects.get_for_model(Location), self.hut.id, day=None)

        visit, created = log_visited(idea, visit_date=date(2026, 6, 2), actor=self.owner)

        self.assertTrue(created)
        idea.refresh_from_db()
        self.assertIsNone(idea.day_id)
        self.assertEqual(idea.logged_visit_id, visit.id)

    def test_an_older_visit_outside_the_trip_dates_is_not_claimed(self):
        older = self.visit([self.owner], start='2026-05-15T00:00:00Z', end_date='2026-05-15T00:00:00Z')
        response = self.mark_ideas_stop(self.owner, '2026-05-15')
        self.assertEqual(response.status_code, 400, response.data)
        older.refresh_from_db()
        self.assertIsNone(older.collection_id)


# 23:30 UTC on 10 Jan 2027: already 11 Jan 08:30 in Tokyo, still 10 Jan 18:30 in New York.
NOW = utc(2027, 1, 10, 23, 30)
# 20:00 UTC on 10 Jan 2027: 11 Jan 09:00 in Auckland.
AUCKLAND_MORNING = utc(2027, 1, 10, 20, 0)


class VisitZoneTests(TravelerTestBase):
    """A visit marked from the plan records the marker's zone, so it counts as soon as it is marked."""

    def setUp(self):
        super().setUp()
        self.winter = Collection.objects.create(
            user=self.owner, name='Winter', type='trip', start_date=date(2027, 1, 10), end_date=date(2027, 1, 12),
            timezone='America/New_York',
        )
        convert_collection(self.winter)
        self.winter.shared_with.add(self.editor)
        self.cabin = Location.objects.create(user=self.owner, name='Cabin')
        self.cabin.collections.add(self.winter)
        self.item_on_jan_11, _ = place_object(
            self.winter, ContentType.objects.get_for_model(Location), self.cabin.id,
            day=get_day_by_index(self.winter, 2),
        )

    def at(self, moment):
        patcher = mock.patch('django.utils.timezone.now', return_value=moment)
        patcher.start()
        self.addCleanup(patcher.stop)

    def mark(self, visit_date, timezone_name, item=None):
        visit, _ = log_visited(
            item or self.item_on_jan_11, visit_date=visit_date, actor=self.owner, timezone_name=timezone_name,
        )
        return visit

    def test_visit_records_device_zone_and_counts_at_once(self):
        self.at(NOW)
        visit = self.mark(date(2027, 1, 11), 'Asia/Tokyo')
        self.assertEqual(visit.timezone, 'Asia/Tokyo')
        self.assertIs(has_started(visit, now=NOW), True)

    def test_auckland_morning_visit_counts_for_marker(self):
        self.at(AUCKLAND_MORNING)
        visit = self.mark(date(2027, 1, 11), 'Pacific/Auckland')
        self.assertEqual(visit.timezone, 'Pacific/Auckland')
        self.assertIs(counts_for(visit, self.owner, now=AUCKLAND_MORNING), True)

    def test_unknown_device_zone_falls_back_to_trip_zone(self):
        self.at(NOW)
        visit = self.mark(date(2027, 1, 10), 'Atlantic/Faroe')  # not in TIMEZONES
        self.assertEqual(visit.timezone, self.winter.timezone)

    def test_future_day_still_refused_in_marker_zone(self):
        self.at(NOW)
        with self.assertRaises(TravelerError):
            self.mark(date(2027, 1, 12), 'Asia/Tokyo')
        self.assertFalse(Visit.objects.filter(location=self.cabin).exists())

    def test_stop_zone_behind_the_device_still_counts_at_once(self):
        # The stop is in Los Angeles, where it is still 10 Jan; the marker's Tokyo device says 11 Jan.
        self.item_on_jan_11.timezone = 'America/Los_Angeles'
        self.item_on_jan_11.save(update_fields=['timezone'])
        self.at(NOW)
        visit = self.mark(date(2027, 1, 11), 'Asia/Tokyo')
        self.assertEqual(visit.timezone, 'Asia/Tokyo')
        self.assertIs(counts_for(visit, self.owner, now=NOW), True)

    def test_device_behind_the_trip_zone_records_the_trip_zone(self):
        # A Tokyo trip marked from a New York device on Tokyo's 11 Jan: the trip zone makes it count now.
        Collection.objects.filter(pk=self.winter.pk).update(timezone='Asia/Tokyo')
        self.item_on_jan_11.refresh_from_db()
        self.at(NOW)
        visit = self.mark(date(2027, 1, 11), 'America/New_York')
        self.assertEqual(visit.timezone, 'Asia/Tokyo')
        self.assertIs(counts_for(visit, self.owner, now=NOW), True)

    def test_log_day_records_the_device_zone(self):
        self.at(NOW)
        log_day(self.winter, get_day_by_index(self.winter, 2), actor=self.owner, timezone_name='Asia/Tokyo')
        self.assertEqual(list(Visit.objects.filter(location=self.cabin).values_list('timezone', flat=True)),
                         ['Asia/Tokyo'])

    def test_a_marked_visit_stays_all_day_on_its_local_date_whatever_its_zone(self):
        # Mark visited and log-day write UTC midnight on both bounds with the marker's zone: by the
        # one visit rule (``is_visit_all_day``) that is a date, on the day that was marked.
        from adventures.services.day_plan.dates import is_visit_all_day, visit_local_dates

        self.at(NOW)
        marked = self.mark(date(2027, 1, 10), 'America/New_York')
        hut = Location.objects.create(user=self.owner, name='Hut')
        hut.collections.add(self.winter)
        place_object(self.winter, ContentType.objects.get_for_model(Location), hut.id,
                     day=get_day_by_index(self.winter, 2))
        log_day(self.winter, get_day_by_index(self.winter, 2), actor=self.owner, timezone_name='Asia/Tokyo')
        logged = Visit.objects.get(location=hut)
        self.assertEqual((marked.timezone, logged.timezone), ('America/New_York', 'Asia/Tokyo'))

        self.as_user(self.owner)
        events = {
            e['title']: e for e in
            self.client.get('/api/calendar/events/', {'collection': str(self.winter.id)}).json()['events']
            if e['type'] == 'visit'
        }
        for visit, day, name in ((marked, date(2027, 1, 10), 'Cabin'), (logged, date(2027, 1, 11), 'Hut')):
            with self.subTest(name=name):
                self.assertIs(is_visit_all_day(visit.start_date, visit.end_date), True)
                self.assertEqual(visit_local_dates(visit.start_date, visit.end_date, visit.timezone), (day, day))
                self.assertIs(events[name]['all_day'], True)
                self.assertEqual(events[name]['start'], f'{day.isoformat()}T00:00:00Z')

    def test_mark_visited_and_log_day_requests_take_the_device_zone(self):
        self.at(NOW)
        self.as_user(self.editor)
        response = self.client.post(
            f'/api/collections/{self.winter.id}/itinerary-items/{self.item_on_jan_11.id}/log-visit/',
            {'timezone': 'Asia/Tokyo'}, format='json',
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data['visit']['timezone'], 'Asia/Tokyo')

        hut = Location.objects.create(user=self.owner, name='Hut')
        hut.collections.add(self.winter)
        place_object(self.winter, ContentType.objects.get_for_model(Location), hut.id,
                     day=get_day_by_index(self.winter, 1))
        response = plan_request(self.client, self.winter, 'log-day', {
            'day': get_day_by_index(self.winter, 1).id, 'timezone': 'Atlantic/Faroe',
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['visits'][0]['timezone'], 'America/New_York')
