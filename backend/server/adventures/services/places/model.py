"""What the place engine answers with, whichever source it came from."""

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# An object on the map, such as ``way/5013364``.
OSM_ID = re.compile(r'^(node|way|relation)/[0-9]{1,15}$')


@dataclass
class Place:
    """A place as its sources know it. A source sets what it has and leaves the rest empty."""

    name: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    sources: List[str] = field(default_factory=list)  # every source that knows it, the main one first
    powered_by: Optional[str] = None
    id: Optional[str] = None  # unique across sources, e.g. 'osm:way:123'
    external_id: Optional[str] = None  # the source's own id
    place_id: Optional[str] = None  # for ``engine.details``; only one source gives them today
    other_names: List[str] = field(default_factory=list)  # to recognise it by in another source

    category: Optional[str] = None
    type: Optional[str] = None
    types: List[str] = field(default_factory=list)
    address: Optional[str] = None
    addresstype: Optional[str] = None
    description: Optional[str] = None
    description_source: Optional[str] = None
    website: Optional[str] = None
    phone_number: Optional[str] = None
    google_maps_url: Optional[str] = None
    photos: List[str] = field(default_factory=list)
    photo_credits: Dict[str, Dict[str, str]] = field(default_factory=dict)  # for the photos that need one, by address

    rating: Optional[float] = None
    review_count: Optional[int] = None
    importance: Optional[float] = None
    price_level: Optional[int] = None
    business_status: Optional[str] = None
    is_verified: bool = False
    is_open_now: Optional[bool] = None
    opening_hours: Optional[List[str]] = None

    osm_id: Optional[str] = None  # which OpenStreetMap object it is, e.g. 'way/123'
    osm_type: Optional[str] = None
    wikipedia: Optional[str] = None
    wikidata: Optional[str] = None
    commons_file: Optional[str] = None  # the photo of it on Wikimedia Commons
    articles: Dict[str, str] = field(default_factory=dict)  # its Wikipedia article's title, by language
    languages: int = 0  # how many know it: its names on the map, and once looked up its Wikipedia articles
    stars: Optional[str] = None
    cuisine: Optional[str] = None

    # Worked out by the engine for places near a point.
    distance_km: Optional[float] = None
    quality_score: Optional[float] = None

    @property
    def source(self) -> str:
        return self.sources[0]


@dataclass
class Address:
    """Where a point is, as a source tells it. Empty when it has nothing there."""

    parts: Dict[str, Any]  # under Nominatim's names, which ``geocoding.matching`` reads
    name: Optional[str]  # the best name for the spot
    street: Optional[str]  # the full address, when it is as exact as a street
    place: Optional[Place] = None  # the place the source's own map shows there


@dataclass
class Result:
    """The places found, and how the sources that were asked did."""

    places: List[Place]
    counts: Dict[str, int]  # how many places each source gave, in the order they were asked
    warnings: List[str]
    repeated: int = 0  # places left out because another source had them too
    used: Optional[str] = None  # whose places a search shows: a source, or 'mixed'
    failed: bool = False  # nothing is shown because a source did not answer, not because there is nothing
    more: bool = False  # a search that is not made while typing may find more
