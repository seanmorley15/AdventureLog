"""Storing uploaded photos: how big they may be, and what is kept of their metadata."""

from io import BytesIO

from django.core.files.base import ContentFile
from django.db.models.fields.files import ImageFieldFile
from django_resized import ResizedImageField
from django_resized.forms import ResizedImageFieldFile, normalize_rotation
from PIL import Image
from PIL.ExifTags import IFD

from .errors import ServiceError

# A few kilobytes can hold a picture that takes gigabytes to open, so the size in the file's header is
# checked first. High enough for the 108 megapixel photos (12000 x 9000) some phones take.
MAX_PHOTO_PIXELS = 110_000_000


class PhotoTooLarge(ServiceError):
    code = 'image_too_large'


def open_photo(file):
    """Open a picture without reading its pixels, refusing one that is too big to."""
    try:
        image = Image.open(file)
        if image.width * image.height <= MAX_PHOTO_PIXELS:
            return image
    except Image.DecompressionBombError:
        pass  # above Pillow's own, higher limit
    raise PhotoTooLarge(f'This image has too many pixels. The limit is {MAX_PHOTO_PIXELS // 1_000_000} megapixels.')


def exif_without_location(raw):
    """EXIF bytes without the GPS part, or none at all when they cannot be read."""
    if not raw:
        return b''
    try:
        exif = Image.Exif()
        exif.load(raw)
        if IFD.GPSInfo in exif:
            del exif[IFD.GPSInfo]
        return exif.tobytes()
    except Exception:
        return b''


class PhotoFieldFile(ResizedImageFieldFile):
    """
    Saves the photo upright and made to fit, like ``ResizedImageField``, but a picture that is too big is refused, and
    the stored file does not say where it was taken. Readers of a photo get the file as it is, while its
    location (``ContentImage.coordinates``) is shown only to those who may see it. XMP can hold the
    location too, so only EXIF and the colour profile are kept.
    """

    def save(self, name, content, save=True):
        content.file.seek(0)
        image = open_photo(content.file)
        exif, profile = image.info.get('exif'), image.info.get('icc_profile')
        # Every full-size copy of a big photo takes hundreds of megabytes: a large JPEG is read at a half,
        # quarter or eighth of its size, and an opaque picture gets no transparency channel.
        image.draft('RGB', (2 * max(self.field.size),) * 2)
        image = normalize_rotation(image)
        mode = 'RGBA' if image.has_transparency_data else 'RGB'
        if image.mode != mode:
            image = image.convert(mode)
        image.thumbnail(self.field.size, Image.Resampling.LANCZOS)
        stored = BytesIO()
        image.save(
            stored, format='WEBP', quality=self.field.quality,
            exif=exif_without_location(exif), icc_profile=profile, xmp=b'',
        )
        ImageFieldFile.save(self, self.get_name(name, 'WEBP'), ContentFile(stored.getvalue()), save)


class PhotoField(ResizedImageField):
    """A photo stored as WebP. Migrations see the ``ResizedImageField`` it is in the database."""

    attr_class = PhotoFieldFile

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('force_format', 'WEBP')
        kwargs.setdefault('quality', 75)
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, _, args, kwargs = super().deconstruct()
        return name, 'django_resized.forms.ResizedImageField', args, kwargs
