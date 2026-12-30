"""Wikipedia over HTTP.

Two APIs, kept separate because they behave differently:

* ``fetch_summary`` - the REST page-summary endpoint. Quiet: any failure is just "no summary".
* ``find_pages`` and ``fetch_page`` - the MediaWiki action API (search, page extracts, page images).
  Raise on HTTP errors; callers decide what to skip.
"""

from difflib import SequenceMatcher
from typing import Dict, List, Optional
from urllib.parse import quote

import requests
from django.conf import settings

from core import http
from core.cache import endpoint_cache_key, get_or_fetch_cached
from core.results import ProviderResult

WIKIPEDIA_SUMMARY_CACHE_PREFIX = 'wikipedia_summary_v1'
WIKIPEDIA_SUMMARY_CACHE_TIMEOUT = getattr(settings, 'WIKIPEDIA_SUMMARY_CACHE_TIMEOUT', 60 * 60 * 24 * 7)


def fetch_summary(query: str, language: str = "en", exact: bool = False) -> ProviderResult[Optional[str]]:
    """The first paragraph of an article. ``exact`` never takes "Springfield" for "Springfield, Illinois"."""
    normalized_query = (query or "").strip()
    if not normalized_query:
        return ProviderResult(error="Missing query")

    # Wikipedia hosts only accept a primary subtag ("en", not "en-US" or "pt_BR").
    normalized_language = (
        (language or "en").strip().lower().replace("_", "-").split("-", 1)[0] or "en"
    )

    def fetch() -> Optional[str]:
        return _fetch_summary_uncached(normalized_query, normalized_language, exact)

    cached = get_or_fetch_cached(
        WIKIPEDIA_SUMMARY_CACHE_PREFIX,
        normalized_language,
        # Two articles may differ only in letter case, which other keys ignore.
        endpoint_cache_key(normalized_query) if exact else normalized_query,
        fetch_fn=fetch,
        timeout=WIKIPEDIA_SUMMARY_CACHE_TIMEOUT,
    )
    if cached:
        return ProviderResult(data=cached)
    return ProviderResult(data=None)


def _fetch_summary_uncached(query: str, language: str, exact: bool) -> Optional[str]:
    candidates = [query]
    if "," in query and not exact:
        head = query.split(",")[0].strip()
        if head and head not in candidates:
            candidates.append(head)

    for candidate in candidates:
        try:
            encoded_query = quote(candidate, safe="")
            url = f"https://{language}.wikipedia.org/api/rest_v1/page/summary/{encoded_query}"
            response = http.get(
                url,
                headers={"User-Agent": settings.EXTERNAL_USER_AGENT},
                timeout=(2, 5),
            )
            if response.status_code != 200:
                continue

            data = response.json() or {}
            if data.get("type") == "disambiguation":
                continue

            extract = (data.get("extract") or "").strip()
            if extract and (exact or len(extract) >= 120):
                return extract
        except requests.exceptions.RequestException:
            continue

    return None


def _action_api(language: str, **params) -> Dict:
    """What the MediaWiki action API answers a query with. Raises when it cannot be reached, or refuses."""
    response = http.get(
        f"https://{language.split('-', 1)[0]}.wikipedia.org/w/api.php",
        headers={
            'User-Agent': settings.EXTERNAL_USER_AGENT, 'Accept-Language': language, 'Accept': 'application/json',
        },
        params={'origin': '*', 'action': 'query', 'format': 'json', **params},
        timeout=(2, 5),
    )
    response.raise_for_status()
    answer = response.json()
    # Such as when too much was asked. Taken for an empty answer, it would be remembered.
    if 'error' in answer:
        raise ValueError(answer['error'])
    return answer.get('query', {})


def find_pages(term: str, language: str, props: Optional[str] = None, **options) -> List[Dict]:
    """
    Up to ten pages a search finds, by title and pageid, those with the most alike titles first.

    With ``props``, those come along in the same request.
    """
    if not term:
        return []
    wanted = term.lower()

    def likeness(result):
        title = result['title'].lower()
        return (
            title == wanted,
            title.startswith(wanted),
            not ('disambiguation' in title or '(disambig' in title),
            not any(kind in title for kind in ('list of', 'index of', 'timeline of')),
            SequenceMatcher(None, wanted, title).ratio(),
            result.get('score') or 0,
        )

    if props:
        answer = _action_api(
            language, generator='search', gsrsearch=term, gsrlimit=10, gsrwhat='text', prop=props, **options
        )
        results = (answer.get('pages') or {}).values()
    else:
        results = _action_api(language, list='search', srsearch=term, srlimit=10, srwhat='text', utf8=1).get('search', [])
    pages = {}
    for result in sorted((r for r in results if r.get('title')), key=likeness, reverse=True):
        pages.setdefault(result['title'].lower(), {**(result if props else {}), 'title': result['title'], 'pageid': result.get('pageid')})
    # A page of exactly that name may exist without being found.
    pages.setdefault(wanted, {'title': term, 'pageid': None})
    return list(pages.values())


def fetch_page(language: str, page: Dict, props: str, **options) -> Optional[Dict]:
    """The ``props`` of a page from ``find_pages``."""
    which = {'pageids': page['pageid']} if page['pageid'] else {'titles': page['title']}
    pages = _action_api(language, prop=props, **which, **options).get('pages') or {}
    found = pages.get(str(page['pageid'])) or next(iter(pages.values()), None)
    return found and {'title': page['title'], **found}


def fetch_located(titles: List[str], language: str) -> List[Dict]:
    """The articles with these titles, or that they lead to, which are at a place."""
    return _located(_action_api(language, titles='|'.join(titles), redirects=1, **_LOCATED))


def fetch_item(title: str, language: str) -> Optional[str]:
    """The id of the Wikidata item an article is about. One section of an article is about something else."""
    if '#' in title:
        return None
    answer = _action_api(language, titles=title, redirects=1, prop='pageprops', ppprop='wikibase_item')
    if any('tofragment' in redirect for redirect in answer.get('redirects', [])):
        return None
    pages = answer.get('pages') or {}
    return next((page.get('pageprops', {}).get('wikibase_item') for page in pages.values()), None)


def search_located(term: str, language: str) -> List[Dict]:
    """The best three articles a search finds, those of them that are at a place."""
    return _located(_action_api(language, generator='search', gsrsearch=term, gsrlimit=3, **_LOCATED))


def fetch_located_near(lat: float, lon: float, radius_m: int, language: str) -> List[Dict]:
    """The articles about something around a point."""
    return _located(_action_api(
        language, generator='geosearch', ggscoord=f'{lat}|{lon}', ggsradius=radius_m, ggslimit=500, **_LOCATED,
    ))


_LOCATED = {'prop': 'coordinates|pageprops', 'ppprop': 'wikibase_item|disambiguation', 'colimit': 'max'}


def _located(answer: Dict) -> List[Dict]:
    pages = sorted((answer.get('pages') or {}).values(), key=lambda page: page.get('index', 0))
    return [
        {
            'title': page['title'], 'lat': page['coordinates'][0]['lat'], 'lon': page['coordinates'][0]['lon'],
            'wikidata': page.get('pageprops', {}).get('wikibase_item'),
        }
        for page in pages if page.get('coordinates') and 'disambiguation' not in page.get('pageprops', {})
    ]


def is_valid_image_url(url: Optional[str]) -> bool:
    """Whether an address is that of a picture that can be imported, going by its name. An SVG is not."""
    url = (url or '').lower()
    return '.svg' not in url and any(ending in url for ending in ('.jpg', '.jpeg', '.png', '.webp', '.gif'))
