from django.db import migrations, models


def fill_anchor_labels(apps, schema_editor):
    """Name the stop each existing comment is anchored to, while the stop still exists."""
    Comment = apps.get_model('adventures', 'CollectionComment')
    for comment in Comment.objects.filter(placement__isnull=False).select_related('placement', 'placement__content_type'):
        # Historical content types have no model_class().
        ct = comment.placement.content_type
        try:
            model = apps.get_model(ct.app_label, ct.model)
        except LookupError:
            continue
        target = model.objects.filter(pk=comment.placement.object_id).first()
        name = str(getattr(target, 'name', '') or '')[:200]
        if name:
            Comment.objects.filter(pk=comment.pk).update(anchor_label=name)


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0108_notification_kinds'),
    ]

    operations = [
        migrations.AddField(
            model_name='collectioncomment',
            name='anchor_label',
            field=models.CharField(blank=True, default='', max_length=200),
        ),
        migrations.RunPython(fill_anchor_labels, migrations.RunPython.noop),
    ]
