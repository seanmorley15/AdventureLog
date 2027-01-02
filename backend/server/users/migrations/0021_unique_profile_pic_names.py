import django_resized.forms
from django.db import migrations

import users.models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0020_map_style_without_choices'),
    ]

    operations = [
        migrations.AlterField(
            model_name='customuser',
            name='profile_pic',
            field=django_resized.forms.ResizedImageField(blank=True, crop=None, force_format='WEBP', keep_meta=True, null=True, quality=75, scale=None, size=[1920, 1080], upload_to=users.models.profile_pic_path),
        ),
    ]
