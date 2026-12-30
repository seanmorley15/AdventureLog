"""What Wikipedia says and shows, and how texts about a place are put together."""

import logging
import re
from itertools import islice
from typing import Any, Dict, List, Optional, Set

from django.conf import settings

from adventures.providers import wikimedia, wikipedia
from adventures.services.places.matching import normalize_name
from adventures.services.places.model import Place
from core.cache import get_or_fetch_cached

logger = logging.getLogger(__name__)

WIKIPEDIA_DESC_CACHE_PREFIX = 'wikipedia_desc_v2'
LANGUAGE = re.compile(r'[a-z0-9-]{2,12}')
LISTS = ('list of', 'index of', 'timeline of', 'glossary of', 'outline of')
# One word that may be short for a longer name.
ABBREVIATION = re.compile(r'[^\W\d_]{3,6}')
MIN_ARTICLE_LENGTH = 50
MAX_PICTURES = 8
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


def may_be_short(text: str) -> bool:
    """Whether a text is one word that may be short for a longer name."""
    return bool(ABBREVIATION.fullmatch(text.strip()))


def full_name(word: str, language: Optional[str]) -> Optional[str]:
    """What a short word stands for, such as "uconn", or None: the title of the article it leads to."""
    word, language = word.strip(), _site_language(language)
    if not may_be_short(word):
        return None

    def find():
        page = _page({'title': word, 'pageid': None}, language, 'info', redirects=1)
        if page is None:
            return None
        title = '' if 'missing' in page else page.get('title', '').split(' (')[0]
        # Standing for nothing is remembered too.
        return title if title.lower() != word.lower() else ''

    return get_or_fetch_cached('wikipedia_full_name_v1', language, word, fetch_fn=find, timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT) or None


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
