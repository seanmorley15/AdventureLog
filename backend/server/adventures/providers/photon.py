"""Photon's /api and /reverse return the same GeoJSON feature collection."""

from urllib.parse import urlsplit

import requests
from django.conf import settings

from core.cache import cached_provider, coordinate_key
from core.net import self_hosted_session
from core.results import ProviderResult


def _place(feature):
    if not isinstance(feature, dict):
        return None
    geometry = feature.get("geometry")
    props = feature.get("properties")
    if not isinstance(geometry, dict) or geometry.get("type") != "Point" or not isinstance(props, dict):
        return None
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or len(coords) < 2:
        return None
    lon, lat = coords[:2]
    if not all(type(n) in (float, int) for n in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None

    def text(key):
        value = props.get(key)
        return value.strip() if isinstance(value, str) else ""

    street = " ".join(filter(None, [text("street"), text("housenumber")]))
    parts = [
        text("name"), street, text("district"), text("postcode"),
        text("city"), text("county"), text("state"), text("country"),
    ]
    labels = list(dict.fromkeys(filter(None, parts)))
    if not labels:
        return None
    address = {key: text(key) for key in ("district", "city", "county", "state", "country")}
    # A city or state feature may only carry its own name, without a parent of that type.
    kind = text("type")
    if kind in address and not address[kind]:
        address[kind] = text("name")
    address["city_district"] = address.pop("district")
    address["road"] = text("street")
    address["house_number"] = text("housenumber")
    address["postcode"] = text("postcode")
    address["country_code"] = text("countrycode")
    address["ISO3166-2"] = text("state_code")
    return {
        "lat": lat,
        "lon": lon,
        "name": labels[0],
        "display_name": ", ".join(labels),
        "category": text("osm_key"),
        "type": text("osm_value"),
        "addresstype": kind,
        "address": address,
    }


def _lookup(endpoint, params, language):
    base = settings.PHOTON_URL.rstrip("/")
    headers = {"User-Agent": "AdventureLog Server"}
    if language:
        params["lang"] = language.replace("_", "-").split("-")[0].lower()
    try:
        url = urlsplit(base)
        if url.scheme not in ("http", "https") or not url.hostname or url.username is not None or url.query or url.fragment:
            return ProviderResult(error="Invalid Photon server URL")
        if settings.PHOTON_API_KEY:
            if url.scheme != "https":
                return ProviderResult(error="Photon API keys require HTTPS")
            headers["X-Api-Key"] = settings.PHOTON_API_KEY
        with self_hosted_session() as session:
            response = session.get(
                f"{base}/{endpoint}", params=params, headers=headers, timeout=(2, 5), allow_redirects=False,
            )
            if response.status_code != 200:
                return ProviderResult(error="Photon service error")
            payload = response.json()
    except requests.RequestException:
        return ProviderResult(error="Photon service error")
    except ValueError:
        return ProviderResult(error="Invalid Photon response")

    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list):
        return ProviderResult(error="Invalid Photon response")
    places = [place for feature in features if (place := _place(feature))]
    if features and not places:
        return ProviderResult(error="Invalid Photon response")
    return ProviderResult(data=places[:params["limit"]])


@cached_provider(
    "photon_search",
    lambda query, limit, language: (settings.PHOTON_URL, query, limit, language or ""),
    settings.OSM_CACHE_TIMEOUT,
)
def search_places(query, limit, language):
    return _lookup("api", {"q": query, "limit": limit}, language)


@cached_provider(
    "photon_reverse",
    lambda lat, lon, language: (settings.PHOTON_URL, coordinate_key(lat, 5), coordinate_key(lon, 5), language or ""),
    settings.OSM_CACHE_TIMEOUT,
)
def reverse_geocode(lat, lon, language):
    return _lookup("reverse", {"lat": lat, "lon": lon, "limit": 1}, language)
