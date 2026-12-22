"""
A visit carries one rating, shared by its travelers; a location shows the average of the visit
ratings the reader may see, and its own rating until any visit is rated (decision Q25).
"""
from django.test import override_settings

from adventures.models import Location
from adventures.services import travelers
from adventures.services.visit_ratings import rating_summary
from adventures.tests.travelers.helpers import TravelerTestBase, june, utc


class VisitRatingTests(TravelerTestBase):
    def summary(self, location=None):
        response = self.client.get(f'/api/locations/{(location or self.hut).id}/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.data['rating_summary']

    def test_average_of_visit_ratings(self):
        self.visit([self.owner], utc(2026, 5, 1), rating=4)
        self.visit([self.owner], utc(2026, 5, 8), rating=5)
        self.visit([self.owner], utc(2026, 5, 9))  # not rated: left out of the average
        self.as_user(self.owner)
        self.assertEqual(self.summary(), {'average': 4.5, 'count': 2, 'source': 'visits'})
        # The list endpoint says the same.
        rows = self.client.get('/api/locations/').json()['results']
        self.assertEqual(rows[0]['rating_summary'], {'average': 4.5, 'count': 2, 'source': 'visits'})

    def test_falls_back_to_location_rating(self):
        Location.objects.filter(pk=self.hut.pk).update(rating=3)
        self.visit([self.owner], utc(2026, 5, 1))
        self.as_user(self.owner)
        self.assertEqual(self.summary(), {'average': 3, 'count': 0, 'source': 'location'})
        Location.objects.filter(pk=self.hut.pk).update(rating=None)
        self.assertEqual(self.summary(), {'average': None, 'count': 0, 'source': None})

    def test_public_reader_average_uses_visible_visits_only(self):
        Location.objects.filter(pk=self.hut.pk).update(is_public=True, rating=1)
        self.visit([self.owner], utc(2026, 5, 1), rating=4)
        self.visit([self.editor], june(2), collection=self.trip, rating=2)
        self.as_anonymous()
        self.assertEqual(self.summary(), {'average': 4, 'count': 1, 'source': 'visits'})
        self.as_user(self.viewer)  # a trip member sees both visits
        self.assertEqual(self.summary(), {'average': 3, 'count': 2, 'source': 'visits'})

    def test_rating_out_of_range_rejected(self):
        self.as_user(self.owner)
        for rating in (-1, 5.5):
            response = self.client.post(
                '/api/visits/',
                {'location': str(self.hut.id), 'start_date': '2026-05-01T00:00:00Z', 'rating': rating},
                format='json',
            )
            self.assertEqual(response.status_code, 400, response.content)
            self.assertIn('rating', response.json()['fields'])
        visit = self.visit([self.owner], utc(2026, 5, 1))
        response = self.client.patch(f'/api/visits/{visit.id}/', {'rating': 6}, format='json')
        self.assertEqual(response.status_code, 400, response.content)
        response = self.client.patch(f'/api/visits/{visit.id}/', {'rating': 4.5}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['rating'], 4.5)

    def test_ordering_by_rating_uses_the_average(self):
        # The hut is rated 1 itself, but its visits average 5: it sorts above a place rated 3.
        Location.objects.filter(pk=self.hut.pk).update(rating=1)
        self.visit([self.owner], utc(2026, 5, 1), rating=5)
        Location.objects.create(user=self.owner, name='Rated', rating=3)
        Location.objects.create(user=self.owner, name='Unrated')
        self.as_user(self.owner)
        names = [row['name'] for row in self.client.get('/api/locations/', {'ordering': '-rating'}).json()['results']]
        self.assertEqual(names, ['Hut', 'Rated', 'Unrated'])
        names = [row['name'] for row in self.client.get('/api/locations/', {'ordering': 'rating'}).json()['results']]
        self.assertEqual(names, ['Rated', 'Hut', 'Unrated'])

    def test_exports_get_the_number_the_page_shows(self):
        # Share cards and PDFs have no serializer: the one-location helper gives the API's answer.
        Location.objects.filter(pk=self.hut.pk).update(is_public=True, rating=1)
        self.hut.refresh_from_db()
        self.visit([self.owner], utc(2026, 5, 1), rating=4)
        self.visit([self.editor], june(2), collection=self.trip, rating=2)
        self.as_anonymous()
        self.assertEqual(rating_summary(None, self.hut), self.summary())
        self.as_user(self.owner)
        self.assertEqual(rating_summary(self.owner, self.hut), self.summary())
        self.assertEqual(rating_summary(self.owner, self.hut)['average'], 3)

    def test_take_my_visits_keeps_the_rating(self):
        self.visit([self.editor], june(2), collection=self.trip, rating=4.5)
        copy = travelers.take_my_visits(self.hut, self.editor)
        self.assertEqual(list(copy.visits.values_list('rating', flat=True)), [4.5])

    def test_ordering_uses_only_the_visits_the_reader_sees(self):
        # The editor sees their own trip visit (2), not the owner's solo May visit (5).
        self.visit([self.editor], june(2), collection=self.trip, rating=2)
        self.visit([self.owner], utc(2026, 5, 1), rating=5)
        Location.objects.create(user=self.editor, name='Mid', rating=3)
        self.as_user(self.editor)
        rows = self.client.get('/api/locations/', {'ordering': '-rating'}).json()['results']
        self.assertEqual([row['name'] for row in rows], ['Mid', 'Hut'])
        self.assertEqual(rows[1]['rating_summary']['average'], 2)

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_story_and_its_pdf_show_the_owners_rating(self):
        # A story shows the number its owner sees (everyone's visit ratings), here on a place that is
        # not public, through place_details; the story PDF prints the same. Without place_details, none.
        from adventures.services.exports.pdf.data import apply_story_groups, get_collection_for_pdf
        from adventures.services.exports.pdf.layout import Ctx

        Location.objects.filter(pk=self.hut.pk).update(rating=1)
        self.visit([self.owner], utc(2026, 5, 1), rating=4)
        self.visit([self.editor], june(2), collection=self.trip, rating=2)

        def story_and_pdf():
            self.as_anonymous()
            place = self.client.get(f'/api/collections/{self.trip.id}/').json()['locations'][0]
            collection = get_collection_for_pdf(self.trip.id)
            apply_story_groups(collection)
            ctx = Ctx(collection=collection, options=None, story=True, styles={}, width=0, media=None, maps=None)
            return place.get('rating'), ctx.rating_of(collection.locations.all()[0])

        self.publish('public', place_details=True)
        self.assertEqual(story_and_pdf(), (3, 3))
        self.publish('public')
        self.assertEqual(story_and_pdf(), (None, None))

    def test_profile_sorts_by_the_rating_shown(self):
        # A public profile's "rating" order follows the cards: the hut's owner visit (5) beats a 4.
        type(self.owner).objects.filter(pk=self.owner.pk).update(public_profile=True)
        Location.objects.filter(pk=self.hut.pk).update(is_public=True, rating=1)
        self.visit([self.owner], utc(2026, 5, 1), rating=5)
        Location.objects.create(user=self.owner, name='Four', rating=4, is_public=True)
        Location.objects.create(user=self.owner, name='Unrated', is_public=True)
        self.as_user(self.stranger)
        rows = self.client.get(f'/api/users/{self.owner.username}/locations/', {'ordering': 'rating'}).json()['results']
        self.assertEqual([row['name'] for row in rows], ['Hut', 'Four', 'Unrated'])
