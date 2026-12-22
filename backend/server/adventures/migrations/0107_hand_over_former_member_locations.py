"""
Q33 (Task 5.3a): a member who left a collection, or was removed, used to leave their own locations
linked to it, owned by someone outside it. Nobody could save them (a 500), and the former member kept
seeing the visits logged there. Leaving now gives the collection its own copy owned by its owner
(``hand_over.hand_over_locations``). This runs the same move once for collections that already hold
such a location (``hand_over.fix_former_member_locations``).

It only checks, with the historical models, whether there is anything to fix; an empty or clean
database stops there. When there is, it queues a background job (``fix_former_member_locations_task``)
that runs the move with the current code once the worker starts, so the move never runs against a
schema that later migrations have yet to bring up to date. The job queue's tables must exist first.
If queueing fails, the migration still succeeds and logs a warning: an admin runs the move with
``manage.py fix_former_member_locations`` (safe to repeat).
"""
import logging

from django.db import migrations, transaction
from django.db.models import Exists, F, OuterRef

logger = logging.getLogger(__name__)


def hand_over(apps, schema_editor):
    Collection = apps.get_model('adventures', 'Collection')
    Location = apps.get_model('adventures', 'Location')
    members = Collection.shared_with.through.objects.filter(
        collection=OuterRef('collection'), **{Collection.shared_with.field.m2m_reverse_name(): OuterRef('location__user')}
    )
    broken = (
        Location.collections.through.objects.exclude(collection__user=F('location__user')).exclude(Exists(members))
    )
    if not broken.exists():
        return
    try:
        from adventures.tasks import fix_former_member_locations_task

        # A savepoint: a failed insert must not abort the migration's transaction.
        with transaction.atomic():
            fix_former_member_locations_task.defer()
    except Exception:
        logger.warning(
            'Could not queue the one-time fix for locations of former collection members; '
            'run `manage.py fix_former_member_locations`.',
            exc_info=True,
        )


class Migration(migrations.Migration):

    dependencies = [
        ('adventures', '0106_visit_cost'),
        ('procrastinate', '0041_post_retry_failed_job'),
    ]

    operations = [
        migrations.RunPython(hand_over, migrations.RunPython.noop),
    ]
