from django.db import migrations, models


def delete_existing_endurain_integrations(apps, schema_editor):
    """They hold password sign-ins, which can't become API keys. People connect again."""
    apps.get_model('integrations', 'EndurainIntegration').objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ('integrations', '0009_alter_endurainintegration_auth_method'),
    ]

    operations = [
        migrations.RunPython(
            delete_existing_endurain_integrations,
            migrations.RunPython.noop,
        ),
        migrations.RemoveField(model_name='endurainintegration', name='access_token'),
        migrations.RemoveField(model_name='endurainintegration', name='refresh_token'),
        migrations.RemoveField(model_name='endurainintegration', name='access_token_expires_at'),
        migrations.RemoveField(model_name='endurainintegration', name='refresh_token_expires_at'),
        migrations.RemoveField(model_name='endurainintegration', name='endurain_user_id'),
        migrations.RemoveField(model_name='endurainintegration', name='username'),
        migrations.RemoveField(model_name='endurainintegration', name='auth_method'),
        migrations.AddField(
            model_name='endurainintegration',
            name='api_key',
            field=models.CharField(default='', max_length=512),
            preserve_default=False,
        ),
    ]
