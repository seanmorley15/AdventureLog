"""Marking the regions and cities of a user's visited places as visited."""

from adventures.services.visited import sync_auto_visited
from worldtravel.models import City, Region


def sync_visited_regions(user):
    """
    Make the user's visit-marked regions and cities follow their visits (``sync_auto_visited``):
    mark every region and city that holds a location they travelled to, and drop the visit-marked
    ones no visit explains any more.

    Uses the region and city already stored on each location, so no geocoding happens.
    Returns the newly marked ones: ``{new_regions, regions: {id: name}, new_cities, cities}``.
    """
    result = sync_auto_visited(user.id)
    new_region_ids, new_city_ids = result.new_region_ids, result.new_city_ids
    return {
        'new_regions': len(new_region_ids),
        'regions': dict(Region.objects.filter(id__in=new_region_ids).values_list('id', 'name')) if new_region_ids else {},
        'new_cities': len(new_city_ids),
        'cities': dict(City.objects.filter(id__in=new_city_ids).values_list('id', 'name')) if new_city_ids else {},
    }
