"""
A public location shows the public its owner's visits only (decision Q3). A signed-in reader also
sees the visits they went on themselves; members of a collection holding it see what they did before.
"""
from datetime import date

from django.core.files.base import ContentFile
from django.test import override_settings

from adventures.models import Activity, Collection, CollectionGuestLink, Location, Lodging, Trail
from adventures.services.day_plan import convert_collection
from adventures.tests.activities.factories import make_gpx, walk
from adventures.tests.base import make_user
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june, utc


class PublicLocationVisitsTests(TempMedia, TravelerTestBase):
    """
    The hut is public. ``self.trip`` (owner, editor, viewer) holds it. The owner went in May on their
    own; the editor went on the trip without the owner.
    """

    def setUp(self):
        super().setUp()
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)
        self.hut.refresh_from_db()
        self.owners = self.visit([self.owner], utc(2026, 5, 1), notes='Owner alone')
        self.editors = self.visit([self.editor], june(2), collection=self.trip, notes='Editor alone')
        self.trail = Trail.objects.create(
            user=self.owner, location=self.hut, name='Reinebringen', link='https://example.com/reinebringen'
        )

    def activity(self, user, visit, name):
        return Activity.objects.create(
            user=user, visit=visit, trail=self.trail, name=name,
            gpx_file=ContentFile(make_gpx(walk(30)), name=f'{name}.gpx'),
        )

    def shown(self):
        response = self.client.get(f'/api/locations/{self.hut.id}/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.data, {v['id'] for v in response.data['visits']}

    def test_anonymous_sees_owner_visit_only(self):
        self.as_anonymous()
        place, ids = self.shown()
        self.assertIn(str(self.owners.id), ids)
        self.assertNotIn(str(self.editors.id), ids)
        self.assertNotIn('Editor alone', str(place))

    def test_anonymous_cannot_fetch_cotraveler_activity_file(self):
        theirs = self.activity(self.editor, self.editors, 'editor-hike')
        mine = self.activity(self.owner, self.owners, 'owner-hike')
        self.as_anonymous()
        self.assertEqual(self.client.get(f'/media/{theirs.gpx_file.name}').status_code, 404)
        self.assertEqual(self.client.get(f'/media/{mine.gpx_file.name}').status_code, 200)

    def test_trip_member_still_sees_all_trip_visits(self):
        self.as_user(self.viewer)
        _, ids = self.shown()
        self.assertEqual(ids, {str(self.owners.id), str(self.editors.id)})
        theirs = self.activity(self.editor, self.editors, 'editor-hike')
        self.client.force_login(self.viewer)  # the media view reads the session, not DRF's force_authenticate
        self.assertEqual(self.client.get(f'/media/{theirs.gpx_file.name}').status_code, 200)

    def test_signed_in_cotraveler_sees_own_visit_on_public_location(self):
        # Someone who went once (a former member, say) and is in no collection holding the hut now.
        former = make_user('former')
        theirs = self.visit([former], utc(2026, 4, 1), notes='Former alone')
        self.as_user(former)
        _, ids = self.shown()
        self.assertEqual(ids, {str(self.owners.id), str(theirs.id)})
        # Any other signed-in reader sees the owner's visit only.
        self.as_user(self.stranger)
        _, ids = self.shown()
        self.assertEqual(ids, {str(self.owners.id)})

    def third_party_visit(self):
        """A third person's visit to the hut on another trip of the owner's, which ``self.trip`` is not part of."""
        third = make_user('third')
        other = Collection.objects.create(
            user=self.owner, name='Winter', type='trip', start_date=date(2026, 2, 1), end_date=date(2026, 2, 5),
        )
        convert_collection(other)
        other.shared_with.add(third)
        self.hut.collections.add(other)
        return self.visit([third], utc(2026, 2, 2), collection=other, notes='Third alone')

    def test_trip_member_does_not_see_third_party_visit_on_public_location(self):
        thirds = self.third_party_visit()
        hike = self.activity(thirds.travelers.get(), thirds, 'third-hike')
        self.activity(self.owner, self.owners, 'owner-hike')
        self.as_user(self.viewer)
        place, ids = self.shown()
        self.assertEqual(ids, {str(self.owners.id), str(self.editors.id)})
        self.assertNotIn('Third alone', str(place))
        self.assertEqual([trail['activity_count'] for trail in place['trails']], [1])
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get(f'/media/{hike.gpx_file.name}').status_code, 404)
        self.assertEqual(self.client.get(f'/api/activities/{hike.id}/').status_code, 404)

    def test_guest_link_does_not_see_third_party_visit_on_public_location(self):
        thirds = self.third_party_visit()
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Family')
        self.as_anonymous()
        trip = self.client.get(f'/api/collections/{self.trip.id}/', HTTP_X_GUEST_TOKEN=link.token)
        self.assertEqual(trip.status_code, 200, trip.content)
        place = next(row for row in trip.data['locations'] if row['id'] == str(self.hut.id))
        self.assertEqual({v['id'] for v in place['visits']}, {str(self.owners.id), str(self.editors.id)})
        self.assertNotIn(str(thirds.id), str(trip.data))

    def test_anonymous_trail_activity_count_counts_only_owner_visit_activities(self):
        self.activity(self.owner, self.owners, 'owner-hike')
        self.activity(self.editor, self.editors, 'editor-hike')
        self.as_anonymous()
        place, _ = self.shown()
        self.assertEqual([trail['activity_count'] for trail in place['trails']], [1])
        # A member of the trip counts both, as before.
        self.as_user(self.viewer)
        place, _ = self.shown()
        self.assertEqual([trail['activity_count'] for trail in place['trails']], [2])


@override_settings(ALLOW_PUBLIC_ACCESS=True)
class StoryVisitFilesTests(TempMedia, TravelerTestBase):
    """A published story shows no visits, so its readers fetch none of their files but the photos it shows; what it shows stays readable."""

    def setUp(self):
        super().setUp()
        self.mine = self.visit([self.owner], june(1))
        self.publish('public', attachments=True, gpx=True)

    def fetch(self, name):
        self.as_anonymous()
        self.client.logout()
        return self.client.get(f'/media/{name}').status_code

    def test_story_reader_cannot_fetch_visit_file(self):
        # The story shows this trip's visit photos (test_visit_images), not their files or tracks.
        ticket = self.attachment(self.owner, self.mine, name='ticket')
        hike = Activity.objects.create(
            user=self.owner, visit=self.mine, name='Hike', gpx_file=ContentFile(make_gpx(walk(30)), name='hike.gpx'),
        )
        for name in (ticket.file.name, hike.gpx_file.name):
            with self.subTest(name=name):
                self.assertEqual(self.fetch(name), 403)

    def test_story_reader_still_fetches_what_the_story_shows(self):
        day = self.trip.itinerary_days.get(index=1)
        hotel = Lodging.objects.create(user=self.owner, name='Rorbu', collection=self.trip)
        cover = self.photo(self.owner, self.mine, name='cover.png')
        Collection.objects.filter(pk=self.trip.pk).update(primary_image=cover)
        ridge = Activity.objects.create(
            user=self.owner, day=day, name='Ridge', gpx_file=ContentFile(make_gpx(walk(30)), name='ridge.gpx'),
        )
        shown = [
            self.photo(self.owner, self.hut, name='hut.png').image.name,
            self.attachment(self.owner, self.hut, name='map').file.name,
            self.photo(self.owner, day, name='day.png').image.name,
            self.photo(self.owner, hotel, name='rorbu.png').image.name,
            ridge.gpx_file.name,
            cover.image.name,
        ]
        self.as_anonymous()
        story = self.client.get(f'/api/collections/{self.trip.id}/')
        self.assertEqual(story.status_code, 200, story.content)
        for name in shown:
            with self.subTest(name=name):
                self.assertIn(name.split('/', 1)[1], str(story.json()))
                self.assertEqual(self.fetch(name), 200)
