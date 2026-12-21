"""
Q24: trips made before trips had a time zone were given 'UTC' as a placeholder, which really meant
no zone. Clear it, so 'UTC' is only ever a zone someone chose.

Trip zones came with 0078_itinerary_days_placements (commit 93d119bb, 2026-10-05 21:50:58 -0400,
first released in v0.14.0 on 2026-11-24). Every trip a server held when it applied 0078 got the
placeholder, so the cutoff is the moment this server applied 0078, as django_migrations records
it; a server with no such record uses the commit's time, 2026-10-06T01:50:58Z.
"""
from datetime import datetime, timezone as dt_timezone

import core.timezones
from django.db import migrations, models
from django.db.migrations.recorder import MigrationRecorder

ZONES_ADDED = '0078_itinerary_days_placements'
ZONES_COMMITTED = datetime(2026, 10, 6, 1, 50, 58, tzinfo=dt_timezone.utc)


def cutoff(connection):
    applied = (
        MigrationRecorder(connection).migration_qs
        .filter(app='adventures', name=ZONES_ADDED)
        .values_list('applied', flat=True)
        .first()
    )
    return applied or ZONES_COMMITTED


def clear_placeholder(apps, schema_editor):
    Collection = apps.get_model('adventures', 'Collection')
    db = schema_editor.connection.alias
    (
        Collection.objects.using(db)
        .filter(timezone='UTC', created_at__lt=cutoff(schema_editor.connection))
        .update(timezone=None)
    )


def restore_placeholder(apps, schema_editor):
    # Going back the column is NOT NULL again, so no zone becomes the old placeholder.
    Collection = apps.get_model('adventures', 'Collection')
    Collection.objects.using(schema_editor.connection.alias).filter(timezone__isnull=True).update(timezone='UTC')


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0102_activity_trail_set_null'),
    ]

    operations = [
        migrations.AlterField(
            model_name='collection',
            name='timezone',
            field=models.CharField(blank=True, default='UTC', max_length=50, null=True, validators=[core.timezones.validate_timezone]),
        ),
        migrations.RunPython(clear_placeholder, restore_placeholder),
    ]
