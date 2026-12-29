"""Query building blocks shared by the apps."""
from django.db.models import Q


def in_any(*parts, field='pk'):
    """
    ``Q`` for rows whose ``field`` is in any of ``parts``, one-column querysets.

    Use it for "mine, or shared with me". Each part is found through its own index and the results
    are joined by a UNION. Written as an OR (``Q(user=me) | Q(shared_with=me)``), Postgres cannot use
    those indexes together and reads the whole table, so every request gets slower as the server
    fills up with other people's rows. Being a subquery, it gives each row once: no DISTINCT needed.
    """
    return Q(**{f'{field}__in': parts[0].union(*parts[1:])})
