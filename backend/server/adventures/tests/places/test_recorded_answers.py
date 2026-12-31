"""
Recorded answers of the place lookups.

Outside services are replaced at the network itself (``requests`` and DNS), with the payloads in
``recorded/payloads.json``. Each case calls the real API and compares the answer, and the requests
made for it, with ``recorded/answers.json``. Nothing here names an app module, so the answers
still hold after code moves.

After an intended change, record again and read the diff:

    RECORD_ANSWERS=1 python manage.py test adventures.tests.places.test_recorded_answers
"""

import base64
import difflib
import hashlib
import itertools
import json
import os
import re
import socket
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.test import override_settings
from rest_framework.test import APITestCase

from core.geo import make_point
from core.testing import make_user
from jobs.testing import run_pending_jobs
from worldtravel.models import City, Country, Region

RECORDED = Path(__file__).parent / 'recorded'
PAYLOADS = json.loads((RECORDED / 'payloads.json').read_text())
ANSWERS = RECORDED / 'answers.json'

# Which payload each outside address answers with, unless a case says otherwise.
SERVICES = {
    ('POST', 'places.googleapis.com', '/v1/places:searchText'): 'google_search',
    ('GET', 'places.googleapis.com', '/v1/places/gLouvre'): 'google_details',
    ('GET', 'places.googleapis.com', '/v1/places/gWeak'): 'google_details',
    ('POST', 'places.googleapis.com', '/v1/places:searchNearby'): 'google_nearby',
    ('GET', 'places.googleapis.com', '/v1/places/gLouvre/photos/p0/media'): 'google_photo',
    ('GET', 'lh3.googleusercontent.com', '/louvre'): 'picture',
    ('GET', 'maps.googleapis.com', '/maps/api/geocode/json'): 'google_geocode',
    ('GET', 'maps.googleapis.com', '/maps/api/place/nearbysearch/json'): 'google_legacy',
    ('GET', 'nominatim.openstreetmap.org', '/search'): 'nominatim_search',
    ('GET', 'nominatim.openstreetmap.org', '/reverse'): 'nominatim_reverse',
    ('POST', 'overpass-api.de', '/api/interpreter'): 'overpass',
    ('POST', 'lz4.overpass-api.de', '/api/interpreter'): 'overpass',
    ('POST', 'overpass.kumi.systems', '/api/interpreter'): 'overpass',
    ('GET', 'en.wikipedia.org', '/api/rest_v1/page/summary/Louvre%20Museum'): 'wikipedia',
    ('GET', 'de.wikipedia.org', '/api/rest_v1/page/summary/Louvre%20Museum'): 'wikipedia',
    ('GET', 'en.wikipedia.org', '/w/api.php'): 'wiki',
    ('GET', 'de.wikipedia.org', '/w/api.php'): 'wiki',
    ('POST', 'www.wikidata.org', '/w/api.php'): 'wikidata',
    ('POST', 'commons.wikimedia.org', '/w/api.php'): 'commons',
}

# A case's answer for a service is another payload's name, an HTTP status, 'timeout' or 'html'.
GOOGLE_DOWN = dict.fromkeys(
    ('google_search', 'google_details', 'google_nearby', 'google_at', 'google_geocode'), 500
)
ALL_DOWN = {
    **GOOGLE_DOWN,
    'google_legacy': 500, 'nominatim_search': 'html', 'nominatim_reverse': 500, 'overpass': 500,
    'wikipedia': 'timeout', 'wikidata_places': 500, 'commons': 500,
}
NOTHING_THERE = {'google_geocode': 'google_geocode_nothing', 'nominatim_reverse': 'nominatim_reverse_nothing'}

SPOT = {'lat': 48.8606, 'lon': 2.3376}
PHOTO = '/api/places/photo/?name=places%2FgLouvre%2Fphotos%2Fp0&size=800'
SAVE = '/api/locations/'
PIN = {'name': 'Louvre Museum', 'latitude': 48.8606, 'longitude': 2.3376, 'place_id': 'gLouvre'}


def search(q, **params):
    return ('get', '/api/places/search/', {'q': q, **params})


def details(**params):
    return ('get', '/api/places/details/', {'place_id': 'gLouvre', **params})


def reverse(**params):
    return ('get', '/api/places/reverse/', {**SPOT, **params})


def nearby(category='culture', **params):
    return ('get', '/api/recommendations/', {**SPOT, 'category': category, **params})


def describe(**params):
    return ('get', '/api/places/description/', {'name': 'Louvre Museum', **params})


def images(**params):
    return ('get', '/api/places/images/', {'name': 'Louvre Museum', **params})


def quick_add(kind='locations', **payload):
    return ('post', f'/api/{kind}/quick-add/', {**PIN, **payload})


def save():
    """Saves a location, then runs the job that looks its area up in the background."""
    return ('post', SAVE, {'name': 'Louvre Museum', 'latitude': 48.8606, 'longitude': 2.3376})


# name: (call, Google key set, answers that differ from the usual)
CASES = {
    'search_google_enough': (search('louvre'), True, {}),
    'search_google_sparse': (search('louvre'), True, {'google_search': 'google_search_sparse'}),
    'search_mixed': (search('louvre'), True, {'google_search': 'google_search_weak'}),
    'search_mixed_on_scores': (search('louvre'), True, {'google_search': 'google_search_middling'}),
    'search_google_unrelated': (search('louvre'), True, {'google_search': 'google_search_unrelated'}),
    'search_google_nothing': (search('louvre'), True, {'google_search': 'google_search_none'}),
    'search_coordinates': (search('48.8606, 2.3376'), True, {}),
    'search_osm_only': (search('louvre', lang='de'), False, {}),
    'search_google_down': (search('louvre'), True, {'google_search': 500}),
    'search_google_timeout': (search('louvre'), True, {'google_search': 'timeout'}),
    'search_all_down': (search('louvre'), True, ALL_DOWN),
    'details_google_enough': (details(), True, {}),
    'details_google_and_wikipedia': (details(lang='de'), True, {'google_details': 'google_details_brief'}),
    'details_google_without_wikipedia': (
        details(), True, {'google_details': 'google_details_brief', 'wikipedia': 404}
    ),
    # A hotel or a station may be called like the sight next to it.
    'details_google_hotel': (details(), True, {'google_details': 'google_details_short'}),
    'details_google_station': (details(), True, {'google_details': 'google_details_station'}),
    'details_no_google': (details(), False, {}),
    'details_google_down': (details(), True, {'google_details': 500}),
    'details_all_down': (details(), True, ALL_DOWN),
    'reverse_google_and_osm': (reverse(), True, {}),
    'reverse_google_searches_for_the_name': (reverse(), True, {'google_at': 'google_at_other'}),
    'reverse_on_a_street': (
        reverse(), True, {'nominatim_reverse': 'nominatim_reverse_street', 'google_at': 'google_at_other'}
    ),
    'reverse_google_only': (reverse(), True, {'nominatim_reverse': 500}),
    'reverse_osm_only': (reverse(lang='de'), False, {}),
    'reverse_osm_asks_local_names': (reverse(), False, {'nominatim_reverse': 'nominatim_reverse_no_city'}),
    'reverse_google_down': (reverse(), True, GOOGLE_DOWN),
    'reverse_all_down': (reverse(), True, ALL_DOWN),
    'nearby_google_enough': (nearby(), True, {}),
    'nearby_google_sparse': (nearby(), True, {'google_nearby': 'google_nearby_sparse'}),
    'nearby_google_sparse_osm_down': (
        nearby(), True, {'google_nearby': 'google_nearby_sparse', 'overpass': 500}
    ),
    'nearby_osm_only': (nearby('tourism', radius=20000, lang='de'), False, {}),
    'nearby_osm_source': (nearby(sources='osm', limit=3), True, {}),
    'nearby_google_source': (nearby(sources='google'), True, {'google_nearby': 'google_nearby_sparse'}),
    'nearby_google_source_without_key': (nearby(sources='google'), False, {}),
    'nearby_google_down': (nearby(), True, {'google_nearby': 500}),
    'nearby_google_refuses_uses_legacy': (nearby(), True, {'google_nearby': 400}),
    'nearby_all_down': (nearby(), True, ALL_DOWN),
    'nearby_nothing_found': (
        nearby(), True, {'google_nearby': 'google_search_none', 'overpass': 'overpass_empty'}
    ),
    'nearby_by_location_name': (
        ('get', '/api/recommendations/', {'location': 'louvre', 'category': 'culture'}), True, {}
    ),
    # One rule each, on both sides of its limit.
    'nearby_google_seven_is_too_few': (nearby(), True, {'google_nearby': 'google_nearby_seven'}),
    'nearby_google_eight_is_enough': (nearby(), True, {'google_nearby': 'google_nearby_eight'}),
    'nearby_which_places_are_the_same': (
        nearby(), True, {'google_nearby': 'google_nearby_pairs', 'overpass': 'overpass_pairs'}
    ),
    'nearby_google_in_german': (nearby(lang='de'), True, {}),
    'nearby_osm_only_all_mirrors_down': (nearby(), False, {'overpass': 500}),
    'search_google_two_is_too_few': (search('louvre'), True, {'google_search': 'google_search_two'}),
    'search_google_three_is_enough': (search('louvre'), True, {'google_search': 'google_search_three'}),
    'search_scores_close_enough_to_mix': (search('louvre'), True, {'google_search': 'google_search_gap12'}),
    'search_scores_too_far_to_mix': (search('louvre'), True, {'google_search': 'google_search_gap20'}),
    'reverse_osm_knows_the_city': (reverse(), True, {'google_geocode': 'google_geocode_no_city'}),
    'reverse_local_names_find_the_city': (
        reverse(), False,
        {'nominatim_reverse': 'nominatim_reverse_no_city', 'nominatim_reverse_local': 'nominatim_reverse'},
    ),
    'reverse_google_in_german': (reverse(lang='de'), True, {}),
    'reverse_namesake_too_far': (reverse(), True, {'google_at': 'google_far', 'google_search': 'google_far'}),
    'reverse_clicked_outside_the_place': (
        reverse(), True, {'nominatim_reverse': 'nominatim_reverse_elsewhere', 'google_at': 'google_at_other'}
    ),
    'description_wikipedia': (describe(), False, {}),
    'description_wikipedia_in_german': (describe(lang='de'), False, {}),
    'description_wikipedia_not_found': (
        describe(), False, {'wiki_search': 'wiki_search_none', 'wiki_page': 'wiki_page_none'}
    ),
    'description_wikipedia_down': (describe(), False, {'wiki_search': 500}),
    'description_google_by_id': (describe(source='google', place_id='gLouvre'), True, {}),
    'description_google_by_name': (describe(source='google'), True, {}),
    'description_google_by_name_reads_details': (
        describe(source='google'), True, {'google_search': 'google_search_bare'}
    ),
    'description_google_not_found': (describe(source='google'), True, {'google_search': 'google_search_none'}),
    'description_google_down': (describe(source='google', place_id='gLouvre'), True, GOOGLE_DOWN),
    'description_google_without_key': (describe(source='google'), False, {}),
    'images_found': (images(), False, {}),
    'images_in_german': (images(lang='de'), False, {}),
    'images_none': (images(), False, {'wiki_search': 'wiki_search_none', 'wiki_images': 'wiki_page_none'}),
    'images_down': (images(), False, {'wiki_search': 500}),
    'quick_add_google': (quick_add(), True, {}),
    'quick_add_osm_only': (quick_add(place_id=None), False, {}),
    'quick_add_google_short_details': (quick_add(), True, {'google_details': 'google_details_short'}),
    'quick_add_google_down': (quick_add(), True, GOOGLE_DOWN),
    'quick_add_all_down': (quick_add(), True, ALL_DOWN),
    'quick_add_photo': (quick_add(photos=[PHOTO]), True, {}),
    'quick_add_photo_down': (quick_add(photos=[PHOTO]), True, {'google_photo': 500}),
    'quick_add_lodging_google': (quick_add('lodgings'), True, {'google_details': 'google_details_short'}),
    'quick_add_lodging_osm_only': (quick_add('lodgings', place_id=None), False, {}),
    'saved_google': (save(), True, {}),
    'saved_osm_knows_the_city': (save(), True, {'google_geocode': 'google_geocode_no_city'}),
    'saved_osm_only': (save(), False, {}),
    'saved_nothing_there': (save(), True, NOTHING_THERE),
    'saved_all_down': (save(), True, ALL_DOWN),
    'reverse_nothing_there': (reverse(), True, NOTHING_THERE),
    'reverse_google_nothing_osm_down': (
        reverse(), True, {'google_geocode': 'google_geocode_nothing', 'nominatim_reverse': 500}
    ),
    'reverse_local_names_fail': (
        reverse(), False, {'nominatim_reverse': 'nominatim_reverse_no_city', 'nominatim_reverse_local': 500}
    ),
    'description_wikipedia_first_page_too_short': (describe(), False, {'wiki_page': 'wiki_page_short'}),
    'description_wikipedia_only_lists': (describe(), False, {'wiki_page': 'wiki_page_only_lists'}),
    'description_wikipedia_page_down': (describe(), False, {'wiki_page': 500}),
    'description_google_by_id_says_nothing': (
        describe(source='google', place_id='gLouvre'), True, {'google_details': 'google_details_silent'}
    ),
    'description_google_best_of_several': (
        describe(source='google'), True, {'google_search': 'google_search_several'}
    ),
    'description_google_two_of_one_name': (
        describe(source='google'), True, {'google_search': 'google_search_namesakes'}
    ),
    'description_by_code_country': (describe(name='Georgia', code='GE'), False, {}),
    'description_by_code_region': (
        describe(name='Georgia', code='US-GA'), False, {'wikidata_items': 'wikidata_items_region'}
    ),
    'description_by_an_old_code': (
        describe(name='Odisha', code='GE'), False, {'wikidata_items': 'wikidata_items_renamed'}
    ),
    'description_by_code_unknown': (
        describe(name='Georgia', code='GE'), False, {'wikidata_search': 'wiki_search_none'}
    ),
    'description_by_code_wikidata_down': (describe(name='Georgia', code='GE'), False, {'wikidata_search': 500}),
    'images_page_down': (images(), False, {'wiki_images': 500}),
}

_UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
_TIME = re.compile(r'^\d{4}-\d{2}-\d{2}(T[\d:.]+(Z|[+-][\d:]+)?)?$')


def stable(value):
    """The answer without what differs on every run: ids and times."""
    if isinstance(value, dict):
        return {key: stable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [stable(item) for item in value]
    if isinstance(value, str):
        return '<time>' if _TIME.match(value) else _UUID.sub('<uuid>', value)
    return value


class Network:
    """Stands in for the internet, and keeps what was asked of it."""

    def __init__(self, answers):
        self.answers = answers
        self.requests = []
        self.unexpected = []

    def resolve(self, host, port, *args, **kwargs):
        if host not in {known for _, known, _ in SERVICES}:
            self.unexpected.append(f'DNS {host}')
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', port or 0))]

    def request(self, session, method, url, params=None, data=None, headers=None, json=None, timeout=None, **kwargs):
        method, parts, headers = method.upper(), urlsplit(url), headers or {}
        address = (method, parts.hostname, parts.path)
        sent = {**dict(parse_qsl(parts.query)), **(params or {}), **(data or {}), **(json or {})}
        asked = {'request': f'{method} {parts.scheme}://{parts.netloc}{parts.path}'}
        if sent:
            asked['sent'] = dict(sorted(sent.items()))
        if 'Accept-Language' in headers:
            asked['language'] = headers['Accept-Language']
        if any(name in parts.hostname for name in ('nominatim', 'overpass', 'wiki')):
            asked['our_user_agent'] = headers.get('User-Agent') == settings.EXTERNAL_USER_AGENT
        if 'X-Goog-FieldMask' in headers:
            asked['fields'] = hashlib.sha256(headers['X-Goog-FieldMask'].encode()).hexdigest()[:8]
        # Overpass gets what is left of its time budget, so whole seconds.
        asked['timeout'] = [round(t) for t in timeout] if isinstance(timeout, tuple) else timeout
        self.requests.append(asked)

        service = SERVICES.get(address)
        if service is None:
            self.unexpected.append(asked['request'])
            raise requests.exceptions.ConnectionError('unexpected request')
        # The place at a point uses Google's nearby address too, with no types.
        if service == 'google_nearby' and 'includedTypes' not in sent:
            service = 'google_at'
        # Wikipedia has one address for searching, reading a page and finding its picture.
        elif service == 'wiki':
            kind = 'near' if sent.get('generator') == 'geosearch' else 'search' if 'list' in sent else 'images' if 'pageimages' in sent['prop'] else 'page'
            service = f'wiki_{kind}'
        elif service == 'wikidata':
            # One country or region is looked up in one Wikipedia, and many places in all.
            kind = 'search' if 'list' in sent else 'items' if 'sitefilter' in sent else 'places'
            service = f'wikidata_{kind}'
        answer = self.answers.get(service, service)
        # Without a language, Nominatim answers with the names used locally: by default, the same ones.
        if service == 'nominatim_reverse' and 'Accept-Language' not in headers:
            answer = self.answers.get('nominatim_reverse_local', answer)
        if answer == 'timeout':
            raise requests.exceptions.ReadTimeout('timed out')
        response = requests.Response()
        response.url = url
        response.status_code = answer if isinstance(answer, int) else 200
        if answer == 'html' or isinstance(answer, int):
            response._content = b'<html>no</html>'
        elif answer == 'picture':
            response._content = base64.b64decode(PAYLOADS[answer])
            response.headers['Content-Type'] = 'image/png'
        else:
            response._content = _dumps(PAYLOADS[answer]).encode()
        return response


def _dumps(value, **kwargs):
    return json.dumps(value, ensure_ascii=False, **kwargs)


@override_settings(OVERPASS_URL='', NOMINATIM_BASE_URL='', DISABLE_BACKGROUND_GEOCODE=False)
class RecordedAnswerTests(APITestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=media.name))
        self.client.force_authenticate(make_user('traveller'))
        france = Country.objects.create(id=1, name='France', country_code='FR', coordinates=make_point(2.2, 46.2))
        region = Region.objects.create(
            id='FR-IDF', name='Île-de-France', country=france, coordinates=make_point(2.5, 48.7)
        )
        City.objects.create(id='FR-IDF-paris', name='Paris', region=region, coordinates=make_point(2.35, 48.85))
        # A mirror that fails is left alone for a while. Each case starts hours after the last.
        self.hours = itertools.count(1)

    def run_case(self, call, key, answers):
        method, path, data = call
        network = Network(answers)
        cache.clear()
        later, clock = next(self.hours) * 3600, time.monotonic
        with override_settings(GOOGLE_MAPS_API_KEY='test-key' if key else ''), \
                patch.object(requests.Session, 'request', autospec=True, side_effect=network.request), \
                patch('socket.getaddrinfo', side_effect=network.resolve), \
                patch('time.monotonic', side_effect=lambda: clock() + later), \
                transaction.atomic():
            if method == 'get':
                response = self.client.get(path, data)
            else:
                response = self.client.post(path, data, format='json')
            body = response.json()
            if path == SAVE:
                body = self.run_job(body['id'])
            transaction.set_rollback(True)
        self.assertEqual(network.unexpected, [], 'Requests no payload was recorded for')
        return stable({'status': response.status_code, 'body': body, 'requests': network.requests})

    def run_job(self, location_id):
        """What the background lookup left in the location, and whether it wants to be tried again."""
        try:
            run_pending_jobs('adventures.geocode_location')
            again = False
        except Exception:
            again = True
        return {'try_again': again, 'location': self.client.get(f'{SAVE}{location_id}/').json()}

    def test_answers_are_as_recorded(self):
        record = os.environ.get('RECORD_ANSWERS')
        recorded = {} if record else json.loads(ANSWERS.read_text())
        if not record:
            self.assertEqual(sorted(recorded), sorted(CASES))
        for name, case in CASES.items():
            with self.subTest(name):
                answer = json.loads(_dumps(self.run_case(*case)))
                if record:
                    recorded[name] = answer
                elif answer != recorded[name]:
                    # assertEqual takes minutes to diff answers this large.
                    before, after = (_dumps(a, indent=1).splitlines() for a in (recorded[name], answer))
                    self.fail('\n'.join(difflib.unified_diff(before, after, 'recorded', 'now', lineterm='')))
        if record:
            ANSWERS.write_text(_dumps(recorded, indent=1) + '\n')
