"""
Which visits a person sees, and which they may change.

A visit to a place you reach (you own it, or own or belong to a collection holding it) is shown to
you when:

- you travelled on it,
- it belongs to a trip you own or belong to: that trip's itinerary logged it, or it is one of the
  trip's ``trip_visits`` (a visit to one of its places that started on its dates and no other
  collection's itinerary logged), or
- you own the place (the owner sees every visit to it).

Every other visit is left out entirely, never redacted: it is not listed, a direct read is a 404,
and its notes, photos, files and activities stay out of reach. A guest link counts its own
collection as its trip. Public pages are not affected: a public place shows its visits to everyone
who can read it, as before.

An editor who is not the place owner may change a visit (dates, notes, travelers, photos, files,
activities) only when they can see at least one of its travelers (``can_change_visit``); otherwise
it is a 403 ``visit_not_editable``.
"""
from django.db.models import DateTimeField, Exists, ExpressionWrapper, OuterRef, Q
from django.db.models.functions import TruncDate

from adventures.services.travelers import TravelerError


def _account(requester):
    user = getattr(requester, 'user', requester)
    return user if user is not None and getattr(user, 'is_authenticated', False) else None


def _trips(requester):
    """The collections ``requester`` (a user or a request, which may carry a guest link) owns or belongs to."""
    from adventures.access.audience import member_collections_q
    from adventures.models import Collection

    return Collection.objects.filter(member_collections_q(requester)).values('pk')


def reachable_q(requester):
    """``Q`` over visits to places ``requester`` owns or reaches through a collection. Subqueries, so no DISTINCT."""
    from adventures.models import Location

    holding = Location.collections.through.objects.filter(
        collection__in=_trips(requester)
    ).values('location_id')
    user = _account(requester)
    q = Q(location_id__in=holding)
    if user is not None:
        q |= Q(location__user=user)
    return q


def visible_visits_q(requester):
    """
    ``Q`` over visits ``requester`` may see, wherever the place is (combine it with ``reachable_q``):
    their own travel, visits of their trips, and every visit to a place they own. Subqueries only.
    """
    from adventures.models import Collection, CollectionItineraryItem, Visit

    trips = _trips(requester)
    logged_by_trip = CollectionItineraryItem.objects.filter(
        collection__in=trips, logged_visit__isnull=False
    ).values('logged_visit_id')
    # A visit another collection's itinerary logged is that trip's, not one found by date.
    logged_elsewhere = CollectionItineraryItem.objects.filter(logged_visit=OuterRef(OuterRef('pk'))).exclude(
        collection=OuterRef('pk')
    )
    # The visit's start date, as ``trip_visits`` reads it (``start_date__date``).
    started_on = TruncDate(ExpressionWrapper(OuterRef('start_date'), output_field=DateTimeField()))
    on_trip_dates = Collection.objects.filter(
        pk__in=trips,
        locations=OuterRef('location_id'),
        start_date__isnull=False,
        end_date__isnull=False,
        start_date__lte=started_on,
        end_date__gte=started_on,
    ).filter(~Exists(logged_elsewhere))
    q = Q(pk__in=logged_by_trip) | Exists(on_trip_dates)
    user = _account(requester)
    if user is not None:
        user_field = Visit.travelers.field.m2m_reverse_name()
        travelled = Visit.travelers.through.objects.filter(**{user_field: user.pk}).values('visit_id')
        q |= Q(location__user=user) | Q(pk__in=travelled)
    return q


def readable_visits_q(requester):
    """Visits ``requester`` reads through ``/api/visits/`` and the media and activity endpoints."""
    return reachable_q(requester) & visible_visits_q(requester)


def visit_visible(requester, visit):
    """Whether ``requester`` may see this visit (``visible_visits_q``). The owner and travelers cost no query."""
    from adventures.models import Visit

    user = _account(requester)
    if user is not None:
        if user.pk == visit.location.user_id or any(t.pk == user.pk for t in visit.travelers.all()):
            return True
    return Visit.objects.filter(visible_visits_q(requester), pk=visit.pk).exists()


def visible_visit_ids(requester, location_ids):
    """The ids of the visits to ``location_ids`` that ``requester`` may see, in one query."""
    from adventures.models import Visit

    return set(
        Visit.objects.filter(visible_visits_q(requester), location_id__in=list(location_ids))
        .values_list('pk', flat=True)
    )


def can_change_visit(requester, visit):
    """
    Whether ``requester`` may change the visit: the place owner always; anyone else only when at
    least one of its travelers is someone they can see (themself, the place owner, or the owner or a
    member of a collection holding the place that they own or belong to; a guest link's collection
    for a guest link).
    """
    from adventures.models import Collection

    user = _account(requester)
    if user is not None and user.pk == visit.location.user_id:
        return True
    people = {t.pk for t in visit.travelers.all()}
    if user is not None and user.pk in people:
        return True
    seen = {visit.location.user_id}
    for collection in Collection.objects.filter(pk__in=_trips(requester), locations=visit.location_id).prefetch_related(
        'shared_with'
    ):
        seen.add(collection.user_id)
        seen.update(m.pk for m in collection.shared_with.all())
    return bool(people & seen)


def ensure_can_change_visit(requester, visit):
    """``can_change_visit``, or a 403 ``visit_not_editable``."""
    if not can_change_visit(requester, visit):
        raise TravelerError(
            'You cannot change a visit none of whose travelers you share a trip with.',
            code='visit_not_editable', status=403,
        )
