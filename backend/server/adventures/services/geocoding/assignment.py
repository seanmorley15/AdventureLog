"""Fill in a Location's country, region and city from its coordinates."""

import logging

from adventures.models import Location
from adventures.services.geocoding.reverse import UNAVAILABLE_MESSAGE, reverse_geocode as reverse_geocode_service
from core.geo import has_coordinates, point_to_lat_lon
from worldtravel.models import City, Country, Region
from adventures.services import travelers

logger = logging.getLogger(__name__)


class GeocodeUnavailable(Exception):
    """No geocoding provider answered. A background job tries again later."""


def geocode_and_assign_location(location_id: str, raise_if_unavailable: bool = False):
    """
    Look up a place's country, region and city and save them.

    Failures are logged and swallowed, so a request that calls this never breaks. A background
    job passes ``raise_if_unavailable`` to hear when the providers did not answer, and retry.
    """
    logger.debug("Starting geocode for location %s", location_id)
    try:
        location = Location.objects.get(id=location_id)
        if not has_coordinates(location.coordinates):
            return

        latitude, longitude = point_to_lat_lon(location.coordinates)
        selection = reverse_geocode_service(latitude, longitude, location.user, with_place=False)
        result = selection.data
        if raise_if_unavailable and result.get('error') == UNAVAILABLE_MESSAGE:
            raise GeocodeUnavailable(f'No provider answered for location {location_id}')

        # A provider answered: the place takes what it says, and what it left out is cleared, so a
        # moved pin keeps no region, city or country from where it was. Without an answer (no
        # provider, or nothing found) the place keeps what it had. A region or city that changes
        # re-syncs its travelers' visited regions (``signals.resync_when_a_location_moves``).
        if not result.get('error'):
            region_id, city_id, country_code = result.get('region_id'), result.get('city_id'), result.get('country_id')
            location.region = Region.objects.filter(id=region_id).first() if region_id else None
            location.city = City.objects.filter(id=city_id).first() if city_id else None
            location.country = Country.objects.filter(country_code=country_code).first() if country_code else None

        # A place made without an address (the API, imports) gets the same "City, Region, US" label the
        # map picker fills in. An address someone typed is never replaced.
        fields = ["region", "city", "country"]
        label = str(result.get('display_name') or '').strip()
        if label and not (location.location or '').strip():
            location.location = label
            fields.append("location")

        # Save updated location info, without queueing another geocode
        location.save(update_fields=fields, _skip_geocode=True)
        travelers.mark_regions_for_travelers(location)

    except GeocodeUnavailable:
        raise
    except Exception:
        logger.exception("Geocode failed for location %s", location_id)


def apply_reverse_geocode_result(location, reverse_data, fallback_location):
    """Fill in a place's region, city, country and address text from a reverse-geocode result."""
    if not isinstance(reverse_data, dict):
        reverse_data = {}

    updated_fields = []

    region_id = reverse_data.get('region_id')
    if region_id:
        region = Region.objects.filter(id=region_id).first()
        if region and location.region_id != region.id:
            location.region = region
            updated_fields.append('region')

    city_id = reverse_data.get('city_id')
    if city_id:
        city = City.objects.filter(id=city_id).first()
        if city and location.city_id != city.id:
            location.city = city
            updated_fields.append('city')

    country_id = reverse_data.get('country_id')
    if country_id:
        country = Country.objects.filter(country_code=country_id).first()
        if country and location.country_id != country.id:
            location.country = country
            updated_fields.append('country')

    if fallback_location and not location.location:
        location.location = fallback_location
        updated_fields.append('location')

    if updated_fields:
        location.save(update_fields=updated_fields, _skip_geocode=True)
