"""
A location's rating as shown (decision Q25): the average of the ratings of its visits the reader may
see (``visit_access.shown_visits_q``), else the location's own rating. The API, exports and share
cards all show this one number.
"""


def summarize(location, ratings):
    """``{average, count, source}`` from the visit ratings the reader may see."""
    if ratings:
        return {'average': round(sum(ratings) / len(ratings), 1), 'count': len(ratings), 'source': 'visits'}
    if location.rating is not None:
        return {'average': location.rating, 'count': 0, 'source': 'location'}
    return {'average': None, 'count': 0, 'source': None}


def rating_summary(requester, location):
    """
    ``summarize`` for one location. ``requester`` is a request, a user, or None for a public
    reader; the location owner sees every visit. (Lists batch this: ``serializers.activity``.)
    """
    from adventures.models import Visit
    from adventures.services import visit_access
    from adventures.services.travelers import account_of

    rated = Visit.objects.filter(location_id=location.pk, rating__isnull=False)
    user = account_of(requester)
    if user is None or user.pk != location.user_id:
        rated = rated.filter(visit_access.shown_visits_q(requester))
    return summarize(location, list(rated.values_list('rating', flat=True)))
