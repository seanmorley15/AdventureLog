from django.db import migrations, models
import django.db.models.deletion


def backfill(apps, schema_editor):
    """A visit an itinerary logged belongs to that trip; when several did, the earliest link wins."""
    Item = apps.get_model('adventures', 'CollectionItineraryItem')
    Visit = apps.get_model('adventures', 'Visit')
    links = (
        Item.objects.filter(logged_visit__isnull=False)
        .order_by('created_at', 'id')
        .values_list('logged_visit_id', 'collection_id')
    )
    seen = set()
    for visit_id, collection_id in links.iterator():
        if visit_id in seen:
            continue
        seen.add(visit_id)
        Visit.objects.filter(pk=visit_id, collection__isnull=True).update(collection_id=collection_id)


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0099_notification_collection_invite'),
    ]

    operations = [
        migrations.AddField(
            model_name='visit',
            name='collection',
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name='visits', to='adventures.collection',
            ),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
