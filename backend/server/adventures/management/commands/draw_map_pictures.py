from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from adventures.models import Location, Lodging, Transportation
from adventures.services.map_pictures import MapSourceError, is_openfreemap, spot_of, store_map_picture

# So many failures in a row mean that the map server is down.
MOST_FAILURES = 5


class Command(BaseCommand):
    help = 'Draw the map pictures of everything without a photo now, instead of when each item is first looked at.'

    def handle(self, *args, **options):
        if not settings.MAP_PICTURES:
            raise CommandError('Map pictures are turned off (MAP_PICTURES).')
        if is_openfreemap():
            raise CommandError(
                'The free OpenFreeMap server does not allow drawing many maps at once. Set MAP_PICTURE_SOURCE_URL '
                'to a map source of your own first, or let the maps be drawn as the items are looked at.'
            )
        drawn = failed = in_a_row = 0
        for model in (Location, Lodging, Transportation):
            for item in model.objects.filter(images__isnull=True).iterator():
                lat, lon = spot_of(item)
                if lat is None:
                    continue
                try:
                    drawn += store_map_picture(lat, lon)
                    in_a_row = 0
                except MapSourceError as exc:
                    failed += 1
                    in_a_row += 1
                    self.stderr.write(f'{model.__name__} {item.pk}: {exc}')
                    if in_a_row == MOST_FAILURES:
                        raise CommandError(f'Stopped after {drawn} maps. Run it again to go on from there.')
        self.stdout.write(self.style.SUCCESS(f'Drew {drawn} maps. Failed: {failed}.'))
