"""
What is at a point. The one lookup behind the map, quick adds and the background job.

All providers use the same matching (matching.extract_iso_code). When configured, Photon
handles the lookup alone, in the requested language. Otherwise providers are asked in English
to match the world data. If a provider cannot settle the city, try the next one and finally
the local names ("Köln" where the dataset has no "Cologne").
"""

from dataclasses import dataclass
from typing import Any, Dict, Optional

from django.conf import settings

from adventures.providers import photon
from adventures.providers.geocoding.google import reverse_geocode as google_reverse
from adventures.providers.geocoding.osm import reverse_geocode as osm_reverse
from adventures.services.geocoding.matching import extract_iso_code
from adventures.services.geocoding.naming import (
    extract_google_location_name,
    extract_osm_location_name,
    google_street_address,
    osm_street_address,
    parse_google_address_components,
)
from adventures.services.places.at_point import find_place_at


# The error of a lookup where no provider answered at all (as opposed to one that found nothing).
UNAVAILABLE_MESSAGE = "Unable to reverse geocode location."


@dataclass
class ReverseGeocodeResult:
    data: Dict[str, Any]
    provider_used: Optional[str]


def _from_google(payload: Dict[str, Any]) -> Dict[str, Any]:
    results = (payload or {}).get("results", []) or []
    if not results:
        return {"error": "No location found for the given coordinates."}
    address_result = next(
        (result for result in results if "plus_code" not in result.get("types", [])),
        results[0],
    )
    return {
        "name": results[0].get("formatted_address"),
        "location_name": extract_google_location_name(results),
        "street_address": google_street_address(address_result),
        "address": parse_google_address_components(address_result.get("address_components", [])),
    }


def _from_osm(payload: Dict[str, Any], language: Optional[str]) -> Dict[str, Any]:
    return {
        **payload,
        "location_name": extract_osm_location_name(payload, language),
        "street_address": osm_street_address(payload.get("address") or {}),
    }


def _match(user, data, lat, lon, provider):
    """A provider's answer tied to the world data. Keeps its error when it has one."""
    if data.get("error"):
        return data
    result = extract_iso_code(user, data, lat=lat, lon=lon)
    if not result.get("error"):
        result.update(address=data["street_address"], provider=provider, provider_used=provider)
    return result


def _settled(result: Dict[str, Any]) -> int:
    """How much of the place is known: a city is worth more than a district of one, a region or a country."""
    if result.get("error"):
        return -1
    return 8 * bool(result.get("whole_city")) + 4 * bool(result.get("city_id")) + 2 * bool(result.get("region_id")) + bool(result.get("country_id"))


def reverse_geocode(
    lat: float,
    lon: float,
    user,
    language: Optional[str] = None,
    with_place: bool = True,
) -> ReverseGeocodeResult:
    """
    The country, region and city at a point, its label and street address.

    ``with_place`` also finds the place itself, which takes more requests; leave it out when only
    the area is wanted.
    """
    if settings.PHOTON_URL:
        payload = photon.reverse_geocode(lat, lon, language)
        if not payload.data:
            error = UNAVAILABLE_MESSAGE if payload.error else "No location found for the given coordinates."
            return ReverseGeocodeResult(data={"error": error}, provider_used=None)
        feature = payload.data[0]
        data = _match(user, _from_osm(feature, language), lat, lon, "photon")
        if data.get("error"):
            return ReverseGeocodeResult(data=data, provider_used=None)
        data.pop("whole_city", None)
        # Reuse the feature without sending the coordinates to another provider.
        data["place"] = find_place_at(lat, lon, feature, language=language) if with_place else None
        if data["place"]:
            data["place"].update(provider="photon", powered_by="photon")
        return ReverseGeocodeResult(data=data, provider_used="photon")

    api_key = getattr(settings, "GOOGLE_MAPS_API_KEY", None)
    results = []

    if api_key:
        google = google_reverse(lat, lon, api_key)
        if not google.error:
            results.append(_match(user, _from_google(google.data), lat, lon, "google"))

    def found_city():
        return any(result.get("whole_city") for result in results)

    osm_data = None
    if with_place or not found_city():
        osm = osm_reverse(lat, lon, language="en")
        if not osm.error:
            osm_data = osm.data
            if not found_city():
                results.append(_match(user, _from_osm(osm_data, language), lat, lon, "osm"))
            if not found_city():
                local = osm_reverse(lat, lon)
                if not local.error:
                    results.append(_match(user, _from_osm(local.data, language), lat, lon, "osm"))

    if not results:
        return ReverseGeocodeResult(data={"error": UNAVAILABLE_MESSAGE}, provider_used=None)
    # The first of the best: the preferred provider wins a tie.
    data = max(results, key=_settled)
    if data.get("error"):
        return ReverseGeocodeResult(data=data, provider_used=None)

    data.pop("whole_city", None)
    data["place"] = None
    if with_place:
        data["place"] = find_place_at(lat, lon, osm_data, api_key, language)
        if data["place"]:
            data["location_name"] = data["place"]["name"]
    return ReverseGeocodeResult(data=data, provider_used=data["provider"])
