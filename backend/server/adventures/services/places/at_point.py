"""The place at a point: what was clicked on the map, with its photos and website when known."""

import math
import re

from adventures.providers.geocoding.google import search_nearby
from adventures.providers.places.google import search_places as google_search
from adventures.services.geocoding.naming import extract_osm_location_name, looks_like_street_address
from adventures.services.places.search import PlaceSearchResult, normalize_google_places
from core.geo import distance_km

# OpenStreetMap objects whose name is not that of a place to visit.
_NOT_A_PLACE = {"highway", "boundary", "place", "landuse"}
# How far the middle of a large place (a park) can be from the spot in it that was clicked.
LARGE_PLACE_KM = 1


def _words(name):
    return " " + " ".join(re.findall(r"\w+", str(name or "").casefold())) + " "


def same_name(one, other):
    """Whether one name holds the other, word for word: "Barnes & Noble" and "Barnes & Noble Booksellers"."""
    one, other = _words(one), _words(other)
    return bool(one.strip() and other.strip()) and (one in other or other in one)


def _osm_place(data, lat, lon, language):
    """The named place OpenStreetMap has at the point, or None: it answers with the nearest thing, however far."""
    if not data or not data.get("name") or data.get("category") in _NOT_A_PLACE:
        return None
    try:
        south, north, west, east = (float(edge) for edge in data["boundingbox"])
        margin = 0.0005  # some 50 m
        if not (south - margin <= lat <= north + margin and west - margin <= lon <= east + margin):
            return None
    except (KeyError, TypeError, ValueError):
        pass
    extra = data.get("extratags") or {}
    name = extract_osm_location_name(data, language)
    if looks_like_street_address(name):
        return None
    return PlaceSearchResult(
        lat=lat, lon=lon, name=name, display_name=data.get("display_name"), place_id=None,
        type=data.get("type"), types=[], category=data.get("category"), description=None,
        website=extra.get("website") or extra.get("contact:website"),
        phone_number=extra.get("phone") or extra.get("contact:phone"),
        google_maps_url=None, importance=None, rating=None, review_count=None, photos=[],
        addresstype=data.get("addresstype"), provider="osm", powered_by="nominatim",
    ).to_dict()


def _away(place, lat, lon):
    return distance_km(lat, lon, place["lat"], place["lon"]) if place["lat"] is not None else 0


def _best_known(places, lat, lon):
    """The nearest place, unless one a few steps further is much better known: a museum, not its kiosk."""
    named = [place for place in places if place["name"] and not looks_like_street_address(place["name"])]
    return max(
        named,
        key=lambda place: math.log1p(place["review_count"] or 0) - _away(place, lat, lon) * 100,
        default=None,
    )


def find_place_at(lat, lon, osm_data=None, api_key=None, language=None):
    """
    The place at a point as a search result, or None.

    The map is drawn from OpenStreetMap, so its name is the one that was clicked. Google adds the
    photos when it knows a place of that name there; the same name elsewhere is another place.
    """
    clicked = _osm_place(osm_data, lat, lon, language)
    if not api_key:
        return clicked
    nearby = normalize_google_places(search_nearby(lat, lon, api_key, language).data or [])
    if not clicked:
        return _best_known(nearby, lat, lon)

    names = [clicked["name"], osm_data.get("name"), (osm_data.get("namedetails") or {}).get("name")]

    def matches(places, km):
        found = [p for p in places if any(same_name(p["name"], n) for n in names) and _away(p, lat, lon) <= km]
        return min(found, key=lambda place: _away(place, lat, lon), default=None)

    found = matches(nearby, LARGE_PLACE_KM)
    if not found:
        search = google_search(clicked["name"], api_key, max_results=5, near=(lat, lon), language=language)
        found = matches(normalize_google_places(search.data or []), LARGE_PLACE_KM)
    return {**found, "name": clicked["name"]} if found else clicked
