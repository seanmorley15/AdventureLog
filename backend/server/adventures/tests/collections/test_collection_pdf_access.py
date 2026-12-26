"""Who may get a collection's PDF, directly or made in the background, and whose visits it shows."""
from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from adventures.models import Activity, Collection, CollectionGuestLink, CollectionMember, Location, Visit
from adventures.tests.collections.test_collection_pdf import BookFixtureMixin, pdf_text
from adventures.tests.travelers.helpers import TempMedia, utc
from jobs.testing import run_pending_jobs

User = get_user_model()


def background_pdf_text(testcase, user, collection, **headers):
    """The text of the PDF ``user`` starts in the background, run and downloaded as the job's owner."""
    client = APIClient()
    client.force_authenticate(user)
    response = client.post(f'/api/collections/{collection.id}/pdf/', {'photos': False}, format='json', **headers)
    testcase.assertEqual(response.status_code, 202, response.content)
    run_pending_jobs()
    job = client.get(f'/api/jobs/{response.json()["id"]}/').json()
    testcase.assertEqual(job['status'], 'succeeded', job)
    return pdf_text(b''.join(client.get(job['download_url']).streaming_content))


class GuestLinkPdfTests(TempMedia, BookFixtureMixin, TestCase):
    """
    Someone on a guest link, signed in or not, gets the visits of the collection the link opens: no
    dates or ratings of the owner's other visits, not even at a public location.
    """

    def setUp(self):
        super().setUp()
        self.make_users()
        self.stranger = User.objects.create_user(username='bookguest', password='testpass123')

    def _visit(self, location, day, rating, **fields):
        visit = Visit.objects.create(location=location, start_date=day, rating=rating, **fields)
        visit.travelers.set([self.user])

    def _texts(self, collection):
        """The PDF's text as a signed-out guest downloads it, then a signed-in one."""
        link = CollectionGuestLink.objects.create(collection=collection, role='viewer')
        texts = []
        for user in (None, self.stranger):
            client = APIClient()
            client.force_authenticate(user)
            response = client.get(
                f'/api/collections/{collection.id}/pdf/', {'photos': 'false'}, HTTP_X_GUEST_TOKEN=link.token
            )
            self.assertEqual(response.status_code, 200)
            texts.append(pdf_text(response.content))
        return texts

    def test_a_trip_book_shows_only_the_trips_visits(self):
        trip = self.make_trip()
        Location.objects.filter(pk=self.eiffel.pk).update(is_public=True)
        other = Collection.objects.create(user=self.user, name='Other trip')
        other.locations.add(self.eiffel)
        self._visit(self.eiffel, utc(2026, 6, 12, 10), 4, collection=trip)
        self._visit(self.eiffel, utc(2025, 3, 3), 1, collection=other)
        self._visit(self.eiffel, utc(2024, 2, 2), 1)
        for text in self._texts(trip):
            self.assertIn('Visited Jun 12', text)
            self.assertIn('Rated 4/5', text)
            self.assertIn('Rating 4/5', text)
            for hidden in ('Visited Mar 03', 'Visited Feb 02', 'Rated 1/5', 'Rating 2/5'):
                self.assertNotIn(hidden, text)

    def test_the_guest_copy_names_members_as_the_page_does_but_not_who_travelled(self):
        # A guest's page lists the collaborators; ``travelers.visible_travelers`` gives a guest nobody.
        trip = self.make_trip()
        visit = Visit.objects.create(location=self.eiffel, start_date=utc(2026, 6, 12, 10), collection=trip)
        visit.travelers.set([self.user, self.friend])
        for text in self._texts(trip):
            self.assertIn('Shared with Alex', text)
            self.assertNotIn('Travelers', text)
            self.assertNotIn('Sam', text)

    def test_the_guest_copy_leaves_out_reservation_numbers(self):
        for text in self._texts(self.make_trip()):
            self.assertNotIn('HDM-48213', text)

    def test_a_guest_who_makes_it_in_the_background_gets_the_same(self):
        trip = self.make_trip()
        self._visit(self.eiffel, utc(2026, 6, 12, 10), 4, collection=trip)
        self._visit(self.eiffel, utc(2025, 3, 3), 1)
        link = CollectionGuestLink.objects.create(collection=trip, role='viewer')
        text = background_pdf_text(self, self.stranger, trip, HTTP_X_GUEST_TOKEN=link.token)
        self.assertIn('Visited Jun 12', text)
        self.assertNotIn('HDM-48213', text)
        self.assertNotIn('Visited Mar 03', text)

    def test_a_signed_in_guest_reads_distances_in_their_own_units(self):
        trip = self.make_trip()
        day = trip.itinerary_days.get(date=date(2026, 6, 13))
        Activity.objects.create(user=self.user, day=day, name='Seine walk', sport_type='Walk', distance=5200)
        self.stranger.measurement_system = 'imperial'
        self.stranger.save()
        signed_out, signed_in = self._texts(trip)
        self.assertIn('5.2 km', signed_out)
        self.assertIn('3.2 mi', signed_in)

    def test_a_field_guide_shows_only_the_folders_visits(self):
        folder = self.make_folder()  # Utopie has a visit of its own, on 2 March
        self._visit(self.luxembourg, utc(2026, 4, 5), 4, collection=folder)
        for text in self._texts(folder):
            self.assertIn('1 visited', text)
            self.assertIn('Apr 05, 2026', text)
            self.assertNotIn('Mar 02, 2026', text)


class BackgroundPdfAccessTests(TempMedia, BookFixtureMixin, TestCase):
    """Whoever may download a collection's PDF may have it made in the background; nobody else."""

    def setUp(self):
        super().setUp()
        self.make_users()
        self.trip = self.make_trip()
        self.stranger = User.objects.create_user(username='bookstranger', password='testpass123')

    def test_a_viewer_gets_the_members_copy_with_their_own_visits(self):
        CollectionMember.objects.filter(collection=self.trip, user=self.friend).update(role='viewer')
        for day, who in ((12, self.user), (13, self.friend)):
            visit = Visit.objects.create(location=self.eiffel, start_date=utc(2026, 6, day, 10), collection=self.trip)
            visit.travelers.set([who])
        text = background_pdf_text(self, self.friend, self.trip)
        self.assertIn('HDM-48213', text)
        self.assertIn('Visited Jun 13', text)
        self.assertNotIn('Visited Jun 12', text)

    def test_a_public_reader_gets_the_story(self):
        self.trip.visibility = Collection.Visibility.SIGNED_IN
        self.trip.save()
        text = background_pdf_text(self, self.stranger, self.trip)
        self.assertIn('Eiffel Tower', text)
        self.assertNotIn('HDM-48213', text)

    def test_a_stranger_cannot_start_it_or_reach_someone_elses(self):
        url = f'/api/collections/{self.trip.id}/pdf/'
        client = APIClient()
        client.force_authenticate(self.friend)
        job = client.post(url, {'photos': False}, format='json')
        self.assertEqual(job.status_code, 202)
        run_pending_jobs()
        client.force_authenticate(self.stranger)
        self.assertEqual(client.post(url).status_code, 404)
        for path in ('', 'download/'):
            self.assertEqual(client.get(f'/api/jobs/{job.json()["id"]}/{path}').status_code, 404)

    def test_other_posts_stay_the_owners(self):
        client = APIClient()
        client.force_authenticate(self.friend)
        self.assertIn(client.post(f'/api/collections/{self.trip.id}/duplicate/').status_code, (403, 404))
        self.assertIn(client.post(f'/api/collections/{self.trip.id}/archive/').status_code, (403, 404))
