from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from PIL import Image as PILImage
import io

from adventures.models import Collection, Location
from adventures.services.exports.share_image import (
    ASPECTS,
    build_collection_share_image,
    build_location_share_image,
    valid_aspect,
)

User = get_user_model()


class ShareImageServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='shareuser',
            email='shareuser@example.com',
            password='testpass123',
        )
        self.other = User.objects.create_user(
            username='otheruser',
            email='otheruser@example.com',
            password='testpass123',
        )

    def _png_size(self, png_bytes: bytes) -> tuple[int, int]:
        img = PILImage.open(io.BytesIO(png_bytes))
        return img.size

    def test_valid_aspect(self):
        self.assertTrue(valid_aspect('square'))
        self.assertTrue(valid_aspect('story'))
        self.assertTrue(valid_aspect('landscape'))
        self.assertFalse(valid_aspect('wide'))

    def test_build_collection_share_image_all_aspects(self):
        start = date.today() + timedelta(days=10)
        end = start + timedelta(days=3)
        collection = Collection.objects.create(
            user=self.user,
            name='Coastal Road Trip',
            start_date=start,
            end_date=end,
            is_public=True,
        )
        location = Location.objects.create(
            user=self.user,
            name='Beach Stop',
            location='Pacific Coast',
            is_public=True,
        )
        collection.locations.add(location)

        for aspect, (width, height) in ASPECTS.items():
            png = build_collection_share_image(
                collection, aspect, f'http://example.com/collections/{collection.id}'
            )
            self.assertTrue(png.startswith(b'\x89PNG'))
            self.assertEqual(self._png_size(png), (width, height))

    def test_build_location_share_image_all_aspects(self):
        location = Location.objects.create(
            user=self.user,
            name='Summit View',
            location='Rocky Mountains',
            rating=4.5,
            tags=['hiking', 'scenic'],
            is_public=True,
        )

        for aspect, (width, height) in ASPECTS.items():
            png = build_location_share_image(
                location, aspect, f'http://example.com/locations/{location.id}'
            )
            self.assertTrue(png.startswith(b'\x89PNG'))
            self.assertEqual(self._png_size(png), (width, height))

    def test_collection_share_image_without_hero_image(self):
        collection = Collection.objects.create(
            user=self.user,
            name='No Photo Trip',
            is_public=True,
        )
        png = build_collection_share_image(
            collection, 'square', f'http://example.com/collections/{collection.id}'
        )
        self.assertTrue(png.startswith(b'\x89PNG'))
        self.assertEqual(self._png_size(png), ASPECTS['square'])


class ExportAccessTests(TestCase):
    """Share images and the PDF are open to whoever may read the collection or location."""

    def setUp(self):
        self.owner, self.member = (
            User.objects.create_user(username=name, email=f'{name}@example.com', password='testpass123')
            for name in ('exportowner', 'exportmember')
        )
        self.collections = {
            public: Collection.objects.create(user=self.owner, name='Trip', is_public=public) for public in (True, False)
        }
        self.locations = {
            public: Location.objects.create(user=self.owner, name='Place', is_public=public) for public in (True, False)
        }
        self.collections[False].shared_with.add(self.member)

    def get(self, url, user=None):
        self.client.logout()
        if user:
            self.client.force_login(user)
        return self.client.get(url)

    def check(self, url_for, content_type, *, members=True):
        private = url_for(False)
        for url, user in [(url_for(True), None), (private, self.owner)] + ([(private, self.member)] if members else []):
            with self.subTest(url=url, user=user):
                response = self.get(url, user)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response['Content-Type'], content_type)
        self.assertIn(self.get(private).status_code, (403, 404))

    def test_collection_share_image(self):
        self.check(lambda public: f'/api/collections/{self.collections[public].id}/share-image/square/', 'image/png')

    def test_location_share_image(self):
        self.check(
            lambda public: f'/api/locations/{self.locations[public].id}/share-image/story/', 'image/png', members=False,
        )

    def test_collection_pdf(self):
        self.check(lambda public: f'/api/collections/{self.collections[public].id}/pdf/', 'application/pdf')

    def test_an_unknown_aspect_is_404_and_download_sets_the_disposition(self):
        base = f'/api/collections/{self.collections[True].id}/share-image'
        self.assertEqual(self.get(f'{base}/wide/').status_code, 404)
        self.assertIn('attachment', self.get(f'{base}/square/?download=1')['Content-Disposition'])
