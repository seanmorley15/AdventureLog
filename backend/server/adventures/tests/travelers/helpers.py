"""Shared fixtures for the traveler tests: a visit with its travelers, uploads, a throwaway media root."""
import shutil
import tempfile
from datetime import datetime, timezone as dt_timezone

from django.core.files.base import ContentFile
from django.test import override_settings

from adventures.models import ContentAttachment, ContentImage, Visit
from adventures.tests.base import AudienceTestBase
from adventures.tests.factories import PNG


def utc(year, month, day, hour=0):
    return datetime(year, month, day, hour, tzinfo=dt_timezone.utc)


def june(day, hour=10):
    """A moment in June 2026; ``self.trip`` runs June 1-3."""
    return utc(2026, 6, day, hour)


def usernames(people):
    """Sorted usernames of users, or of people as the API serializes them."""
    return sorted(p['username'] if isinstance(p, dict) else p.username for p in people)


class TravelerTestBase(AudienceTestBase):
    def visit(self, who, start='2026-06-01T00:00:00Z', location=None, **fields):
        """A visit at ``location`` (the hut by default) whose travelers are exactly ``who``."""
        visit = Visit.objects.create(location=location or self.hut, start_date=start, **fields)
        visit.travelers.set(who)
        return visit

    def names(self, visit):
        return usernames(visit.travelers.all())


class TempMedia:
    """Mix in before the test base: stored files go to a MEDIA_ROOT removed after each test."""

    def setUp(self):
        super().setUp()
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=root)
        override.enable()
        self.addCleanup(override.disable)

    def photo(self, user, target, name='photo.png'):
        return ContentImage.objects.create(user=user, image=ContentFile(PNG, name=name), content_object=target)

    def attachment(self, user, target, name='permit', content=b'permit 42'):
        return ContentAttachment.objects.create(
            user=user, file=ContentFile(content, name=f'{name}.txt'), name=name, content_object=target
        )
