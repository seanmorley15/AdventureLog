"""Finding the city of the world dataset that an address is in.

By name and position together. The dataset files a city under one region, which is not always the
one a provider names: Rome is under the province of Rome, and a provider says Lazio. Some 70
countries list both levels like that, so a region without cities of its own never limits the search.
"""

import math
from difflib import SequenceMatcher

from django.db.models import Q

from core.geo import distance_km, make_point
from worldtravel.models import City, Region
from worldtravel.naming import name_keys, normalize_name

# Whole settlements, then parts of one: a place in Trastevere is in Rome. Districts count where the
# dataset has nothing larger.
SETTLEMENT_FIELDS = ("city", "town", "village", "municipality", "hamlet", "locality")
DISTRICT_FIELDS = ("city_district", "borough", "suburb", "quarter", "neighbourhood", "neighborhood")

# How far from the middle of a city its name still means that city: Istanbul reaches this far.
SAME_NAME_KM = 60
# A name that is only similar ("Seville", "Sevilla"), or that is the region's own (Tokyo, Beijing),
# has to be close by.
SIMILAR_NAME_KM = 15
SIMILAR_ENOUGH = 0.8


def _known_as(name, city, around):
    """
    Whether a city is known by a name, too.

    "New York" is New York City, where "City" tells it from the state ``around`` it. Elsewhere that is
    a guess: Mansfield is not Mansfield City, but Iligan is Iligan City. No ``around`` takes it.
    """
    keys, city_keys = name_keys(name), name_keys(city)
    without = {key.removesuffix("city") for key in keys} & {key.removesuffix("city") for key in city_keys}
    return bool(keys & city_keys or (without & set(map(normalize_name, around)) if around else without))


def _cities_of(regions):
    """Which of these regions the dataset files cities under."""
    ids = [region.id for region in regions]
    return set(City.objects.filter(region_id__in=ids).values_list("region_id", flat=True).distinct())


def _candidates(country_code, region_ids, lat, lon):
    """(id, name, km away, its region and country) of the cities of a country, or of some of its regions, near a point."""
    cities = City.objects.filter(region__country__country_code=country_code)
    if region_ids:
        cities = cities.filter(region_id__in=region_ids)
    point = make_point(lon, lat)
    if point is not None:
        # A degree of longitude is shorter away from the equator, so the box is widened to cover it.
        degrees = SAME_NAME_KM / (111 * max(math.cos(math.radians(lat)), 0.1))
        cities = cities.filter(Q(coordinates__dwithin=(point, degrees)) | Q(coordinates=None))
    return [
        (city_id, name, distance_km(lat, lon, at.y, at.x) if at and point else 0, around)
        for city_id, name, at, *around in cities.values_list(
            "id", "name", "coordinates", "region__name", "region__country__name"
        )
    ]


def _named(value, cities, near_only=False, guess=False):
    """The city called ``value``: written the same, then known by the same name, then nearly so."""
    wanted = normalize_name(value)
    best = None
    for city_id, name, km, around in cities:
        key = normalize_name(name)
        if km > (SIMILAR_NAME_KM if near_only else SAME_NAME_KM):
            continue
        if key == wanted:
            rank = 0
        elif _known_as(value, name, None if guess else around):
            rank = 1
        elif (
            not near_only
            and km <= SIMILAR_NAME_KM
            and min(len(key), len(wanted)) >= 5
            and key.removesuffix("city") != wanted.removesuffix("city")
            and SequenceMatcher(None, key, wanted).ratio() >= SIMILAR_ENOUGH
        ):
            rank = 2
        else:
            continue
        if best is None or (rank, km) < best[0]:
            best = ((rank, km), city_id)
    return best and best[1]


def _also_called(country_code):
    """
    ``{key: names}`` for the names the dataset knows in two languages, which it does for regions:
    a city is often called like its own ("Roma" and "Rome", "Wien" and "Vienna").
    """
    names = {}
    for pair in Region.objects.filter(country__country_code=country_code).values_list("name", "native_name"):
        for name in filter(None, pair):
            names.setdefault(normalize_name(name), set()).update(filter(None, pair))
    return names


def find_city(address, country_code, regions, lat=None, lon=None):
    """
    ``(city, whole)`` for an address: the City, or None when the dataset does not have it, and
    whether it is the settlement itself rather than a district of one.
    """
    region_ids = _cities_of(regions)
    has_point = lat is not None and lon is not None
    if not region_ids and not has_point:
        return None, False
    also_called = _also_called(country_code)

    def first(names, cities, **limits):
        for name in filter(None, names):
            for known_as in [name, *sorted(also_called.get(normalize_name(name), set()) - {name})]:
                city_id = _named(known_as, cities, **limits)
                if city_id:
                    return city_id
        return None

    cities = _candidates(country_code, region_ids, lat, lon)
    settlements = [address.get(field) for field in SETTLEMENT_FIELDS]
    city_id = (
        first(settlements, cities)
        # The region can be one of two with the name: Sofia is in Sofia City, not in Sofia.
        or (region_ids and has_point and first(
            settlements, _candidates(country_code, None, lat, lon), near_only=True
        ))
    )
    guess = None if city_id else first(settlements, cities, guess=True)
    if not (city_id or guess):
        # A region that is a city: Tokyo's address names only the ward.
        city_id = first([region.name for region in regions], cities, near_only=True)
    whole = bool(city_id)
    city_id = city_id or first([address.get(field) for field in DISTRICT_FIELDS], cities)
    if not city_id:
        city_id, whole = guess, bool(guess)
    if not city_id:
        return None, False
    return City.objects.select_related("region__country").get(id=city_id), whole
