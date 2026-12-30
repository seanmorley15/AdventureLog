"""What Wikipedia says and shows, and how texts about a place are put together."""

import logging
import re
from itertools import islice
from typing import Any, Dict, Iterator, List, Optional

from django.conf import settings

from adventures.providers import wikipedia
from adventures.services.places.model import Place
from core.cache import get_or_fetch_cached

logger = logging.getLogger(__name__)

WIKIPEDIA_DESC_CACHE_PREFIX = 'wikipedia_desc_v1'
LANGUAGE = re.compile(r'[a-z0-9-]{2,12}')
LISTS = ('list of', 'index of', 'timeline of', 'glossary of', 'outline of')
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

    Only an article of that very name counts. The best ``article`` a search finds is, for a small
    place, often about something else.
    """
    if len(place.description or '') >= LONG_ENOUGH:
        return
    summary = wikipedia.fetch_summary(name or place.name or '', language=language).data
    if summary:
        place.description = add_section(place.description, 'Background', summary)
        place.description_source = '+'.join(filter(None, (place.description_source, 'wikipedia')))


def article(name: str, language: Optional[str]) -> Optional[Dict[str, Any]]:
    """The article that fits a name best, with its introduction as ``extract``, or None."""
    language = _site_language(language)

    def find():
        for page in _articles(name, language, 'extracts', exintro=1, explaintext=1):
            if len((page.get('extract') or '').strip()) >= MIN_ARTICLE_LENGTH:
                return {**page, 'lang': language}
        return None

    return get_or_fetch_cached(
        WIKIPEDIA_DESC_CACHE_PREFIX, language, name, fetch_fn=find, timeout=settings.WIKIPEDIA_DESC_CACHE_TIMEOUT
    )


def pictures(name: str, language: Optional[str]) -> List[Dict[str, Any]]:
    """The main pictures of the articles that fit a name, the best fit first."""
    pages = _articles(name, _site_language(language), 'pageimages', piprop='original|thumbnail', pithumbsize=640)
    return list(islice(filter(None, map(_picture, pages)), MAX_PICTURES))


def _picture(page: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for kind in ('original', 'thumbnail'):
        image = page.get(kind) or {}
        if wikipedia.is_valid_image_url(image.get('source')):
            return {
                'source': image['source'], 'width': image.get('width'), 'height': image.get('height'),
                'title': page.get('title'), 'type': kind,
            }
    return None


def _articles(name: str, language: str, props: str, **options) -> Iterator[Dict[str, Any]]:
    """The pages that fit a name, the best first, without those that only list other pages."""
    for candidate in wikipedia.find_pages(name, language):
        try:
            page = wikipedia.fetch_page(language, candidate, f'{props}|categories', **options)
        except Exception:
            logger.exception('Error fetching page %s', candidate)
            continue
        if page and not _lists_other_pages(page):
            yield page


def _lists_other_pages(page: Dict[str, Any]) -> bool:
    title = page.get('title', '').lower()
    categories = ' '.join(category.get('title', '').lower() for category in page.get('categories', []))
    return 'disambig' in categories or '(disambiguation)' in title or any(kind in title for kind in LISTS)


def _site_language(language: Optional[str]) -> str:
    """The language to ask Wikipedia for. It becomes part of an address, so only a real one is taken."""
    language = (language or '').replace('_', '-').lower()
    return language if LANGUAGE.fullmatch(language) else 'en'
