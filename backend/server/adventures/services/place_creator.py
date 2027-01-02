"""Who added a place to someone else's trip, and when they may still delete it themselves."""


def _creator_candidates(locations, user):
    """The ``locations`` ``user`` added to someone else's collection: the only ones they may delete without owning."""
    if user is None or not getattr(user, 'is_authenticated', False):
        return []
    return [loc for loc in locations if loc.created_by_id == user.pk and loc.user_id != user.pk]


def creator_deletable_ids(locations, user):
    """
    The pks of ``locations`` that ``user`` may delete as the person who added them (see
    ``creator_may_delete``), in a fixed number of queries however many there are. Each check
    only looks at the places that passed the ones before it, cheapest and likeliest to fail first,
    and stops as soon as none are left.
    """
    from django.contrib.contenttypes.models import ContentType
    from django.db.models import Count, Exists, OuterRef, Q

    from adventures.models import (
        Activity, Collection, CollectionMember, ContentAttachment, ContentImage, Location, Trail, Visit,
    )

    ids = {loc.pk for loc in _creator_candidates(locations, user)}
    if not ids:
        return set()

    # In exactly one collection, which they still edit (a member without a viewer role; owning
    # the collection is not adding to someone else's).
    viewer_role = CollectionMember.objects.filter(
        collection=OuterRef('pk'), user=user, role=CollectionMember.Role.VIEWER
    )
    editable = Collection.objects.filter(shared_with=user).exclude(user=user).exclude(Exists(viewer_role))
    ids = set(
        Location.objects.filter(pk__in=ids).annotate(held=Count('collections', distinct=True))
        .filter(held=1, collections__in=editable).values_list('pk', flat=True)
    )
    if not ids:
        return set()

    # Nobody else travelled there.
    through = Visit.travelers.through
    user_field = Visit.travelers.field.m2m_reverse_name()
    ids -= set(
        through.objects.filter(visit__location__in=ids).exclude(**{user_field: user.pk})
        .values_list('visit__location_id', flat=True)
    )
    if not ids:
        return set()

    # No trail at all: a trail may come from an integration only its owner can reach.
    ids -= set(Trail.objects.filter(location__in=ids).values_list('location_id', flat=True))
    if not ids:
        return set()

    # Nobody else added a photo or file to the place, or a photo, file or activity to its visits.
    location_type = ContentType.objects.get_for_model(Location)
    visit_type = ContentType.objects.get_for_model(Visit)
    activity_type = ContentType.objects.get_for_model(Activity)
    for model in (ContentImage, ContentAttachment):
        ids -= set(
            model.objects.filter(content_type=location_type, object_id__in=ids).exclude(user=user)
            .values_list('object_id', flat=True)
        )
        if not ids:
            return set()
    def others_on(model, content_type):
        return Exists(model.objects.filter(content_type=content_type, object_id=OuterRef('pk')).exclude(user=user))

    others_activity = Activity.objects.filter(visit=OuterRef('pk')).filter(
        ~Q(user=user) | others_on(ContentImage, activity_type)
    )
    ids -= set(
        Visit.objects.filter(location__in=ids)
        .filter(others_on(ContentImage, visit_type) | others_on(ContentAttachment, visit_type) | Exists(others_activity))
        .values_list('location_id', flat=True)
    )
    return ids


def creator_may_delete(location, user):
    """
    Whether ``user``, who added ``location`` to someone else's trip, may delete the place itself.

    Only while it is theirs alone in practice: they are still an editor of the one collection
    holding it, nobody else travelled to it, it has no trail at all (whoever added it), and nobody
    else added a photo or attachment to it, or a photo, attachment or activity to its visits.
    Then deleting it takes nothing from anyone and leaves the owner nothing stray. Someone who
    did not add it, or owns it, is answered without a query.
    """
    if not _creator_candidates([location], user):
        return False
    return location.pk in creator_deletable_ids([location], user)
