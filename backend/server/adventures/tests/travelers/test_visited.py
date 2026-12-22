"""
Visited is per person: a place counts for the people who travelled there, and what a trip member sees
of the places they travelled to (lists, pins, stats, regions, calendar, search, dashboard, PDF, map
layers) follows the member, not the place's owner. Each place is listed once however joins fan out.
"""
import uuid
from datetime import datetime, timedelta, timezone as dt_timezone
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from adventures.models import Activity, Category, Collection, Location, Visit
from adventures.services import travelers
from adventures.services.calendar_events import get_calendar_events_for_user
from adventures.services.dashboard import build_dashboard_data
from adventures.services.exports.pdf import PdfOptions, build_collection_pdf, get_collection_for_pdf
from adventures.services.exports.pdf.data import visit_info
from adventures.services.geocoding.assignment import geocode_and_assign_location
from adventures.services.search.global_search import global_search
from adventures.services.travelers import where_ive_been_q
from adventures.services.user_stats import UserStatsService
from adventures.services.visited_regions import sync_visited_regions
from adventures.tests.travelers.helpers import TravelerTestBase, june
from adventures.utils.get_is_visited import is_location_visited
from core.geo import make_point
from worldtravel.models import City, Country, Region, VisitedCity, VisitedRegion


class VisitedPerPersonTests(TravelerTestBase):
    def test_visited_only_for_travelers(self):
        self.visit([self.editor], june(1))
        self.assertTrue(is_location_visited(self.hut, self.editor))
        self.assertFalse(is_location_visited(self.hut, self.owner))

    def test_default_user_is_owner(self):
        self.visit([self.owner], june(1))
        self.assertTrue(is_location_visited(self.hut))
        self.assertTrue(self.hut.is_visited_status())
        self.assertFalse(self.hut.is_visited_status(self.editor))

    def test_future_visit_not_visited(self):
        self.visit([self.editor], timezone.now() + timedelta(days=30))
        self.assertFalse(is_location_visited(self.hut, self.editor))

    def test_perspective_user(self):
        def perspective(user):
            return travelers.perspective_user(type('R', (), {'user': user})(), self.hut)

        # Someone who reaches the place but did not travel, or a stranger, or nobody, sees it as its owner does.
        self.visit([self.editor], june(1))
        self.assertEqual(perspective(self.viewer), self.viewer)
        self.assertEqual(perspective(self.stranger), self.owner)
        self.assertEqual(perspective(AnonymousUser()), self.owner)
        # A traveler sees their own, member or not.
        self.visit([self.stranger], june(2))
        self.assertEqual(perspective(self.stranger), self.stranger)

    def test_visited_by_annotation_matches_python(self):
        self.visit([self.editor], june(1))
        future = Location.objects.create(user=self.owner, name='Later')
        self.visit([self.editor], timezone.now() + timedelta(days=30), location=future)
        for user in (self.owner, self.editor, self.viewer):
            rows = Location.objects.annotate(v=travelers.visited_by(user)).values_list('pk', 'v')
            for pk, flag in rows:
                self.assertEqual(flag, is_location_visited(Location.objects.get(pk=pk), user), (user, pk))

    def test_visit_later_today_agrees_with_python(self):
        later = timezone.now().replace(hour=23, minute=59, second=0, microsecond=0)
        self.visit([self.editor], later)
        row = Location.objects.filter(pk=self.hut.pk).annotate(v=travelers.visited_by(self.editor)).get()
        self.assertEqual(row.v, is_location_visited(self.hut, self.editor))
        self.assertTrue(row.v)


class WhereIveBeenTests(TravelerTestBase):
    """The places someone has been (``where_ive_been_q``): each once, without DISTINCT, however many joins would fan out."""

    def setUp(self):
        super().setUp()
        # The hut is in two of the editor's trips, with two visits they travelled on.
        self.second = Collection.objects.create(user=self.owner, name='Second')
        self.second.shared_with.add(self.editor)
        self.hut.collections.add(self.second)
        for day in ('2026-06-01', '2026-06-02'):
            self.visit([self.owner, self.editor], f'{day}T00:00:00Z')
        self.own = Location.objects.create(user=self.editor, name='Own')
        self.untravelled = Location.objects.create(user=self.owner, name='Untravelled')
        self.untravelled.collections.add(self.trip)
        self.left = Location.objects.create(user=self.owner, name='Left behind')
        self.visit([self.editor], location=self.left)

    def test_each_place_once_without_distinct(self):
        with CaptureQueriesContext(connection) as queries:
            names = list(Location.objects.filter(where_ive_been_q(self.editor)).values_list('name', flat=True))
        self.assertEqual(sorted(names), ['Hut', 'Own'])
        self.assertNotIn('DISTINCT', queries[0]['sql'])
        # A member who travelled nowhere has been nowhere, though they reach the trip's places.
        self.assertFalse(Location.objects.filter(where_ive_been_q(self.viewer)).exists())
        self.assertFalse(Location.objects.filter(where_ive_been_q(self.stranger)).exists())

    def test_lists_and_pins_show_each_place_once(self):
        self.as_user(self.editor)
        for query in ('', '?in_collection=true', '?is_visited=true', '?ordering=date'):
            with self.subTest(query=query):
                body = self.client.get(f'/api/locations/{query}').json()
                names = [row['name'] for row in body['results']]
                self.assertEqual(len(names), len(set(names)), names)
                self.assertIn('Hut', names)
        self.assertEqual(self.client.get('/api/locations/?in_collection=false').json()['count'], 1)
        pins = self.client.get('/api/locations/pins/').json()
        self.assertEqual(sorted(p['name'] for p in pins), ['Hut', 'Own'])
        self.assertIs(next(p for p in pins if p['name'] == 'Hut')['is_visited'], True)
        self.assertIs(next(p for p in pins if p['name'] == 'Own')['is_visited'], False)

    def test_ownership_filter_splits_owned_from_shared(self):
        self.as_user(self.editor)

        def names(query):
            return sorted(row['name'] for row in self.client.get(f'/api/locations/?{query}').json()['results'])

        self.assertEqual(names('ownership=owned'), ['Own'])
        self.assertEqual(names('ownership=shared'), ['Hut'])
        self.assertEqual(names('ownership=all'), ['Hut', 'Own'])
        self.assertEqual(self.client.get('/api/locations/?ownership=owned').json()['visited_count'], 0)
        self.assertEqual(self.client.get('/api/locations/?ownership=nope').status_code, 400)


class CountingTests(TravelerTestBase):
    """The owner and the editor travelled to the hut together; the viewer is a member who did not."""

    def setUp(self):
        super().setUp()
        cache.clear()
        self.together = self.visit([self.owner, self.editor], june(1), end_date=june(2))
        self.country = Country.objects.create(name='Norway', country_code='NO', coordinates=make_point(8, 61))
        self.region = Region.objects.create(id='NO-18', name='Nordland', country=self.country)
        self.city = City.objects.create(id='NO-18-1', name='Reine', region=self.region, coordinates=make_point(13.0, 67.9))

    def test_editor_list_includes_hut_visited(self):
        self.as_user(self.editor)
        body = self.client.get('/api/locations/').json()
        rows = {row['id']: row for row in body['results']}
        self.assertTrue(rows[str(self.hut.id)]['is_visited'])
        self.assertEqual(body['visited_count'], 1)

    def test_non_traveling_member_has_no_pins(self):
        self.as_user(self.viewer)
        self.assertEqual(self.client.get('/api/locations/pins/').json(), [])

    def test_traveled_place_outside_membership_not_listed(self):
        self.hut.collections.remove(self.trip)
        self.as_user(self.editor)
        ids = [row['id'] for row in self.client.get('/api/locations/').json()['results']]
        self.assertNotIn(str(self.hut.id), ids)
        pins = [row['id'] for row in self.client.get('/api/locations/pins/').json()]
        self.assertNotIn(str(self.hut.id), pins)

    def test_editor_dashboard_recent_has_hut(self):
        data = build_dashboard_data(self.editor, self.editor)
        self.assertEqual([row['id'] for row in data['recent_locations']], [str(self.hut.id)])

    def test_geocode_marks_region_for_each_traveler(self):
        self.hut.coordinates = make_point(13.0, 67.9)
        self.hut.save(update_fields=['coordinates'], _skip_geocode=True)
        result = SimpleNamespace(data={'region_id': self.region.id, 'city_id': self.city.id})
        with patch('adventures.services.geocoding.assignment.reverse_geocode_service', return_value=result):
            geocode_and_assign_location(str(self.hut.id))
        for user in (self.owner, self.editor):
            self.assertTrue(VisitedRegion.objects.filter(user=user, region=self.region).exists())
            self.assertTrue(VisitedCity.objects.filter(user=user, city=self.city).exists())
        self.assertFalse(VisitedRegion.objects.filter(user=self.viewer).exists())

    def test_visit_later_today_marks_region_and_city(self):
        Location.objects.filter(pk=self.hut.pk).update(region=self.region, city=self.city)
        self.hut.refresh_from_db()
        late = datetime.combine(timezone.now().date(), datetime.max.time(), tzinfo=dt_timezone.utc).replace(microsecond=0)
        self.together.start_date = late.replace(hour=23, minute=59, second=0)
        self.together.save()
        travelers.mark_regions_for_travelers(self.hut)
        for user in (self.owner, self.editor):
            self.assertTrue(VisitedRegion.objects.filter(user=user, region=self.region).exists())
            self.assertTrue(VisitedCity.objects.filter(user=user, city=self.city).exists())

    def test_sync_visited_regions_uses_traveled(self):
        Location.objects.filter(pk=self.hut.pk).update(region=self.region)
        sync_visited_regions(self.editor)
        self.assertTrue(VisitedRegion.objects.filter(user=self.editor, region=self.region).exists())
        sync_visited_regions(self.viewer)
        self.assertFalse(VisitedRegion.objects.filter(user=self.viewer).exists())

    def test_pdf_marks_visited_for_exporter(self):
        hut = Location.objects.prefetch_related('visits__travelers').get(pk=self.hut.pk)
        self.assertTrue(visit_info(hut, self.editor)[0])
        self.assertFalse(visit_info(hut, self.viewer)[0])
        self.assertTrue(visit_info(hut)[0])
        collection = get_collection_for_pdf(self.trip.id)
        pdf = build_collection_pdf(collection, options=PdfOptions(), viewer=self.editor)
        self.assertTrue(pdf.startswith(b'%PDF'))

    def test_pdf_last_visit_comes_from_the_viewers_own_visits(self):
        later = self.visit([self.owner], june(4))
        hut = Location.objects.prefetch_related('visits__travelers').get(pk=self.hut.pk)
        self.assertEqual(visit_info(hut, self.editor)[1], june(1).date())
        self.assertEqual(visit_info(hut, self.owner)[1], later.start_date.date())
        self.assertEqual(visit_info(hut)[1], later.start_date.date())


class MemberPerspectiveTests(TravelerTestBase):
    """Calendar, search, duplicates, list order, stats and the dashboard follow the member, not the place's owner."""

    def setUp(self):
        super().setUp()
        self.together = self.visit([self.owner, self.editor], june(1), end_date=june(1))

    def test_calendar_shows_the_visit_and_names_only_a_trip_the_member_is_on(self):
        # The lowest pk would win if every collection holding the place were considered.
        secret = Collection.objects.create(id=uuid.UUID(int=0), user=self.owner, name='Owner only')
        self.hut.collections.add(secret)
        events = get_calendar_events_for_user(self.editor, start='2026-05-30', end='2026-06-05', types='visit')
        self.assertEqual([e['resource_id'] for e in events], [str(self.hut.id)])
        self.assertEqual([(e['collection_id'], e['collection_name']) for e in events], [(str(self.trip.id), 'Lofoten')])
        owner_events = get_calendar_events_for_user(self.owner, start='2026-05-30', end='2026-06-05', types='visit')
        self.assertEqual([e['collection_name'] for e in owner_events], ['Owner only'])

    def test_search_finds_a_place_the_member_travelled_to(self):
        hits = global_search(self.editor, 'Hut', types={'location'})['results']
        self.assertEqual([hit['id'] for hit in hits], [str(self.hut.id)])
        # A member who never went still finds the trip's places (OF-F11.1); someone outside it does not.
        self.assertEqual([hit['id'] for hit in global_search(self.viewer, 'Hut', types={'location'})['results']],
                         [str(self.hut.id)])
        self.assertEqual(global_search(self.stranger, 'Hut', types={'location'})['results'], [])

    def test_duplicate_check_finds_a_place_travelled_to_and_says_whether_the_asker_visited(self):
        def matches(user):
            self.as_user(user)
            response = self.client.post('/api/locations/check-duplicates/', {'name': 'Hut'}, format='json')
            self.assertEqual(response.status_code, 200, response.content)
            return [(m['id'], m['is_visited']) for m in response.json()['matches']]

        self.assertEqual(matches(self.editor), [(str(self.hut.id), True)])
        self.together.travelers.set([self.editor])
        self.assertEqual(matches(self.owner), [(str(self.hut.id), False)])

    def test_list_date_order_uses_the_viewers_own_visits(self):
        pier = Location.objects.create(user=self.owner, name='Pier', is_public=False)
        pier.collections.add(self.trip)
        self.visit([self.editor], june(2), location=pier)
        # Someone else's later visit to the hut must not move it ahead for the editor.
        self.visit([self.owner], june(3))
        self.as_user(self.editor)
        response = self.client.get('/api/locations/?ordering=-date')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([row['name'] for row in response.json()['results']], ['Pier', 'Hut'])

    def test_trips_count_includes_trips_they_joined(self):
        stats = UserStatsService().build_user_stats(self.editor, self.editor, include_categories=False)
        self.assertEqual(stats['trips_count'], 1)
        Collection.objects.create(user=self.editor, name='Mine')
        stats = UserStatsService().build_user_stats(self.editor, self.editor, include_categories=False)
        self.assertEqual(stats['trips_count'], 2)

    def test_dashboard_shows_upcoming_and_active_trips_they_joined(self):
        today = timezone.now().date()
        Collection.objects.filter(pk=self.trip.pk).update(start_date=today, end_date=today + timedelta(days=2))
        soon = Collection.objects.create(
            user=self.owner, name='Soon', start_date=today + timedelta(days=10), end_date=today + timedelta(days=12),
        )
        soon.shared_with.add(self.editor)
        data = build_dashboard_data(self.editor, self.editor)
        self.assertEqual(data['active_trip']['id'], str(self.trip.id))
        self.assertEqual([trip['id'] for trip in data['upcoming_trips']], [str(soon.id)])
        self.assertIsNone(build_dashboard_data(self.stranger, self.stranger)['active_trip'])


class MapLayerTests(TravelerTestBase):
    """
    The map's layers follow where you have been: ``/api/activities/`` lists the tracks at places you own
    or travelled to (not every place of every shared trip), and ``/api/categories/?include_traveled=1``
    adds the read-only categories of the places you travelled to, for the filter.
    """

    def setUp(self):
        super().setUp()
        self.huts = Category.objects.create(user=self.owner, name='huts', display_name='Huts', icon='H')
        self.piers = Category.objects.create(user=self.owner, name='piers', display_name='Piers', icon='P')
        self.hut.category = self.huts
        self.hut.save()
        self.pier = Location.objects.create(user=self.owner, name='Pier', category=self.piers)
        self.pier.collections.add(self.trip)

        together = self.visit([self.owner, self.editor], june(1))
        Activity.objects.create(user=self.editor, visit=together, name='My run')
        Activity.objects.create(user=self.owner, visit=together, name='Their run')
        owners = self.visit([self.owner], june(2), location=self.pier)  # a trip visit the editor was not on
        self.pier_walk = Activity.objects.create(user=self.owner, visit=owners, name='Pier walk')
        home = Visit.objects.create(location=Location.objects.create(user=self.editor, name='Home'), start_date=june(5))
        Activity.objects.create(user=self.editor, visit=home, name='Home ride')

    def _names(self, response):
        self.assertEqual(response.status_code, 200, response.content)
        body = response.json()
        rows = body['results'] if isinstance(body, dict) else body
        return sorted(row['name'] for row in rows)

    def _categories(self, url):
        # Saving a place gives its owner a `general` category; not what these tests are about.
        return [c for c in self.client.get(url).json() if c['name'] != 'general']

    def test_activities_list_only_places_ive_been(self):
        self.as_user(self.editor)
        self.assertEqual(self._names(self.client.get('/api/activities/')), ['Home ride', 'My run', 'Their run'])
        # The trip's other place is still readable one by one.
        self.assertEqual(self.client.get(f'/api/activities/{self.pier_walk.id}/').status_code, 200)
        self.as_user(self.owner)
        self.assertEqual(self._names(self.client.get('/api/activities/')), ['My run', 'Pier walk', 'Their run'])

    def test_categories_include_the_ones_of_places_ive_been(self):
        Category.objects.create(user=self.editor, name='home', display_name='Home', icon='h')
        self.as_user(self.editor)
        own = self._categories('/api/categories/')
        self.assertEqual([(c['name'], c['read_only']) for c in own], [('home', False)])

        listed = self._categories('/api/categories/?include_traveled=1')
        self.assertEqual(
            [(c['name'], c['read_only'], c['num_locations']) for c in listed],
            [('home', False, 0), ('huts', True, 1)],
        )
        # Still the owner's to change.
        self.assertEqual(self.client.patch(f'/api/categories/{self.huts.id}/', {'icon': 'X'}, format='json').status_code, 404)
        self.assertEqual(self.client.delete(f'/api/categories/{self.huts.id}/').status_code, 404)

    def test_a_name_i_have_is_not_repeated(self):
        Category.objects.create(user=self.editor, name='huts', display_name='My huts', icon='m')
        self.as_user(self.editor)
        listed = self._categories('/api/categories/?include_traveled=1')
        self.assertEqual([(c['name'], c['display_name'], c['read_only']) for c in listed], [('huts', 'My huts', False)])

    def test_my_category_counts_the_places_ive_been_by_that_name(self):
        # The location filter lists both for `huts`, so the count has to say 2, not just the one I own.
        mine = Category.objects.create(user=self.editor, name='huts', display_name='My huts', icon='m')
        Location.objects.create(user=self.editor, name='My hut', category=mine)
        self.as_user(self.editor)
        listed = self._categories('/api/categories/?include_traveled=1')
        self.assertEqual([(c['name'], c['num_locations']) for c in listed], [('huts', 2)])
        listed = self.client.get('/api/locations/?category=huts').json()
        self.assertEqual(listed['count'], 2)
        # Managing your categories still counts only your own places.
        self.assertEqual([(c['name'], c['num_locations']) for c in self._categories('/api/categories/')], [('huts', 1)])
