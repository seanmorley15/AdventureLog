"""
Run the one-time Q33 fix again (migration 0107 queues it once): collections that still hold a location
owned by someone who is neither their owner nor a member get their own copy of it. Safe to repeat.

Usage:
    python manage.py fix_former_member_locations
"""
from django.core.management.base import BaseCommand

from adventures.services.hand_over import fix_former_member_locations


class Command(BaseCommand):
    help = "Give collections their own copy of locations owned by people who are no longer members."

    def handle(self, *args, **options):
        copied = fix_former_member_locations()
        self.stdout.write(self.style.SUCCESS(f'Copied {copied} location(s).'))
