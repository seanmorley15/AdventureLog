"""When two sources mean the same place, and putting what they know about it together."""

import re
import unicodedata
from dataclasses import fields
from difflib import SequenceMatcher
from typing import List, Optional, Tuple

from adventures.services.places.model import Place
from core.geo import distance_km

SAME_PLACE_KM = 0.075
NAME_RATIO = 0.82
# How far the middle of a large place (a park) can be from the spot in it that was clicked.
LARGE_PLACE_KM = 1
SPELLINGS = {'lighthouse': 'light', 'theatre': 'theater', 'harbour': 'harbor', 'centre': 'center'}

_COORDINATES = re.compile(r'\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*')


def coordinates(text: str) -> Optional[Tuple[float, float]]:
    """The latitude and longitude, when that is all the text holds."""
    found = _COORDINATES.fullmatch(text)
    return (float(found[1]), float(found[2])) if found else None


def normalize_name(name: Optional[str]) -> str:
    text = unicodedata.normalize('NFKD', name or '')
    text = ''.join(c for c in text if not unicodedata.combining(c)).casefold()
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', text)).strip()


def names_match(a: Optional[str], b: Optional[str]) -> bool:
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return False
    return na in nb or nb in na or SequenceMatcher(None, na, nb).ratio() > NAME_RATIO


def is_named(title: str, name: str) -> bool:
    """Whether an article is titled like a place: "Portland Head Light" for the "Portland Head Lighthouse"."""
    return _plain_words(title) == _plain_words(name) != []


def is_nearly_named(title: str, name: str) -> bool:
    """
    Whether an article's title has one word more than the name of a place: "Rockland Harbor Breakwater
    Light" for the "Rockland Breakwater Lighthouse".

    Only in the middle: "South Station Tower" is not South Station.
    """
    title, name = _plain_words(title), _plain_words(name)
    return len(name) > 2 and len(title) == len(name) + 1 and any(
        title[:i] + title[i + 1:] == name for i in range(1, len(title) - 1)
    )


def _plain_words(name: str) -> List[str]:
    # What follows a comma or is in brackets only tells it from its namesakes.
    words = [SPELLINGS.get(word, word) for word in normalize_name(re.split(r',| \(', name)[0]).split()]
    return words[1:] if words[:1] == ['the'] else words


def same_place(a: Place, b: Place) -> bool:
    if a.place_id and b.place_id:
        return a.place_id == b.place_id
    away = distance_km(a.lat, a.lon, b.lat, b.lon)
    if a.wikidata and b.wikidata and not (a.place_id or b.place_id):
        # The map can have one place in parts: every stretch of a street, a market and its halls.
        return a.wikidata == b.wikidata and away < LARGE_PLACE_KM
    if away >= SAME_PLACE_KM:
        return False
    if set(a.sources) & set(b.sources):
        # One source lists a church and its cemetery as two places, and they are.
        return normalize_name(a.name) == normalize_name(b.name) != ''
    return names_match(a.name, b.name)


def merge(places: List[Place]) -> List[Place]:
    """One record per place. The first one wins, and later ones only fill gaps in it."""
    merged: List[Place] = []
    for place in places:
        known = next((other for other in merged if same_place(other, place)), None)
        if known:
            _fill(known, place)
        else:
            merged.append(place)
    return merged


def _fill(place: Place, extra: Place) -> None:
    place.sources += [source for source in extra.sources if source not in place.sources]
    for field in fields(Place):
        if getattr(place, field.name) in (None, '', []):
            setattr(place, field.name, getattr(extra, field.name))


def without_repeats(places: List[Place]) -> List[Place]:
    """
    The same name on the same spot once. Search is stricter than ``same_place``: someone who types
    "Louvre" is offered both the museum and the station next to it.
    """
    seen, kept = set(), []
    for place in places:
        name = (place.name or place.address or '').strip().lower()
        spot = tuple(value if value is None else round(value, 5) for value in (place.lat, place.lon))
        # Two sources may put the same object of the map at slightly different spots.
        signs = {(name, spot), place.osm_id} - {None}
        if not signs & seen:
            kept.append(place)
        seen |= signs
    return kept


def _words(name: Optional[str]) -> str:
    return ' ' + ' '.join(re.findall(r'\w+', (name or '').casefold())) + ' '


def namesake(clicked: Place, places: List[Place]) -> Optional[Place]:
    """
    The nearest of ``places`` that has the clicked place's name.

    Word for word, unlike ``names_match``: up to a kilometre away, a name that is only much alike is
    another place.
    """
    names = [_words(name) for name in (clicked.name, *clicked.other_names)]

    def away(place):
        return distance_from(clicked.lat, clicked.lon, place)

    def matches(place):
        name = _words(place.name)
        return any(name.strip() and other.strip() and (name in other or other in name) for other in names)

    return min((p for p in places if matches(p) and away(p) <= LARGE_PLACE_KM), key=away, default=None)


def distance_from(lat: float, lon: float, place: Place) -> float:
    """In kilometres. A place found at the point but without coordinates is there."""
    return distance_km(lat, lon, place.lat, place.lon) if place.lat is not None else 0
