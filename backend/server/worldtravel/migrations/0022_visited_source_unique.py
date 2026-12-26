"""
Q6/Q31: record why a region or city is marked visited, and allow each mark once per person.

Every existing row becomes ``manual``: a mark made by hand and one a visit made could not be told
apart, so none is relabelled and none can be removed automatically. Rows marked twice (bulk_create
skipped the old ``save()`` check) are reduced to the oldest before the unique constraints go on.
"""

from django.conf import settings
from django.db import migrations, models
from django.db.models import Count, Min


def keep_the_oldest_mark(apps, schema_editor):
    for model_name, place in (('VisitedRegion', 'region_id'), ('VisitedCity', 'city_id')):
        model = apps.get_model('worldtravel', model_name)
        twice = (
            model.objects.values('user_id', place)
            .annotate(rows=Count('id'), keep=Min('id'))
            .filter(rows__gt=1)
        )
        for group in twice:
            model.objects.filter(user_id=group['user_id'], **{place: group[place]}).exclude(id=group['keep']).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('worldtravel', '0021_cityalias'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='visitedcity',
            name='source',
            field=models.CharField(choices=[('auto', 'auto'), ('manual', 'manual')], default='manual', max_length=10),
        ),
        migrations.AddField(
            model_name='visitedregion',
            name='source',
            field=models.CharField(choices=[('auto', 'auto'), ('manual', 'manual')], default='manual', max_length=10),
        ),
        migrations.RunPython(keep_the_oldest_mark, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name='visitedcity',
            constraint=models.UniqueConstraint(fields=('user', 'city'), name='unique_visited_city'),
        ),
        migrations.AddConstraint(
            model_name='visitedregion',
            constraint=models.UniqueConstraint(fields=('user', 'region'), name='unique_visited_region'),
        ),
    ]
