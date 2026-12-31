"""A visit starts today or earlier, by its own time zone; it may end later."""
from datetime import datetime, timedelta, timezone as dt_timezone
from unittest import mock

from adventures.models import Visit
from adventures.services.day_plan import get_day_by_index
from adventures.tests.travelers.helpers import TravelerTestBase

# 10:00 UTC on 2026-12-10: already 2026-12-10 23:00 in Auckland, and 2026-12-11 00:00 in Kiritimati.
NOW = datetime(2026, 12, 10, 10, 0, tzinfo=dt_timezone.utc)


@mock.patch('django.utils.timezone.now', return_value=NOW)
class VisitsInThePastTests(TravelerTestBase):
    def add(self, start, end=None, timezone=None):
        self.as_user(self.owner)
        data = {'location': str(self.hut.id), 'start_date': start, 'end_date': end or start}
        if timezone:
            data['timezone'] = timezone
        return self.client.post('/api/visits/', data, format='json')

    def test_a_visit_tomorrow_is_refused(self, _now):
        response = self.add('2026-12-12T00:00:00Z')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertEqual(response.data['code'], 'visit_in_future')
        self.assertFalse(Visit.objects.exists())

    def test_today_late_evening_ahead_of_utc_is_allowed(self, _now):
        # 22:00 on Dec 10 in Auckland is 09:00 UTC on Dec 10.
        response = self.add('2026-12-10T09:00:00Z', timezone='Pacific/Auckland')
        self.assertEqual(response.status_code, 201, response.data)

    def test_an_all_day_visit_for_a_date_already_begun_somewhere_is_allowed(self, _now):
        response = self.add('2026-12-11T00:00:00Z')
        self.assertEqual(response.status_code, 201, response.data)

    def test_moving_a_visit_into_the_future_is_refused_but_notes_are_fine(self, _now):
        visit_id = self.add('2026-12-01T00:00:00Z').data['id']

        moved = self.client.patch(f'/api/visits/{visit_id}/', {
            'start_date': '2026-12-20T00:00:00Z', 'end_date': '2026-12-20T00:00:00Z',
        }, format='json')
        noted = self.client.patch(f'/api/visits/{visit_id}/', {'notes': 'Windy'}, format='json')

        self.assertEqual((moved.status_code, moved.data.get('code')), (400, 'visit_in_future'))
        self.assertEqual(noted.status_code, 200, noted.data)

    def test_a_stay_under_way_can_end_later_but_not_start_later(self, _now):
        response = self.add('2026-12-10T00:00:00Z', end='2026-12-12T00:00:00Z')
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(response.data['you_went'])

        moved = self.client.patch(f"/api/visits/{response.data['id']}/", {
            'start_date': '2026-12-12T00:00:00Z',
        }, format='json')
        self.assertEqual((moved.status_code, moved.data.get('code')), (400, 'visit_in_future'))

    def test_a_visit_already_in_the_future_can_move_to_another_future_date(self, _now):
        # Saved before visits had to start by today.
        later = datetime(2026, 12, 20, tzinfo=dt_timezone.utc)
        visit = self.visit([self.owner], start=later, end_date=later)
        self.as_user(self.owner)
        moves = (
            (f'/api/visits/{visit.id}/', lambda dates: dates, 22),
            (f'/api/locations/{self.hut.id}/', lambda dates: {'visits': [{'id': str(visit.id), **dates}]}, 24),
        )
        for url, body, day in moves:
            with self.subTest(url=url):
                date = f'2026-12-{day}T00:00:00Z'
                response = self.client.patch(url, body({'start_date': date, 'end_date': date}), format='json')
                self.assertEqual(response.status_code, 200, response.data)
                visit.refresh_from_db()
                self.assertEqual(visit.start_date.day, day)

    def test_a_note_on_a_future_visit_with_no_zone_saves_with_the_forms_zone(self, _now):
        later = datetime(2026, 12, 20, tzinfo=dt_timezone.utc)
        visit = self.visit([self.owner], start=later, end_date=later)
        self.as_user(self.owner)
        response = self.client.patch(f'/api/visits/{visit.id}/', {
            'start_date': '2026-12-20T00:00:00Z', 'end_date': '2026-12-20T00:00:00Z',
            'timezone': 'Europe/Paris', 'notes': 'Book the hut',
        }, format='json')
        self.assertEqual(response.status_code, 200, response.data)

    def test_mark_visited_on_a_future_day_is_refused(self, _now):
        self.trip.start_date = (NOW + timedelta(days=5)).date()
        self.trip.end_date = (NOW + timedelta(days=7)).date()
        self.trip.save()
        self.as_user(self.owner)

        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary-items/{self.stop.id}/log-visit/', {}, format='json'
        )

        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_in_future'))
        self.assertFalse(Visit.objects.exists())

    def test_mark_day_visited_on_a_future_day_is_refused(self, _now):
        self.trip.start_date = (NOW + timedelta(days=5)).date()
        self.trip.end_date = (NOW + timedelta(days=7)).date()
        self.trip.save()
        self.as_user(self.owner)
        day = get_day_by_index(self.trip, 1)

        response = self.client.post(f'/api/collections/{self.trip.id}/days/{day.id}/log-visit/', {}, format='json')

        self.assertEqual((response.status_code, response.data.get('code')), (400, 'visit_in_future'))
        self.assertFalse(Visit.objects.exists())
