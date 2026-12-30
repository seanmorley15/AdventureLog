"""Telling the name of a place from a street address. Pure: no database, no network."""

import re


def clean_location_candidate(value):
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned or None


# Words that mark a street, as they are written where places are most often added.
_STREET_WORDS = frozenset({
    # English
    'st', 'street', 'rd', 'road', 'ave', 'avenue', 'blvd', 'boulevard', 'dr', 'drive', 'ln', 'lane',
    'ct', 'court', 'pl', 'place', 'pkwy', 'parkway', 'hwy', 'highway', 'trl', 'trail', 'terrace',
    # Romance languages
    'rue', 'chemin', 'impasse', 'allée', 'bd', 'calle', 'avenida', 'paseo', 'plaza', 'carrer',
    'avinguda', 'rua', 'travessa', 'via', 'viale', 'corso', 'piazza', 'strada',
    # German, Dutch, Nordic, Slavic
    'strasse', 'straße', 'str', 'gasse', 'weg', 'platz', 'allee', 'plein', 'laan', 'straat',
    'ulica', 'ul', 'ulice',
})
# Streets written as one word, in German, Dutch and the Nordic languages: Hauptstraße, Kerkstraat.
_STREET_SUFFIXES = ('straße', 'strasse', 'gasse', 'weg', 'platz', 'allee', 'laan', 'straat', 'gatan', 'vägen', 'gade', 'vej', 'veien')
# The street word comes first in these languages, with the house number after it.
_LEADING_STREET_WORDS = frozenset({
    'rue', 'chemin', 'impasse', 'calle', 'avenida', 'paseo', 'plaza', 'carrer', 'avinguda', 'rua',
    'travessa', 'via', 'viale', 'corso', 'piazza', 'strada', 'ulica', 'ul', 'ulice',
})
_HOUSE_NUMBER_THEN_BREAK = re.compile(r"\b\d{1,5}[a-z]?(?:\s*[-–/]\s*\d{1,5}[a-z]?)?\s*(?:,|$)")


def _is_street_word(word):
    word = word.strip('.,;:()')
    return word in _STREET_WORDS or word.endswith(_STREET_SUFFIXES)


def looks_like_street_address(value):
    """
    Whether text is a street address rather than the name of a place.

    A number then a street word ("12 Rue de Rivoli"), a street then its number ("Hauptstraße 5",
    "Via Roma 12"), or three or more comma-separated parts. Names that merely contain a number
    or a street word ("Route 66 Diner", "Café 21", "Strandweg Beach Bar") are not addresses.
    """
    candidate = clean_location_candidate(value)
    if not candidate:
        return False

    lowered = candidate.lower()
    if not re.search(r"\d", lowered):
        return False

    if lowered.count(",") >= 2:
        return True

    words = lowered.split()
    if re.match(r"^\d{1,6}[a-z]?\s+\S+", lowered):
        return any(_is_street_word(word) for word in words[1:])

    first = words[0].strip('.,;:()')
    if first in _LEADING_STREET_WORDS or first.endswith(_STREET_SUFFIXES):
        return bool(_HOUSE_NUMBER_THEN_BREAK.search(lowered))
    return False


def first_preferred_location_name(candidates, allow_address_fallback=False):
    address_fallback = None
    for candidate in candidates:
        cleaned = clean_location_candidate(candidate)
        if not cleaned:
            continue
        if not looks_like_street_address(cleaned):
            return cleaned
        if address_fallback is None:
            address_fallback = cleaned
    return address_fallback if allow_address_fallback else None
