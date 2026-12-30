"""
Fill in the author and license of photos from Wikimedia Commons that were saved without them.

Usage:
    python manage.py backfill_image_credits
    python manage.py backfill_image_credits --dry-run
"""

from itertools import batched

from django.core.management.base import BaseCommand

from adventures.models import ContentImage
from adventures.services.places.photos import credits_are_available, photo_credits

# As many as Commons answers at once.
BATCH = 50


class Command(BaseCommand):
    help = 'Fill in the author and license of saved photos from Wikimedia Commons'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Look them up without saving them')

    def handle(self, *args, dry_run, **options):
        images = ContentImage.objects.filter(credit__isnull=True, source_url__contains='.wikimedia.org/')
        filled = unknown = 0
        for batch in batched(images.values_list('pk', 'source_url').order_by('source_url').iterator(), BATCH):
            credits = photo_credits(url for _, url in batch)
            if not credits_are_available():
                self.stderr.write('Wikimedia Commons could not be reached. Run this again later for the rest.')
                break
            for pk, url in batch:
                if not credits.get(url):
                    unknown += 1
                    continue
                filled += 1
                if not dry_run:
                    ContentImage.objects.filter(pk=pk).update(credit=credits[url])
        self.stdout.write(f'{"Would fill in" if dry_run else "Filled in"} {filled}. No credit found for {unknown}.')
