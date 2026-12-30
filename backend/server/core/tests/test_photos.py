"""Stored photos: no location inside the file, and nothing too big to open."""

import io
import tempfile
from unittest import mock

from django.core.files.base import ContentFile
from django.test import SimpleTestCase, override_settings
from PIL import Image
from PIL.ExifTags import IFD, Base

from adventures.models import ContentImage
from core import photos
from users.models import CustomUser

XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><exif:GPSLatitude>45,55.2N</exif:GPSLatitude></x:xmpmeta>'


def photo(size=(60, 40), format='JPEG', **info):
    exif = Image.Exif()
    exif[Base.Make] = 'Camera'
    exif.get_ifd(IFD.Exif)[Base.DateTimeOriginal] = '2026:06:12 10:00:00'
    exif[IFD.GPSInfo] = {1: 'N', 2: (45.0, 55.0, 12.0), 3: 'E', 4: (6.0, 52.0, 0.0)}
    out = io.BytesIO()
    Image.new('RGB', size, 'red').save(out, format=format, exif=exif, **info)
    return out.getvalue()


class StoredPhotoTests(SimpleTestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        settings = override_settings(MEDIA_ROOT=media.name)
        settings.enable()
        self.addCleanup(settings.disable)

    def stored(self, field_file, content, name='a.jpg'):
        field_file.save(name, ContentFile(content), save=False)
        with field_file.open() as file:
            return file.read()

    def test_the_stored_file_has_no_location_and_keeps_the_rest(self):
        for format in ('JPEG', 'PNG', 'WEBP'):
            for field_file in (ContentImage().image, CustomUser().profile_pic):
                with self.subTest(format=format, field=field_file.field.name):
                    content = self.stored(field_file, photo(format=format, **({} if format == 'PNG' else {'xmp': XMP})))
                    image = Image.open(io.BytesIO(content))
                    self.assertEqual((image.format, image.size), ('WEBP', (60, 40)))
                    exif = image.getexif()
                    self.assertEqual(exif.get_ifd(IFD.GPSInfo), {})
                    self.assertNotIn(b'GPS', content)
                    self.assertEqual(exif[Base.Make], 'Camera')
                    self.assertEqual(exif.get_ifd(IFD.Exif)[Base.DateTimeOriginal], '2026:06:12 10:00:00')

    def test_photos_are_turned_upright_made_to_fit_and_keep_transparency(self):
        def saved(image, format, **options):
            out = io.BytesIO()
            image.save(out, format=format, **options)
            return Image.open(io.BytesIO(self.stored(ContentImage().image, out.getvalue())))

        turned = Image.Exif()
        turned[Base.Orientation] = 6
        # Big enough to be read at half its size; the left half ends up on top.
        wide = Image.new('RGB', (9000, 8000), 'blue')
        wide.paste('red', (0, 0, 4500, 8000))
        upright = saved(wide, 'JPEG', exif=turned).convert('RGB')
        self.assertEqual(upright.size, (960, 1080))
        self.assertGreater(upright.getpixel((480, 100))[0], 200)
        self.assertGreater(upright.getpixel((480, 980))[2], 200)

        clear = saved(Image.new('RGBA', (50, 50), (255, 0, 0, 0)), 'PNG')
        self.assertEqual((clear.mode, clear.getpixel((5, 5))[3]), ('RGBA', 0))
        palette = saved(Image.new('P', (50, 50)), 'GIF', transparency=0)
        self.assertEqual(palette.convert('RGBA').getpixel((5, 5))[3], 0)
        for mode in ('1', 'L', 'LA', 'I;16'):
            self.assertEqual(saved(Image.new(mode, (50, 50)), 'PNG').size, (50, 50), mode)

    def test_a_photo_with_too_many_pixels_is_refused_before_it_is_decoded(self):
        with mock.patch.object(photos, 'MAX_PHOTO_PIXELS', 60 * 40 - 1), \
                mock.patch.object(Image.Image, 'convert', side_effect=AssertionError('decoded')):
            with self.assertRaises(photos.PhotoTooLarge):
                self.stored(ContentImage().image, photo())

    def test_a_large_phone_photo_is_within_the_limit(self):
        self.assertLessEqual(12000 * 9000, photos.MAX_PHOTO_PIXELS)
