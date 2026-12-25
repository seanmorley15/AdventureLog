from dataclasses import dataclass
from typing import Any, Dict, Optional

from django.conf import settings

from adventures.providers import photon
from adventures.providers.geocoding.google import (
    reverse_geocode as google_reverse,
    search_nearby_place_names as google_nearby_place_names,
)
from adventures.providers.geocoding.osm import reverse_geocode as osm_reverse
from adventures.services.geocoding.matching import extract_iso_code, find_named_city_near_point
from adventures.services.geocoding.naming import (
    extract_google_location_name,
    extract_osm_location_name,
    first_preferred_location_name,
    parse_google_address_components,
)


# The error of a lookup where no provider answered at all (as opposed to one that found nothing).
UNAVAILABLE_MESSAGE = "Unable to reverse geocode location."


@dataclass
class ReverseGeocodeResult:
    data: Dict[str, Any]
    provider_used: Optional[str]


def _normalize_google_geocode_payload(payload: Dict[str, Any], lat: float, lon: float, api_key: str) -> Dict[str, Any]:
    results = (payload or {}).get("results", []) or []
    if not results:
        return {"error": "No location found for the given coordinates."}

    nearby = google_nearby_place_names(lat, lon, api_key)
    nearby_place_name = first_preferred_location_name(nearby.data or [], allow_address_fallback=False)
    location_name = extract_google_location_name(results, nearby_place_name=nearby_place_name)

    first_result = results[0]
    address_result = next(
        (result for result in results if "plus_code" not in result.get("types", [])),
        first_result,
    )

    return {
        "name": first_result.get("formatted_address"),
        "location_name": location_name,
        "address": parse_google_address_components(address_result.get("address_components", [])),
    }


def _reverse_geocode_quality(result: Dict[str, Any]) -> int:
    if not result or result.get("error"):
        return 0

    score = 0
    if result.get("region_id"):
        score += 3
    if result.get("city_id"):
        score += 2
    if result.get("country_id"):
        score += 1
    if result.get("location_name"):
        score += 1
    if result.get("display_name"):
        score += 1
    return score


def reverse_geocode(
    lat: float,
    lon: float,
    user,
    language: Optional[str] = None,
) -> ReverseGeocodeResult:
    if settings.PHOTON_URL:
        payload = photon.reverse_geocode(lat, lon, language)
        if not payload.data:
            error = UNAVAILABLE_MESSAGE if payload.error else "No location found for the given coordinates."
            return ReverseGeocodeResult(data={"error": error}, provider_used=None)
        place = payload.data[0]
        address = place["address"]
        # Photon names the state but has no ids below it, where the dataset can keep the city.
        city = find_named_city_near_point(
            address["country_code"].upper(), (address["city"], address["district"]), lat, lon
        )
        if city:
            place = {**place, "address": {**address, "city": city.name, "ISO3166-2": city.region_id}}
        result = extract_iso_code(user, place, lat=lat, lon=lon)
        if result.get("error"):
            return ReverseGeocodeResult(data=result, provider_used=None)
        result.update(provider="photon", provider_used="photon")
        return ReverseGeocodeResult(data=result, provider_used="photon")

    google_result = None

    api_key = getattr(settings, "GOOGLE_MAPS_API_KEY", None)
    if api_key:
        google_payload = google_reverse(lat, lon, api_key)
        if not google_payload.error:
            normalized_google = _normalize_google_geocode_payload(
                google_payload.data, lat=lat, lon=lon, api_key=api_key
            )
            if normalized_google.get("error"):
                google_result = normalized_google
            else:
                google_result = extract_iso_code(user, normalized_google, lat=lat, lon=lon)
                if isinstance(google_result, dict) and "error" not in google_result:
                    google_result["provider_used"] = "google"
                    google_result["provider"] = "google"

    if google_result and not google_result.get("error"):
        if _reverse_geocode_quality(google_result) >= 5:
            return ReverseGeocodeResult(data=google_result, provider_used="google")

    osm_payload = osm_reverse(lat, lon, language=language)
    osm_result = None
    if not osm_payload.error:
        osm_data = osm_payload.data
        osm_data["location_name"] = extract_osm_location_name(osm_data)
        osm_result = extract_iso_code(user, osm_data, lat=lat, lon=lon)
        if isinstance(osm_result, dict) and "error" not in osm_result:
            osm_result["provider_used"] = "osm"
            osm_result["provider"] = "osm"

    if osm_result and not osm_result.get("error"):
        if google_result and not google_result.get("error"):
            google_score = _reverse_geocode_quality(google_result)
            osm_score = _reverse_geocode_quality(osm_result)
            best = google_result if google_score >= osm_score else osm_result
            used = "google" if best is google_result else "osm"
            return ReverseGeocodeResult(data=best, provider_used=used)

        return ReverseGeocodeResult(data=osm_result, provider_used="osm")

    if google_result:
        return ReverseGeocodeResult(data=google_result, provider_used="google")

    return ReverseGeocodeResult(data=osm_result or {"error": UNAVAILABLE_MESSAGE}, provider_used=None)
