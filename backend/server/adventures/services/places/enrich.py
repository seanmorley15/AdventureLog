"""What Wikimedia adds to places that come without photos: one with its credit, a website, and how well known they are."""

from typing import List

from adventures.providers import wikimedia
from adventures.services.places.model import Place

# As many as fit in one request for the facts and one for the photos.
MOST = wikimedia.BATCH


def add_facts(places: List[Place]) -> None:
    """Add what Wikidata knows about the places that say which item they are."""
    facts = wikimedia.fetch_entities(place.wikidata for place in places if place.wikidata)
    for place in places:
        known = facts.get(place.wikidata)
        if known:
            place.articles = known['articles']
            place.languages = len(place.articles)
            place.website = place.website or known['website']
            place.commons_file = known['image'] or place.commons_file


def enrich(places: List[Place]) -> None:
    """Fill in the first ``MOST`` places. Those with a ``place_id`` get their photos from Google."""
    places = [place for place in places if not place.place_id][:MOST]
    add_facts(places)
    photos = wikimedia.fetch_photos(place.commons_file for place in places if place.commons_file)
    for place in places:
        photo = photos.get(place.commons_file)
        if photo and not place.photos:
            place.photos = [photo['url']]
            place.photo_credits = {photo['url']: photo['credit']}
