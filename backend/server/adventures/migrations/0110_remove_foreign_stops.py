"""
A stop could place a record of another trip, which kept that record open to someone who had left the
other trip. The API refuses that now. This removes the stops that already do it: the record is not in
the stop's trip, and its owner is neither the trip's owner nor a member. The records stay.
"""

from django.db import migrations
from django.db.models import Exists, OuterRef


def remove_foreign_stops(apps, schema_editor):
    Collection = apps.get_model('adventures', 'Collection')
    ContentType = apps.get_model('contenttypes', 'ContentType')
    Item = apps.get_model('adventures', 'CollectionItineraryItem')
    Location = apps.get_model('adventures', 'Location')
    Members = Collection.shared_with.through
    member_user = Collection.shared_with.field.m2m_reverse_name()

    for name in ('location', 'visit', 'lodging', 'transportation', 'note', 'checklist'):
        content_type = ContentType.objects.filter(app_label='adventures', model=name).first()
        if content_type is None:
            continue
        # Per kind: the record's owner, and whether it is in the stop's trip.
        place = {'location': '', 'visit': 'location__'}.get(name)
        records = apps.get_model('adventures', name).objects.filter(pk=OuterRef('object_id'))
        if place is None:
            foreign = records.exclude(collection_id=OuterRef('collection_id'), collection__isnull=False)
        else:
            linked = Location.collections.through.objects.filter(
                location_id=OuterRef(f'{place}pk'), collection_id=OuterRef(OuterRef('collection_id')),
            )
            foreign = records.filter(~Exists(linked))
        owner = f'{place or ""}user'
        is_member = Members.objects.filter(
            collection_id=OuterRef(OuterRef('collection_id')), **{member_user: OuterRef(owner)},
        )
        foreign = foreign.exclude(**{owner: OuterRef('collection__user')}).filter(~Exists(is_member))
        stops = Item.objects.filter(Exists(foreign), content_type_id=content_type.pk)
        Item.objects.filter(pk__in=list(stops.values_list('pk', flat=True))).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0109_comment_anchor_label'),
        ('contenttypes', '0002_remove_content_type_name'),
    ]

    operations = [
        migrations.RunPython(remove_foreign_stops, migrations.RunPython.noop),
    ]
