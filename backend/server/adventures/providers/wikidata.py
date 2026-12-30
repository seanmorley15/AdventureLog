"""Wikidata over HTTP: which Wikipedia article is about a country or region, by its ISO 3166 code."""

from typing import Dict, Optional

import requests
from django.conf import settings


def _ask(**params) -> Dict:
    """Raises when it cannot be reached, or answers with an error."""
    response = requests.get(
        'https://www.wikidata.org/w/api.php',
        headers={'User-Agent': settings.EXTERNAL_USER_AGENT, 'Accept': 'application/json'},
        params={'format': 'json', **params},
        timeout=5,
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
    found = _ask(action='query', list='search', srsearch=f'haswbstatement:{code_property}={code}', srlimit=10)
    ids = [item['title'] for item in found.get('query', {}).get('search', [])]
    if not ids:
        return None
    site = f"{language.split('-', 1)[0]}wiki"
    items = _ask(action='wbgetentities', ids='|'.join(ids), props='claims|sitelinks', sitefilter=site)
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
