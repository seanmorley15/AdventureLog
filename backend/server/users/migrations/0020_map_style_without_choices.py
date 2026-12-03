from django.db import migrations, models


def replace_retired_map_style(apps, schema_editor):
    """USGS retired the Imagery + Topo service; keep those users on aerial imagery."""
    User = apps.get_model('users', 'CustomUser')
    User.objects.filter(map_style='usgs-imagery-topo').update(map_style='usgs-imagery')


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0019_customuser_email_trip_notifications'),
    ]

    operations = [
        migrations.AlterField(
            model_name='customuser',
            name='map_style',
            field=models.CharField(default='default', max_length=32),
        ),
        migrations.RunPython(replace_retired_map_style, migrations.RunPython.noop),
    ]
