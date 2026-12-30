"""Photos for the printed book, shrunk so a book of many places stays small."""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests
from PIL import Image as PILImage
from PIL import ImageOps
from reportlab.platypus import Image

logger = logging.getLogger(__name__)

THUMB_PX = 480
HERO_PX = 1600


@dataclass(frozen=True)
class Photo:
    data: bytes
    width: int
    height: int

    def flowable(self, width: float, max_height: Optional[float] = None) -> Image:
        """The photo ``width`` points wide, shorter if ``max_height`` would be exceeded."""
        height = width * self.height / self.width
        if max_height and height > max_height:
            height = max_height
            width = height * self.width / self.height
        return Image(io.BytesIO(self.data), width=width, height=height)


def _encode(image: PILImage.Image) -> Photo:
    image = image.convert('RGB')
    buffer = io.BytesIO()
    image.save(buffer, format='JPEG', quality=80, optimize=True)
    return Photo(buffer.getvalue(), image.width, image.height)


def printable(content_image) -> bool:
    """Whether a photo can go in the book: an uploaded file, or one linked from Immich."""
    return bool(content_image.image or content_image.immich_id)


IMMICH_ATTEMPTS = 40  # one book asks Immich this many times at most; later linked photos are left out


class MediaCache:
    """Loads and shrinks the photos of one book. With ``enabled`` off every lookup answers None."""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._cache: Dict[Any, Optional[Photo]] = {}
        # Owner id -> their Immich integration; None when they have none or it did not answer (not asked again).
        self._immich: Dict[Any, Any] = {}
        self._attempts = 0
        # The credits of the photos given out, once each.
        self.credits: Dict[str, Dict[str, str]] = {}

    @staticmethod
    def _candidates(obj):
        """
        The images of a record that can be printed, uploaded files before Immich-linked ones (those
        cost a request), the primary first within each. A story's place also holds its visits'
        photos (``gallery``), which are never its primary.
        """
        images = [i for i in obj.images.all() if printable(i)]
        images.sort(key=lambda i: (not i.image, not (i.is_primary and getattr(i, 'gallery_visit', None) is None)))
        return images

    def _open(self, content_image):
        """
        The photo's bytes: its file, else the preview its owner's Immich server serves (the web
        shows that size too). None when a linked photo cannot be fetched: the book goes without it.
        """
        if content_image.image:
            return content_image.image.open('rb')
        from adventures.services.images.metadata import fetch_immich_preview
        from integrations.facade import immich_integration_for

        uid = content_image.user_id
        if uid not in self._immich:
            self._immich[uid] = immich_integration_for(uid)
        if self._immich[uid] is None or self._attempts >= IMMICH_ATTEMPTS:
            return None
        self._attempts += 1
        try:
            data = fetch_immich_preview(self._immich[uid], content_image.immich_id)
        except (requests.ConnectionError, requests.Timeout):
            self._immich[uid] = None
            return None
        return io.BytesIO(data) if data else None

    def _load(self, content_image, key: Any, size: int, crop: Optional[tuple[float, float]] = None) -> Optional[Photo]:
        if key in self._cache:
            return self._cache[key]
        photo = self._read(content_image, size, crop)
        if photo and content_image.credit:
            self.credits[content_image.credit['page_url']] = content_image.credit
        self._cache[key] = photo
        return photo

    def _read(self, content_image, size: int, crop: Optional[tuple[float, float]]) -> Optional[Photo]:
        try:
            fh = self._open(content_image)
            if fh is not None:
                with fh, PILImage.open(fh) as source:
                    source = ImageOps.exif_transpose(source)
                    if crop:
                        # Fill a box of this width:height ratio, cutting the overflow off the edges.
                        box_w = size
                        box_h = max(int(size * crop[1] / crop[0]), 1)
                        fitted = ImageOps.fit(source.convert('RGB'), (box_w, box_h), PILImage.LANCZOS)
                        photo = _encode(fitted)
                        fitted.close()
                        return photo
                    source.thumbnail((size, size), PILImage.LANCZOS)
                    return _encode(source)
        except Exception:  # noqa: BLE001 - a missing or broken file just means no photo
            logger.warning('Could not read image %s for the PDF', getattr(content_image, 'pk', '?'), exc_info=True)
        return None

    def thumbnail(self, obj) -> Optional[Photo]:
        """A small photo of a place or stay, or None."""
        if not self.enabled:
            return None
        for image in self._candidates(obj):
            photo = self.photo(image)
            if photo:
                return photo
        return None

    def photo(self, content_image) -> Optional[Photo]:
        """A small copy of one photo, or None."""
        if not self.enabled:
            return None
        return self._load(content_image, ('thumb', content_image.pk), THUMB_PX)

    def cover(self, collection, width: float, height: float) -> Optional[Photo]:
        """The cover photo cropped to ``width`` x ``height`` (points), or None."""
        if not self.enabled:
            return None
        image = collection.primary_image
        if not image or not printable(image):
            return None
        return self._load(image, ('cover', image.pk, round(width), round(height)), HERO_PX, crop=(width, height))
