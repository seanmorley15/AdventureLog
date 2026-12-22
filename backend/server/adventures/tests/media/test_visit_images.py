"""
Photos on visits (decision Q27). Whoever can edit a visit adds and removes its photos, as on a
location, and the location's gallery shows its own photos plus the photos of the visits the reader
may see, each naming its visit. A published story shows its places' own photos and the photos of
the trip's visits there, whoever went, and its readers load those files.
"""
import io
import json
import zipfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from adventures.models import Collection, CollectionGuestLink, ContentImage, Location, Lodging
from adventures.tests.factories import PNG
from adventures.tests.travelers.helpers import TempMedia, TravelerTestBase, june, utc


class VisitImagesTests(TempMedia, TravelerTestBase):
    def upload(self, visit):
        return self.client.post(
            '/api/images/',
            {
                'content_type': 'visit', 'object_id': str(visit.id),
                'image': SimpleUploadedFile('view.png', PNG, content_type='image/png'),
            },
            format='multipart',
        )

    def gallery(self, location=None):
        response = self.client.get(f'/api/locations/{(location or self.hut).id}/')
        self.assertEqual(response.status_code, 200, response.content)
        return response.data

    def test_traveler_uploads_photo_to_visit(self):
        visit = self.visit([self.editor, self.viewer], june(1), collection=self.trip)
        self.as_user(self.editor)
        response = self.upload(visit)
        self.assertEqual(response.status_code, 201, response.content)
        photo = ContentImage.objects.get(pk=response.data['id'])
        self.assertEqual(photo.content_object, visit)

        shown = self.client.get(f'/api/visits/{visit.id}/')
        self.assertEqual([image['id'] for image in shown.data['images']], [str(photo.id)])
        self.assertEqual(shown.data['attachments'], [])

        # The location owner adds one too. A traveler who only views the trip cannot edit the visit,
        # so adds none, and neither does a stranger.
        self.as_user(self.owner)
        self.assertEqual(self.upload(visit).status_code, 201)
        for who in (self.viewer, self.stranger):
            with self.subTest(who=who.username):
                self.as_user(who)
                self.assertEqual(self.upload(visit).status_code, 403)

        # Whoever can edit the visit removes its photos, as on a location.
        self.as_user(self.owner)
        self.assertEqual(self.client.delete(f'/api/images/{photo.id}/').status_code, 204)

    def test_a_trip_viewer_who_did_not_travel_may_not_add(self):
        editors = self.visit([self.editor], june(1), collection=self.trip)
        self.as_user(self.viewer)
        self.assertEqual(self.upload(editors).status_code, 403)

    def photos_outside_the_trip(self):
        """Not part of the trip: a visit marked from another trip holding the hut, and one before the trip."""
        other_trip = Collection.objects.create(user=self.owner, name='Other', type='trip')
        self.hut.collections.add(other_trip)
        elsewhere = self.photo(self.owner, self.visit([self.owner], june(2), collection=other_trip), 'other.png')
        earlier = self.photo(self.owner, self.visit([self.owner], utc(2026, 5, 1)), 'earlier.png')
        return elsewhere, earlier

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_a_published_story_shows_this_trips_visit_photos(self):
        own = self.photo(self.owner, self.hut, 'hut.png')
        # This trip's visits, whoever went: one marked from it, one with no trip on its dates.
        editors_visit = self.visit([self.editor], june(2), collection=self.trip)
        editors = self.photo(self.editor, editors_visit, 'editor.png')
        owners = self.photo(self.owner, self.visit([self.owner], june(3)), 'owner.png')
        elsewhere, earlier = self.photos_outside_the_trip()
        self.publish('public')
        link = CollectionGuestLink.objects.create(collection=self.trip, role='viewer', label='Family')

        def file_name(photo):
            return photo.image.name.split('/', 1)[1]

        # A public reader, and a member previewing the story, who sees every visit in the plan.
        for reader, params in ((None, {}), (self.viewer, {'as': 'story'})):
            with self.subTest(reader=getattr(reader, 'username', 'public')):
                if reader is None:
                    self.as_anonymous()
                else:
                    self.as_user(reader)
                story = self.client.get(f'/api/collections/{self.trip.id}/', params)
                self.assertEqual(story.status_code, 200, story.content)
                [hut] = story.json()['locations']
                self.assertEqual(
                    [(image['id'], (image['visit'] or {}).get('id')) for image in hut['images']],
                    [(str(own.id), None), (str(editors.id), str(editors_visit.id)), (str(owners.id), str(owners.object_id))],
                )
                for hidden in (elsewhere, earlier):
                    self.assertNotIn(file_name(hidden), str(story.json()))

        # Its readers load the photos it shows, and not the others; so does a guest link.
        for headers in ({}, {'HTTP_X_GUEST_TOKEN': link.token}):
            with self.subTest(guest=bool(headers)):
                self.as_anonymous()
                for photo, status in ((editors, 200), (owners, 200), (elsewhere, 403), (earlier, 403)):
                    self.assertEqual(self.client.get(f'/media/{photo.image.name}', **headers).status_code, status)

    @override_settings(ALLOW_PUBLIC_ACCESS=True)
    def test_the_story_pdf_picks_the_same_photos_as_the_web_story(self):
        from adventures.services.exports.pdf.data import apply_story_groups, get_collection_for_pdf
        from adventures.services.exports.pdf.media import MediaCache

        # The hut is private and the trip shares no place details: its photos are in the story anyway.
        self.photos_outside_the_trip()
        trips = self.photo(self.editor, self.visit([self.editor], june(2), collection=self.trip), 'editor.png')
        self.publish('public')
        self.as_anonymous()
        [web] = self.client.get(f'/api/collections/{self.trip.id}/').json()['locations']
        self.assertEqual([image['id'] for image in web['images']], [str(trips.id)])

        collection = get_collection_for_pdf(self.trip.id)
        apply_story_groups(collection)
        [hut] = collection.locations.all()
        self.assertEqual([str(photo.pk) for photo in hut.images.all()], [str(trips.id)])
        # With no photo of its own, the place's picture is the trip's visit photo.
        self.assertEqual(MediaCache()._stored_image(hut), trips)

        # Its own photo comes first, and is the picture, in both.
        own = self.photo(self.owner, self.hut, 'hut.png')
        [web] = self.client.get(f'/api/collections/{self.trip.id}/').json()['locations']
        collection = get_collection_for_pdf(self.trip.id)
        apply_story_groups(collection)
        [hut] = collection.locations.all()
        self.assertEqual([str(photo.pk) for photo in hut.images.all()], [image['id'] for image in web['images']])
        self.assertEqual(MediaCache()._stored_image(hut), own)

        # A stay's photos are in the story too, place details or not, on the web and in the PDF.
        inn = Lodging.objects.create(
            user=self.owner, name='Inn', collection=self.trip,
            check_in=june(1, 15), check_out=june(2, 11), timezone='UTC',
        )
        inns = self.photo(self.owner, inn, 'inn.png')
        [web_inn] = self.client.get(f'/api/collections/{self.trip.id}/').json()['lodging']
        self.assertEqual([image['id'] for image in web_inn['images']], [str(inns.id)])
        collection = get_collection_for_pdf(self.trip.id)
        apply_story_groups(collection)
        [pdf_inn] = collection.lodging_set.all()
        self.assertIsNotNone(MediaCache().thumbnail(pdf_inn))

    def test_location_gallery_includes_visit_photos_with_visit_ref(self):
        own = self.photo(self.owner, self.hut, 'hut.png')
        visit = self.visit([self.owner], june(2, 9))
        taken = self.photo(self.owner, visit, 'summit.png')
        self.as_user(self.owner)

        place = self.gallery()
        by_id = {image['id']: image for image in place['images']}
        self.assertEqual(set(by_id), {str(own.id), str(taken.id)})
        self.assertIsNone(by_id[str(own.id)]['visit'])
        [shown_visit] = place['visits']
        self.assertEqual(
            by_id[str(taken.id)]['visit'],
            {
                'id': str(visit.id), 'start_date': shown_visit['start_date'], 'end_date': shown_visit['end_date'],
                'timezone': None,
            },
        )
        # The visit itself lists its photo as well.
        self.assertEqual([image['id'] for image in shown_visit['images']], [str(taken.id)])

        # More visits and photos cost no more queries.
        with CaptureQueriesContext(connection) as few:
            self.gallery()
        for day in (1, 3):
            more = self.visit([self.owner], june(day))
            self.photo(self.owner, more, 'a.png')
            self.photo(self.owner, more, 'b.png')
        with CaptureQueriesContext(connection) as many:
            place = self.gallery()
        self.assertEqual(len(place['images']), 6)
        self.assertEqual(len(many), len(few))

    def test_public_reader_sees_only_owner_visit_photos(self):
        Location.objects.filter(pk=self.hut.pk).update(is_public=True)
        owners = self.visit([self.owner], utc(2026, 5, 1))
        editors = self.visit([self.editor], june(2), collection=self.trip)
        owner_photo = self.photo(self.owner, owners, 'owner.png')
        editor_photo = self.photo(self.editor, editors, 'editor.png')

        for reader in (None, self.stranger):
            with self.subTest(reader=getattr(reader, 'username', 'anonymous')):
                if reader is None:
                    self.as_anonymous()
                else:
                    self.as_user(reader)
                ids = {image['id'] for image in self.gallery()['images']}
                self.assertIn(str(owner_photo.id), ids)
                self.assertNotIn(str(editor_photo.id), ids)

        # A member of the trip sees the editor's photo too.
        self.as_user(self.viewer)
        ids = {image['id'] for image in self.gallery()['images']}
        self.assertEqual(ids, {str(owner_photo.id), str(editor_photo.id)})

    def test_an_owners_backup_leaves_out_a_co_travelers_immich_photos(self):
        # Only the person whose Immich holds a photo can show it; restored under the owner it would be a
        # link under the wrong name. Files are kept, whoever added them.
        visit = self.visit([self.owner, self.editor], june(1))
        ContentImage.objects.bulk_create([
            ContentImage(user=self.editor, content_object=visit, immich_id='editors-asset'),
            ContentImage(user=self.owner, content_object=visit, immich_id='owners-asset'),
        ])
        self.photo(self.editor, visit, 'editor.png')
        self.as_user(self.owner)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            data = json.loads(archive.read('data.json'))
        [hut] = [place for place in data['locations'] if place['name'] == 'Hut']
        images = hut['visits'][0]['images']
        self.assertEqual(sorted(image.get('immich_id') or '' for image in images), ['', 'owners-asset'])

    def test_backup_roundtrip_keeps_visit_photos(self):
        visit = self.visit([self.owner], june(1))
        self.photo(self.owner, visit, 'summit.png')
        self.as_user(self.owner)
        response = self.client.get('/api/backup/export/')
        self.assertEqual(response.status_code, 200)
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            data = json.loads(archive.read('data.json'))
        [hut] = [place for place in data['locations'] if place['name'] == 'Hut']
        self.assertEqual(len(hut['visits'][0]['images']), 1)

        Location.objects.filter(user=self.owner).delete()
        upload = SimpleUploadedFile('backup.zip', response.content, content_type='application/zip')
        restored = self.client.post('/api/backup/import/', {'file': upload, 'confirm': 'yes'}, format='multipart')
        self.assertEqual(restored.status_code, 200, restored.content)

        place = Location.objects.get(user=self.owner, name='Hut')
        [visit] = place.visits.all()
        self.assertEqual(visit.images.count(), 1)
        self.assertEqual([image['visit']['id'] for image in self.gallery(place)['images']], [str(visit.id)])

