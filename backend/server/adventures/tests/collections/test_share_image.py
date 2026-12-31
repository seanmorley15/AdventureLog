from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.test import TestCase
from PIL import Image as PILImage, ImageDraw
import io

from adventures.models import Collection, ContentImage, Location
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

    def test_a_photo_that_needs_a_credit_is_shown_with_it(self):
        location = Location.objects.create(user=self.user, name='Louvre')
        photo = PILImage.new('RGB', (40, 40), 'navy')
        file = io.BytesIO()
        photo.save(file, 'PNG')
        image = ContentImage.objects.create(
            user=self.user, content_object=location, image=ContentFile(file.getvalue(), 'louvre.png'),
        )
        self.addCleanup(image.image.delete, save=False)
        written = []
        draw = ImageDraw.ImageDraw.text
        with patch.object(ImageDraw.ImageDraw, 'text', autospec=True, side_effect=lambda self, at, text, **k: (
            written.append(text), draw(self, at, text, **k),
        )):
            build_location_share_image(location, 'square', 'https://example.com')
            self.assertFalse([text for text in written if 'Photo' in text])
            image.credit = {'author': 'Ana ' * 60, 'license': 'CC BY-SA 4.0', 'license_url': '', 'page_url': ''}
            image.save()
            build_location_share_image(Location.objects.get(pk=location.pk), 'square', 'https://example.com')
        [credit] = [text for text in written if 'Photo' in text]
        self.assertRegex(credit, r'^Photo: Ana .*\.\.\., CC BY-SA 4\.0, cropped$')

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
