def is_location_visited(location, user=None):
    """
    Check if a location has been visited by a person, based on its visits.

    A visit counts once its start day has begun in its own time zone and the person is one of its
    travelers (``services.visited.counts_for``). ``user=None`` means the
    location's owner. Reads the loaded ``visits`` (with ``travelers``).

    Returns:
        bool: True if the person has visited the location, False otherwise
    """
    from django.utils import timezone

    from adventures.services.visited import counts_for

    if user is None:
        user = location.user
    now = timezone.now()
    return any(counts_for(visit, user, now) for visit in location.visits.all())
