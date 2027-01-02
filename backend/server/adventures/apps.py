from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _turn_off_jit(connection, **kwargs):
    """
    Postgres compiles a query whose estimated cost is high, which takes about half a second. The
    queries here finish well before that pays off. Set per connection, so it holds whatever
    database server is used.
    """
    if connection.vendor == 'postgresql':
        with connection.cursor() as cursor:
            cursor.execute('SET jit = off')


class AdventuresConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'adventures'
    
    def ready(self):
        import adventures.signals  # noqa: F401  (registers the signal handlers)

        connection_created.connect(_turn_off_jit, dispatch_uid='turn_off_jit')
