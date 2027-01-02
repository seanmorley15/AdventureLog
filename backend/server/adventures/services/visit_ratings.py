"""
A location's rating as shown (decision Q25): the average of the ratings of its visits the reader may
see (``visit_access.shown_visits_q``), else the location's own rating. The API, sorting, stories,
exports and share cards all show this one number.
"""
from collections import defaultdict


def summarize(location, ratings):
    """``{average, count, source}`` from the visit ratings the reader may see."""
    if ratings:
        return {'average': round(sum(ratings) / len(ratings), 1), 'count': len(ratings), 'source': 'visits'}
    if location.rating is not None:
        return {'average': location.rating, 'count': 0, 'source': 'location'}
    return {'average': None, 'count': 0, 'source': None}


def rated_visits(requester):
    """The rated visits ``requester`` sees where they read a place; None is a public reader."""
    from adventures.models import Visit
    from adventures.services import visit_access

    return Visit.objects.filter(visit_access.shown_visits_q(requester), rating__isnull=False)


def shown_rating(requester):
    """An expression for a location query: the ``average`` of its summary as ``requester`` sees it, for sorting."""
    from django.db.models import Avg, F, OuterRef, Subquery
    from django.db.models.functions import Coalesce

    mean = (
        rated_visits(requester).filter(location_id=OuterRef('pk'))
        .values('location_id').annotate(mean=Avg('rating')).values('mean')
    )
    return Coalesce(Subquery(mean), F('rating'))


def rating_summaries(requester, locations):
    """``{pk: summarize(...)}`` for ``locations`` as ``requester`` sees them, in one query."""
    ratings = defaultdict(list)
    rows = rated_visits(requester).filter(location_id__in=[location.pk for location in locations])
    for location_id, rating in rows.values_list('location_id', 'rating'):
        ratings[location_id].append(rating)
    return {location.pk: summarize(location, ratings[location.pk]) for location in locations}


def rating_summary(requester, location):
    """``rating_summaries`` for one location (exports, share cards)."""
    return rating_summaries(requester, [location])[location.pk]
