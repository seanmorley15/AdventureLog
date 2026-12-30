"""
Wikidata and Wikimedia Commons over HTTP: the facts about a place, its photo and who made that.

``article_title`` raises when Wikidata cannot be reached. ``fetch_entities`` and ``fetch_photos`` look
many up in one request, remember each one, and answer with what is known when a request fails.
"""

import logging
import re
from html import unescape
from typing import Any, Callable, Dict, Iterable, List, Optional
from urllib.parse import unquote

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.html import strip_tags

from core import http
from core.cache import endpoint_cache_key
from core.geo import distance_km

logger = logging.getLogger(__name__)

WIKIDATA = 'www.wikidata.org'
COMMONS = 'commons.wikimedia.org'
WIKIPEDIA = 'en.wikipedia.org'
CACHE_TIMEOUT = 60 * 60 * 24 * 30
# The most a request may ask about.
BATCH = 50
PHOTO_WIDTH = 960
# What a photo and its credit are made from.
IMAGE_INFO = {
    'iiprop': 'url|extmetadata', 'iiurlwidth': PHOTO_WIDTH, 'iiextmetadatafilter': 'Artist|LicenseShortName|LicenseUrl',
}
PHOTO_PREFIX = 'commons_photo_v1'
# How far from a point, and how many, for photos taken near it.
NEAR_M = 150
NEAR_MOST = 4
# How Wikidata says that an item is a person.
HUMAN = {'entity-type': 'item', 'numeric-id': 5, 'id': 'Q5'}
# Sites named like a Wikipedia that are not one.
NOT_A_LANGUAGE = {'commonswiki', 'specieswiki', 'metawiki', 'mediawikiwiki', 'wikidatawiki', 'sourceswiki'}
PAUSE_KEY = 'wikimedia_pause'
# A file on Commons, which is free to use. The other Wikipedias also hold files that are not.
COMMONS_FILE = re.compile(
    r'https?://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]+)'
    r'|https?://commons\.wikimedia\.org/wiki/(?:File:|Special:FilePath/|Special:Redirect/file/)([^/?#]+)'
)


def _ask(host: str, **params) -> Dict:
    """Raises when it cannot be reached, or answers with an error."""
    # A POST, as fifty names in another script are too long for an address.
    response = http.post(
        f'https://{host}/w/api.php',
        headers={'User-Agent': settings.EXTERNAL_USER_AGENT, 'Accept': 'application/json'},
        data={'format': 'json', **params},
        timeout=(2, 4),
    )
    response.raise_for_status()
    answer = response.json()
    if 'error' in answer:
        raise ValueError(answer['error'])
    return answer


def article_title(code: str, name: str, language: str) -> Optional[str]:
    """
    The title of the article about a country (``GE``) or region (``US-GA``) in a language's Wikipedia, or None.

    A few codes are on several items. Then it is the one of that name, or none.
    """
    code_property = 'P300' if '-' in code else 'P297'
    found = _ask(WIKIDATA, action='query', list='search', srsearch=f'haswbstatement:{code_property}={code}', srlimit=10)
    ids = [item['title'] for item in found.get('query', {}).get('search', [])]
    if not ids:
        return None
    site = f"{language.split('-', 1)[0]}wiki"
    items = _ask(WIKIDATA, action='wbgetentities', ids='|'.join(ids), props='claims|sitelinks', sitefilter=site)
    now, before = set(), set()
    for item in items.get('entities', {}).values():
        title = (item.get('sitelinks') or {}).get(site, {}).get('title')
        for claim in (item.get('claims') or {}).get(code_property, []):
            if claim['mainsnak'].get('datavalue', {}).get('value') != code:
                continue
            if title == name:
                return title
            if claim.get('rank') != 'deprecated':
                # With an end date (P582), the item has another code now. The old one still tells
                # which item is meant, unless it was passed on.
                (before if 'P582' in claim.get('qualifiers', {}) else now).add(title)
    titles = now or before
    return titles.pop() if len(titles) == 1 else None


def fetch_entities(ids: Iterable[str]) -> Dict[str, Dict]:
    """
    What Wikidata knows about places, by id: the file name of an ``image`` (or that of the article), a ``website``, and in which
    Wikipedias they have an article (``articles``: the title by language).
    """
    def fetch(batch):
        items = _ask(WIKIDATA, action='wbgetentities', ids='|'.join(batch), props='claims|sitelinks')['entities']
        # An item that was merged into another answers under the id that was asked for.
        return {id: _facts(items[id]) for id in batch if id in items}

    # One id that is written wrong makes Wikidata refuse the whole request.
    known = _fetch_many('wikidata_entity_v3', [id for id in ids if re.fullmatch(r'Q[1-9][0-9]{0,8}', id)], fetch)
    titles = [fact['articles']['en'] for fact in known.values() if not fact['image'] and 'en' in fact['articles']]
    lead = _fetch_many('wikipedia_lead_photo_v1', titles, _lead_photos)
    return {id: {**fact, 'image': fact['image'] or lead.get(fact['articles'].get('en')) or None} for id, fact in known.items()}


def _lead_photos(titles: List[str]) -> Dict[str, str]:
    """The file names of the photos English articles open with, by title, or ''. Those free to use, and no maps or logos."""
    answer = _ask(
        WIKIPEDIA, action='query', formatversion=2, titles='|'.join(titles), prop='pageimages', piprop='name|original',
        pilimit=BATCH, pilicense='free',
    )
    photos = {page['title']: commons_file_name(page.get('original', {}).get('source')) for page in answer['query']['pages']}
    return {title: name if name and name.lower().endswith(('.jpg', '.jpeg')) else '' for title, name in photos.items()}


def _facts(item: Dict) -> Dict:
    # A library linked to the poet it is named after: his portrait and fame are not the library's.
    if _value(item, 'P31') == HUMAN:
        item = {}
    return {
        'image': _value(item, 'P18'),
        'website': _value(item, 'P856'),
        'articles': {
            site.removesuffix('wiki'): link['title'] for site, link in (item.get('sitelinks') or {}).items()
            if site.endswith('wiki') and site not in NOT_A_LANGUAGE
        },
    }


def _value(item: Dict, property: str) -> Optional[str]:
    """The best value an item has for a property."""
    claims = [
        claim for claim in (item.get('claims') or {}).get(property, [])
        if claim.get('rank') != 'deprecated' and 'datavalue' in claim['mainsnak']
        # With an end date it was once true: the website of an earlier owner.
        and 'P582' not in claim.get('qualifiers', {})
    ]
    claims.sort(key=lambda claim: claim.get('rank') != 'preferred')
    return claims[0]['mainsnak']['datavalue']['value'] if claims else None


def fetch_photos(file_names: Iterable[str]) -> Dict[str, Dict]:
    """
    Photos on Commons by file name: the ``url`` of a copy that fits a screen, and the ``credit`` its
    license asks to show. A file without a license is left out.
    """
    def fetch(batch):
        answer = _ask(
            COMMONS, action='query', formatversion=2, redirects=1, titles='|'.join(f'File:{name}' for name in batch),
            prop='imageinfo', **IMAGE_INFO,
        )['query']
        pages = {page['title']: page for page in answer.get('pages', [])}
        renamed = {row['from']: row['to'] for row in answer.get('normalized', []) + answer.get('redirects', [])}

        def page(title):
            for _ in range(2):  # written another way, then moved
                title = renamed.get(title, title)
            return pages.get(title, {})

        found = {name: page(f'File:{name}') for name in batch}
        # One it says nothing about is asked for again next time.
        return {
            name: _photo(page) for name, page in found.items()
            if page.get('imageinfo') or 'missing' in page or 'invalid' in page
        }

    # A | in a name would make it two.
    photos = _fetch_many(PHOTO_PREFIX, [name for name in file_names if '|' not in name], fetch)
    return {name: photo for name, photo in photos.items() if photo}


def fetch_photos_near(lat: float, lon: float) -> List[Dict]:
    """
    The photos on Commons taken closest to a point, like those of ``fetch_photos`` with their ``title``.
    Not necessarily of what is there.
    """
    def fetch(points):
        answer = _ask(
            COMMONS, action='query', formatversion=2, generator='geosearch', ggscoord=f'{lat}|{lon}',
            ggsradius=NEAR_M, ggsnamespace=6, ggslimit=BATCH, prop='coordinates|imageinfo', colimit=BATCH, **IMAGE_INFO,
        )
        pages = [
            page for page in answer.get('query', {}).get('pages', [])
            # Maps and drawings have a position as well.
            if page.get('coordinates') and page['title'].lower().endswith(('.jpg', '.jpeg')) and _photo(page)
        ]
        pages.sort(key=lambda page: distance_km(lat, lon, page['coordinates'][0]['lat'], page['coordinates'][0]['lon']))
        photos = {page['title'].removeprefix('File:'): _photo(page) for page in pages[:NEAR_MOST]}
        # Saving one asks for its credit.
        cache.set_many({_key(PHOTO_PREFIX, name): photo for name, photo in photos.items()}, CACHE_TIMEOUT)
        return {point: [{'title': name.rsplit('.', 1)[0], **photo} for name, photo in photos.items()] for point in points}

    lat, lon = round(lat, 4), round(lon, 4)
    point = f'{lat},{lon}'
    return _fetch_many('commons_near_v1', [point], fetch).get(point, [])


def _photo(page: Dict) -> Dict:
    info = (page.get('imageinfo') or [{}])[0]
    about = {name: field.get('value') or '' for name, field in (info.get('extmetadata') or {}).items()}
    license = _plain(about.get('LicenseShortName', ''))
    if not license or not info.get('thumburl'):
        return {}
    license_url = about.get('LicenseUrl', '')
    return {
        # Without the tracking Commons adds.
        'url': info['thumburl'].split('?')[0],
        'credit': {
            'author': _plain(about.get('Artist', '')),
            'license': license,
            'license_url': license_url if license_url.startswith(('https://', 'http://')) else '',
            'page_url': info['descriptionurl'].split('?')[0],
        },
    }


def _plain(html: str) -> str:
    return ' '.join(unescape(strip_tags(html)).split())[:200]


def commons_file_name(url: Optional[str]) -> Optional[str]:
    """The name of the Commons file a web address shows, or None when it is not on Commons."""
    found = COMMONS_FILE.match(url or '')
    return unquote(found[1] or found[2]).replace('_', ' ') if found else None


def _fetch_many(prefix: str, names: Iterable[str], fetch: Callable[[List[str]], Dict[str, Any]]) -> Dict[str, Any]:
    """
    What is remembered, and the rest from ``fetch``. When that fails the rest is missing, and Wikimedia
    is left alone for a while: whoever is waiting for the places does not wait for it again.
    """
    keys = {name: _key(prefix, name) for name in dict.fromkeys(names)}
    remembered = cache.get_many(keys.values())
    known = {name: remembered[key] for name, key in keys.items() if key in remembered}
    missing = [name for name in keys if name not in known]
    for start in range(0, len(missing), BATCH):
        if is_paused():
            break
        try:
            found = fetch(missing[start:start + BATCH])
        except (requests.exceptions.RequestException, ValueError, LookupError, TypeError, AttributeError) as error:
            response = getattr(error, 'response', None)
            wait = response.headers.get('Retry-After', '') if response is not None else ''
            cache.set(PAUSE_KEY, True, min(int(wait), 3600) if wait.isdigit() and int(wait) else 60)
            logger.warning('Wikimedia could not be asked: %s', type(error).__name__)
            break
        cache.set_many({keys[name]: value for name, value in found.items()}, CACHE_TIMEOUT)
        known.update(found)
    return known


def _key(prefix: str, name: str) -> str:
    # Hashed, as the letter case of a file name matters.
    return f'{prefix}:{endpoint_cache_key(name)}'


def is_paused() -> bool:
    """Whether Wikimedia is being left alone after a failure, so that nothing new can be looked up."""
    return bool(cache.get(PAUSE_KEY))
