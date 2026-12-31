from dataclasses import dataclass, field

from .models import City, CityAlias, Region, VisitedCity, VisitedRegion, VisitSource
from .replaced_regions import REPLACED_REGIONS


def resolve_city(city_id):
    """
    The city with this id, the one it was merged into when the dataset listed the same town twice, or
    the same city filed under another region: its id keeps its country and number (``IT-45-137611``
    became ``IT-FC-137611``).

    For ids that were saved before the change, such as the ones in an old backup.
    """
    if not city_id:
        return None
    city = City.objects.filter(id=city_id).first()
    if city is not None:
        return city
    alias = CityAlias.objects.filter(old_id=city_id).select_related('city').first()
    if alias:
        return alias.city
    parts = str(city_id).split('-')
    if len(parts) < 3:
        return None
    return City.objects.filter(id__startswith=f'{parts[0]}-', id__endswith=f'-{parts[-1]}').first()


def resolve_region(region_id):
    """The region with this id, or the one that replaced it (``REPLACED_REGIONS``), for ids in an old backup."""
    found = Region.objects.in_bulk([region_id, REPLACED_REGIONS.get(region_id)])
    return found.get(region_id) or found.get(REPLACED_REGIONS.get(region_id))


@dataclass(frozen=True)
class SyncResult:
    """What ``apply_auto_visited`` changed: rows added and removed, regions and cities together."""

    added: int
    removed: int
    new_region_ids: frozenset = field(default_factory=frozenset)
    new_city_ids: frozenset = field(default_factory=frozenset)


def source_or_manual(value):
    """A ``source`` read from outside (a backup): one of ``VisitSource``, else ``manual`` (Q31, older backups)."""
    return value if value in VisitSource.values else VisitSource.MANUAL


def _mark_visited(model, fk_name, user_id, ids, dry_run, source):
    ids = set(ids)
    if not ids:
        return set()

    # A hand mark wins (Q6): a place a visit marked becomes ``manual``, so it stays when the visit
    # goes. A visit never relabels a hand mark. Otherwise only places with no row yet get one; the
    # unique constraint backs this up when two writers race.
    if source == VisitSource.MANUAL and not dry_run:
        model.objects.filter(
            user_id=user_id, source=VisitSource.AUTO, **{f'{fk_name}_id__in': ids}
        ).update(source=VisitSource.MANUAL)
    existing = set(
        model.objects.filter(user_id=user_id, **{f'{fk_name}_id__in': ids})
        .values_list(f'{fk_name}_id', flat=True)
    )
    missing = ids - existing
    if missing and not dry_run:
        model.objects.bulk_create(
            [model(user_id=user_id, source=source, **{f'{fk_name}_id': pk}) for pk in missing],
            ignore_conflicts=True,
        )
    return missing


def mark_regions_visited(user_id, region_ids, dry_run=False, source=VisitSource.MANUAL):
    """
    Mark regions visited for a user. Returns the ids that were not already visited.

    ``source`` is ``auto`` when a visit is the reason (``apply_auto_visited`` may remove it later),
    ``manual`` when the person marked it; a ``manual`` mark also turns an ``auto`` row into ``manual``.
    """
    return _mark_visited(VisitedRegion, 'region', user_id, region_ids, dry_run, source)


def mark_cities_visited(user_id, city_ids, dry_run=False, source=VisitSource.MANUAL):
    """Mark cities visited for a user (``source`` as for ``mark_regions_visited``). Returns the ids that were new."""
    return _mark_visited(VisitedCity, 'city', user_id, city_ids, dry_run, source)


def _follow(model, fk_name, user_id, ids, dry_run):
    added = _mark_visited(model, fk_name, user_id, ids, dry_run, VisitSource.AUTO)
    stale = model.objects.filter(user_id=user_id, source=VisitSource.AUTO).exclude(**{f'{fk_name}_id__in': ids})
    if dry_run:
        return added, stale.count()
    removed, _ = stale.delete()
    return added, removed


def apply_auto_visited(user_id, region_ids, city_ids, dry_run=False):
    """
    Make the user's ``auto`` marks exactly the regions and cities their visits explain.

    Adds an ``auto`` row for each explained one with no row yet, and deletes the ``auto`` rows
    nothing explains any more. ``manual`` rows are never touched, and none gets an ``auto`` twin.
    """
    region_ids, city_ids = set(region_ids), set(city_ids)
    new_regions, regions_removed = _follow(VisitedRegion, 'region', user_id, region_ids, dry_run)
    new_cities, cities_removed = _follow(VisitedCity, 'city', user_id, city_ids, dry_run)
    return SyncResult(
        added=len(new_regions) + len(new_cities),
        removed=regions_removed + cities_removed,
        new_region_ids=frozenset(new_regions),
        new_city_ids=frozenset(new_cities),
    )
