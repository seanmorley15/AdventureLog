"""
Questions World Travel asks the apps above it, which it cannot import.

``explaining_visits`` is sent before a region or city is unmarked, with ``user_id`` and one of
``region_id`` or ``city_id``. Each receiver returns a list of ``{"location", "date", "url"}`` for
the visits that make it visited for that person (Q22). Any visit refuses the unmark.
"""

from django.dispatch import Signal

explaining_visits = Signal()


def visits_explaining(user_id, region_id=None, city_id=None):
    """Everything the receivers of ``explaining_visits`` return, as one list."""
    found = []
    for _receiver, visits in explaining_visits.send(
        sender=None, user_id=user_id, region_id=region_id, city_id=city_id
    ):
        found.extend(visits or [])
    return found
