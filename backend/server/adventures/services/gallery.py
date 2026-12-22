"""
A location's gallery (decision Q27): its own photos, then the photos of some of its visits, oldest
visit first, each marked with its visit (``gallery_visit``). The API's ``images``, the web story and
the story PDF all pick their photos here, so they show the same ones.
"""


def gallery_photos(location, visit_ids=None):
    """
    ``location``'s own photos, then the photos of its visits in ``visit_ids`` (all of them for None),
    oldest visit first, each with ``gallery_visit`` set. Reads the loaded ``images``, ``visits`` and
    ``visits__images``.
    """
    photos = list(location.images.all())
    visits = [visit for visit in location.visits.all() if visit_ids is None or visit.pk in visit_ids]
    visits.sort(key=lambda visit: (visit.start_date is None, visit.start_date or visit.created_at))
    for visit in visits:
        for photo in visit.images.all():
            photo.gallery_visit = visit
            photos.append(photo)
    return photos


def story_visit_ids(collection):
    """
    The ids of the visits whose photos ``collection``'s published story shows: the trip's own, whoever
    went (``travelers.trip_visits_q``), not its places' visits from other trips. One query.
    """
    from adventures.services.travelers import trip_visits

    return set(trip_visits(collection).values_list('pk', flat=True))
