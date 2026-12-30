"""What Wikipedia says and shows, and how texts about a place are put together."""

import logging
import re
from difflib import get_close_matches
from itertools import islice
from typing import Any, Dict, List, Optional, Set

from django.conf import settings

from adventures.providers import wikimedia, wikipedia
from adventures.services.places.categories import CATEGORIES
from adventures.services.places.matching import distance_from, is_named, is_nearly_named, normalize_name
from adventures.services.places.model import Place
from core.cache import endpoint_cache_key, get_or_fetch_cached

logger = logging.getLogger(__name__)

WIKIPEDIA_DESC_CACHE_PREFIX = 'wikipedia_desc_v2'
LANGUAGE = re.compile(r'[a-z0-9-]{2,12}')
LISTS = ('list of', 'index of', 'timeline of', 'glossary of', 'outline of')
# One word that may be short for a longer name.
ABBREVIATION = re.compile(r'[^\W\d_]{3,6}')
MIN_ARTICLE_LENGTH = 50
MAX_PICTURES = 8
# An article this near a place is about it if it has the same name, or nearly.
NAMED_WITHIN_M = 1000
ON_THE_SPOT_M = 150
# Except about these: a hotel named like the square it is on would get the photo of the square.
NO_SIGHTS = {
    *(kind for key in ('food', 'nightlife', 'lodging') for _, kinds in CATEGORIES[key].osm_selectors for kind in kinds.split('|')),
    'chalet', 'apartment', 'alpine_hut', 'wilderness_hut', 'caravan_site', 'biergarten', 'food_court', 'ice_cream',
    'parking', 'fuel', 'charging_station', 'bank', 'pharmacy', 'taxi', 'bus_station', 'bicycle_rental', 'toilets',
}
# A description at least this long says enough by itself.
LONG_ENOUGH = 220


def add_section(text: Optional[str], heading: str, more: Optional[str]) -> Optional[str]:
    """A text with another one under a heading after it, as Markdown. Either may be missing."""
    more = (more or '').strip()
    return '\n\n'.join(filter(None, (text, more and f'### {heading}\n\n{more}'))) or None


def add_background(place: Place, name: str, language: Optional[str]) -> None:
    """
    Add Wikipedia's summary to a place whose description is short or missing.

    Only an article of that very name counts: nobody asked for this text, or sees it before it is shown.
    """
    if len(place.description or '') >= LONG_ENOUGH:
        return
    summary = wikipedia.fetch_summary(name or place.name or '', language=language).data
    if summary:
        place.description = add_section(place.description, 'Background', summary)
        place.description_source = '+'.join(filter(None, (place.description_source, 'wikipedia')))


def add_article(place: Place, language: Optional[str]) -> None:
    """Add the summary of the place's own Wikipedia article, in the reader's language or else in English."""
    articles = place.articles
    # With an item, the article must be the item's: the map may name that of the person it is named after.
    if not place.wikidata and place.wikipedia:
        site, _, title = place.wikipedia.partition(':')
        articles = {site: title}
    site = _site_language(language).split('-')[0]
    if site not in articles:
        site = 'en'
    summary = site in articles and wikipedia.fetch_summary(articles[site], site, exact=True).data
    if summary:
        place.description_source = 'osm+wikipedia' if place.description else 'wikipedia'
        place.description = add_section(place.description, 'Background', summary) if place.description else summary
    else:
        place.description_source = 'osm' if place.description else None


def article(name: str, language: Optional[str]) -> Optional[Dict[str, Any]]:
    """
    The article about what a name stands for, with its introduction as ``extract``, or None.

    Its title is the name, or the name starts with it and the first sentence has the rest:
    "Louvre Museum Paris" is the Louvre, but "Paris Pizza House" is not Paris. A name with several
    meanings, such as "Georgia", has none.
    """
    name = name.replace('|', ' ')  # which separates titles in a request
    language = _site_language(language)

    def find():
        found = [(_words_after(page['title'], name), page) for page in wikipedia.find_pages(name, language)]
        fitting = [(rest, page) for rest, page in found if rest is not None]
        # The name itself first, which may lead to an article with another title. Then what has most of it.
        fitting.sort(key=lambda fit: (fit[1]['title'].lower() != name.lower(), len(fit[0])))
        for rest, candidate in fitting:
            page = _page(candidate, language, 'extracts', exintro=1, explaintext=1, redirects=1)
            if page is None:
                return None
            text = (page.get('extract') or '').strip()
            first_sentence = re.split(r'\.\s|。', text)[0]
            if len(text) >= MIN_ARTICLE_LENGTH and rest <= set(normalize_name(first_sentence).split()):
                return {**page, 'lang': language}
        return None

    return get_or_fetch_cached(
        WIKIPEDIA_DESC_CACHE_PREFIX, language, name, fetch_fn=find, timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT
    )


def article_by_code(code: str, name: str, language: Optional[str]) -> Optional[Dict[str, Any]]:
    """The article about the country or region with an ISO 3166 code, or None. It may have another name."""
    language = _site_language(language)

    def find():
        title = wikimedia.article_title(code, name, language)
        page = title and _page({'title': title, 'pageid': None}, language, 'extracts', exintro=1, explaintext=1)
        return {**page, 'lang': language} if page and page.get('extract') else None

    return get_or_fetch_cached(
        WIKIPEDIA_DESC_CACHE_PREFIX, language, 'code', code, name, fetch_fn=find,
        timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT,
    )


def pictures(name: str, language: Optional[str]) -> List[Dict[str, Any]]:
    """The main pictures of the articles that fit a name, the best fit first."""
    language = _site_language(language)
    pages = wikipedia.find_pages(
        name, language, 'pageimages|pageprops', piprop='original|thumbnail', pithumbsize=640, pilimit=10,
        ppprop='disambiguation',
    )
    return list(islice(filter(None, (_picture(page) for page in pages if not _is_list(page))), MAX_PICTURES))


def known_place(text: str, language: Optional[str], extra_word: bool = True) -> Optional[Dict[str, Any]]:
    """
    The well-known place a searched text means, by ``title``, ``lat`` and ``lon``, or None.

    The article with that title or that it leads to: "uconn" is the University of Connecticut. Without
    one the text may have a typing error, and with ``extra_word`` also say where it is: "colloseum rome".
    """
    text, language = text.replace('|', ' ').strip(), _site_language(language)
    # Titles tell "lax" and "LAX" apart.
    titles = [text, text.upper()] if ABBREVIATION.fullmatch(text) else [text]

    def find():
        found = wikipedia.fetch_located(titles, language)
        if not found:
            found = [
                page for page in wikipedia.search_located(text, language) if _is_misspelt(text, page['title'], extra_word)
            ]
        # Finding none is remembered too.
        return found[0] if found else {}

    try:
        return get_or_fetch_cached(
            # Letter case matters in a title.
            'wikipedia_known_place_v1', language, endpoint_cache_key(text), str(extra_word), fetch_fn=find,
            timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT,
        ) or None
    except Exception:
        logger.exception('Error looking a place up in Wikipedia')
        return None


def _is_misspelt(text: str, title: str, extra_word: bool) -> bool:
    """Whether a text is a title with typing errors, and at most one word more if that may be: a city, say."""
    words, wanted = normalize_name(text).split(), normalize_name(title.split(' (')[0]).split()
    typed = [next(iter(get_close_matches(word, words, 1, 0.8)), None) for word in wanted]
    return None not in typed and typed != wanted and len(set(words) - set(typed)) <= extra_word


def link_article(place: Place) -> None:
    """Tell a place which Wikidata item it is, when the map does not: that of its article, or of the one of its name there."""
    if place.wikidata:
        return
    try:
        if place.wikipedia:
            site, _, title = place.wikipedia.partition(':')
            place.wikidata = _item(title, _site_language(site)) if title else None
        elif place.name and place.lat is not None and not NO_SIGHTS & set(place.types):
            place.wikidata = _item_here(place)
    except Exception:
        logger.exception('Error looking for the article of a place')


def _item(title: str, site: str) -> Optional[str]:
    return get_or_fetch_cached(
        'wikipedia_item_v1', site, endpoint_cache_key(title), timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT,
        fetch_fn=lambda: wikipedia.fetch_item(title, site) or '',
    ) or None


def _item_here(place: Place) -> Optional[str]:
    articles = get_or_fetch_cached(
        'wikipedia_here_v1', str(place.lat), str(place.lon), timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT,
        fetch_fn=lambda: wikipedia.fetch_located_near(place.lat, place.lon, NAMED_WITHIN_M, 'en'),
    )
    names = [name for name in (place.name, *place.other_names) if name]

    def away_m(article):
        return distance_from(article['lat'], article['lon'], place) * 1000

    def nearest(called):
        fitting = [article for article in articles if any(called(article, name) for name in names)]
        return min(fitting, key=away_m)['wikidata'] if fitting else None

    return nearest(lambda article, name: is_named(article['title'], name)) or nearest(
        lambda article, name: is_nearly_named(article['title'], name) and away_m(article) <= ON_THE_SPOT_M
    )


def _words_after(title: str, name: str) -> Optional[Set[str]]:
    """The words a name has after a title it starts with, or None when it does not start with it."""
    if title == name:
        return set()
    # "Georgia (country)" and "Springfield, Illinois" are called Georgia and Springfield.
    start, words = (normalize_name(text).split() for text in (re.split(r' \(|, ', title)[0], name))
    return set(words[len(start):]) if start and words[:len(start)] == start else None


def _picture(page: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for kind in ('original', 'thumbnail'):
        image = page.get(kind) or {}
        # What is only on one Wikipedia, such as a logo, is not free to use.
        if wikipedia.is_valid_image_url(image.get('source')) and wikimedia.commons_file_name(image['source']):
            return {
                'source': image['source'], 'width': image.get('width'), 'height': image.get('height'),
                'title': page.get('title'), 'type': kind,
            }
    return None


def _page(candidate: Dict[str, Any], language: str, props: str, **options) -> Optional[Dict[str, Any]]:
    """A page that was found, or None when it cannot be read or only lists other pages."""
    try:
        page = wikipedia.fetch_page(
            language, candidate, f'{props}|pageprops', ppprop='disambiguation', **options
        ) or {}
    except Exception:
        logger.exception('Error fetching page %s', candidate)
        return None
    return None if _is_list(page) else page


def _is_list(page: Dict[str, Any]) -> bool:
    title = page.get('title', '').lower()
    # Wikipedia marks its lists of meanings the same way in every language.
    return 'disambiguation' in page.get('pageprops', {}) or any(kind in title for kind in LISTS)


def _site_language(language: Optional[str]) -> str:
    """The language to ask Wikipedia for. It becomes part of an address, so only a real one is taken."""
    language = (language or '').replace('_', '-').lower()
    return language if LANGUAGE.fullmatch(language) else 'en'
