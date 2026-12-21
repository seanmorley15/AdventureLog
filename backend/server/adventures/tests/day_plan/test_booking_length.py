"""Bookings keep their dates and length on the day plan (Ideas, trip end)."""
from datetime import date, datetime
from zoneinfo import ZoneInfo

from adventures.models import (
    CollectionItineraryItem,
    Lodging,
    Transportation,
)
from adventures.services.day_plan import convert_collection
from adventures.tests.day_plan.base import DayPlanTestBase, utc, item_url, plan_request


class BookingNearTripEndTests(DayPlanTestBase):
    """A span clipped at the trip's last day clips only the plan: the booking keeps its length."""

    def setUp(self):
        super().setUp()
        self.trip = self.make_trip(start=date(2027, 1, 10), end=date(2027, 1, 14))  # 5 days
        convert_collection(self.trip)
        # 7 PM Jan 10 to 11 AM Jan 13 in New York: three nights.
        self.inn = Lodging.objects.create(
            user=self.user, name='Inn', collection=self.trip,
            check_in=utc(2027, 1, 11), check_out=utc(2027, 1, 13, 16), timezone='America/New_York',
        )

    def place(self, day_index, **extra):
        response = self.client.post(
            item_url(self.trip),
            {'content_type': 'lodging', 'object_id': str(self.inn.id), 'day_index': day_index, **extra},
            format='json',
        )
        self.assertIn(response.status_code, (200, 201), response.content)
        return CollectionItineraryItem.objects.select_related('day').get(pk=response.json()['id'])

    def reorder(self, item, day_index):
        response = self.client.post(
            f'/api/collections/{self.trip.id}/itinerary/reorder/',
            {'items': [{'id': str(item.id), 'day_index': day_index, 'is_global': False, 'order': 0}]},
            format='json',
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.inn.refresh_from_db()
        return CollectionItineraryItem.objects.select_related('day').get(pk=item.pk)

    def nights(self):
        self.inn.refresh_from_db()
        ny = ZoneInfo('America/New_York')
        return (self.inn.check_out.astimezone(ny).date() - self.inn.check_in.astimezone(ny).date()).days

    def test_ideas_stay_placed_on_last_day_keeps_its_nights(self):
        item = self.reorder(self.place(1, span_end_index=3), None)
        self.inn.refresh_from_db()
        self.assertEqual(self.inn.check_out, utc(2027, 1, 13, 16))

        item = self.reorder(item, 5)

        self.assertEqual(item.day.index, 5)
        self.assertIsNone(item.span_end_index)  # the plan span ends at the last day
        self.assertEqual(self.inn.check_in, utc(2027, 1, 15))  # 7 PM Jan 14 in New York
        self.assertEqual(self.inn.check_out, utc(2027, 1, 17, 16))  # 11 AM Jan 17
        self.assertEqual(self.nights(), 3)

    def test_stay_moved_near_the_end_keeps_its_nights(self):
        item = self.reorder(self.place(1, span_end_index=3), 4)

        self.assertEqual((item.day.index, item.span_end_index), (4, 5))
        self.assertEqual(self.inn.check_in, utc(2027, 1, 14))
        self.assertEqual(self.inn.check_out, utc(2027, 1, 16, 16))
        self.assertEqual(self.nights(), 3)

    def test_deleting_the_last_day_under_a_stay_keeps_its_nights(self):
        item = self.place(3, span_end_index=5)
        self.inn.refresh_from_db()
        placed = (self.inn.check_in, self.inn.check_out)
        self.assertEqual(placed, (utc(2027, 1, 13), utc(2027, 1, 15, 16)))

        response = plan_request(self.client, self.trip, 'days/delete', {'day': str(self.day(self.trip, 5).id)})

        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.span_end_index, 4)
        self.inn.refresh_from_db()
        self.assertEqual((self.inn.check_in, self.inn.check_out), placed)

    def test_shortening_the_trip_under_a_stay_keeps_its_nights(self):
        item = self.place(3, span_end_index=5)
        self.inn.refresh_from_db()
        placed = (self.inn.check_in, self.inn.check_out)

        response = plan_request(self.client, self.trip, 'duration', {'day_count': 4})

        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.span_end_index, 4)
        self.inn.refresh_from_db()
        self.assertEqual((self.inn.check_in, self.inn.check_out), placed)

    def patch(self, item, payload):
        response = self.client.patch(item_url(self.trip, item.id), payload, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.inn.refresh_from_db()
        return CollectionItineraryItem.objects.select_related('day').get(pk=item.pk)

    def test_clipped_stay_moved_back_to_day_1_keeps_its_nights(self):
        item = self.reorder(self.place(1, span_end_index=3), 4)
        self.assertEqual((item.span_end_index, self.nights()), (5, 3))

        item = self.reorder(item, 1)

        self.assertEqual((item.day.index, item.span_end_index), (1, 3))
        self.assertEqual((self.inn.check_in, self.inn.check_out), (utc(2027, 1, 11), utc(2027, 1, 13, 16)))
        self.assertEqual(self.nights(), 3)

        # The same through the placement PATCH with no span.
        item = self.reorder(item, 4)
        item = self.patch(item, {'day_index': 1, 'is_global': False})
        self.assertEqual((item.day.index, item.span_end_index), (1, 3))
        self.assertEqual(self.nights(), 3)

    def test_clipped_stay_span_grows_back_when_the_trip_is_extended(self):
        item = self.reorder(self.place(1, span_end_index=3), 4)
        placed = (self.inn.check_in, self.inn.check_out)

        response = plan_request(self.client, self.trip, 'duration', {'day_count': 8})

        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.span_end_index, 6)
        self.inn.refresh_from_db()
        self.assertEqual((self.inn.check_in, self.inn.check_out), placed)

    def test_explicit_shorten_from_the_start_of_a_stay_ending_on_the_last_day(self):
        item = self.place(3, span_end_index=5)
        self.assertEqual(self.nights(), 3)

        item = self.patch(item, {'day_index': 4, 'span_end_index': 5})

        self.assertEqual((item.day.index, item.span_end_index), (4, 5))
        self.assertEqual(self.inn.check_in, utc(2027, 1, 14))  # 7 PM Jan 13 in New York
        self.assertEqual(self.inn.check_out, utc(2027, 1, 15, 16))  # 11 AM Jan 15
        self.assertEqual(self.nights(), 2)

    def test_explicit_span_past_the_last_day_is_a_clip(self):
        item = self.place(1, span_end_index=3)

        item = self.patch(item, {'day_index': 4, 'span_end_index': 6})

        self.assertEqual((item.day.index, item.span_end_index), (4, 5))
        self.assertEqual(self.inn.check_in, utc(2027, 1, 14))
        self.assertEqual(self.inn.check_out, utc(2027, 1, 16, 16))
        self.assertEqual(self.nights(), 3)

    def test_deleting_a_middle_day_under_a_mid_trip_stay_keeps_its_nights(self):
        item = self.place(1, span_end_index=3)
        self.inn.refresh_from_db()
        placed = (self.inn.check_in, self.inn.check_out)

        response = plan_request(self.client, self.trip, 'days/delete', {'day': str(self.day(self.trip, 2).id)})

        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.span_end_index, 3)
        self.inn.refresh_from_db()
        self.assertEqual((self.inn.check_in, self.inn.check_out), placed)
        self.assertEqual(self.nights(), 3)

    def test_deleting_a_middle_day_under_a_stay_ending_on_the_last_day_keeps_its_nights(self):
        item = self.place(3, span_end_index=5)
        self.inn.refresh_from_db()
        placed = (self.inn.check_in, self.inn.check_out)

        response = plan_request(self.client, self.trip, 'days/delete', {'day': str(self.day(self.trip, 4).id)})

        self.assertEqual(response.status_code, 200, response.content)
        item.refresh_from_db()
        self.assertEqual(item.span_end_index, 4)
        self.inn.refresh_from_db()
        self.assertEqual((self.inn.check_in, self.inn.check_out), placed)
        self.assertEqual(self.nights(), 3)

    def test_check_in_only_stay_filled_in_its_zone_keeps_its_nights_when_dragged(self):
        # Only a check-in (3 PM Jan 11 in New York); "Ends on Day 4" from day 2 fills the check-out.
        ny = ZoneInfo('America/New_York')
        half = Lodging.objects.create(
            user=self.user, name='Half', collection=self.trip,
            check_in=datetime(2027, 1, 11, 15, tzinfo=ny), timezone='America/New_York',
        )
        response = self.client.post(
            item_url(self.trip),
            {'content_type': 'lodging', 'object_id': str(half.id), 'day_index': 2, 'span_end_index': 4},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        item = CollectionItineraryItem.objects.get(pk=response.json()['id'])
        half.refresh_from_db()
        # The filled check-out is on the morning-after day in New York, not the evening before.
        self.assertEqual(half.check_out.astimezone(ny).date(), date(2027, 1, 14))

        item = self.reorder(item, 1)

        half.refresh_from_db()
        self.assertEqual(item.span_end_index, 3)
        self.assertEqual(half.check_in.astimezone(ny), datetime(2027, 1, 10, 15, tzinfo=ny))
        self.assertEqual((half.check_out.astimezone(ny).date() - half.check_in.astimezone(ny).date()).days, 3)

    def test_departure_only_train_filled_in_its_zone_keeps_its_days_when_dragged(self):
        ny = ZoneInfo('America/New_York')
        train = Transportation.objects.create(
            user=self.user, name='Train', type='train', collection=self.trip,
            date=datetime(2027, 1, 11, 9, tzinfo=ny), start_timezone='America/New_York',
        )
        response = self.client.post(
            item_url(self.trip),
            {'content_type': 'transportation', 'object_id': str(train.id), 'day_index': 2, 'span_end_index': 3},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        item = CollectionItineraryItem.objects.get(pk=response.json()['id'])
        train.refresh_from_db()
        self.assertEqual(train.end_date.astimezone(ny).date(), date(2027, 1, 12))

        item = self.reorder(item, 4)

        train.refresh_from_db()
        self.assertEqual(item.span_end_index, 5)
        self.assertEqual(train.date.astimezone(ny), datetime(2027, 1, 13, 9, tzinfo=ny))
        self.assertEqual(train.end_date.astimezone(ny).date(), date(2027, 1, 14))

    def test_shortening_a_stay_inside_the_trip_still_shortens_it(self):
        item = self.place(1, span_end_index=3)

        response = self.client.patch(item_url(self.trip, item.id), {'day_index': 1, 'span_end_index': 2}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.nights(), 2)
