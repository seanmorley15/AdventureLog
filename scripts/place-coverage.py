#!/usr/bin/env python3
"""
How complete place results are, by source: the share of the top results with a photo, website,
hours, description and rating.

Asks the app's own recommendation code (no server, login or database needed), so a change to it can be
compared with an earlier run. With Google, one run makes 12 Nearby Search requests.

    cd backend/server && .venv/bin/python ../../scripts/place-coverage.py --sources osm --out osm.json
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend' / 'server'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'main.settings')

POINTS = {
    'Lisbon': (38.7115, -9.1390),
    'Denver': (39.7475, -104.9950),
    'Hanoi': (21.0320, 105.8500),
    'Interlaken': (46.6863, 7.8632),
}
CATEGORIES = ('attractions', 'food', 'lodging')
FIELDS = ('photos', 'website', 'opening_hours', 'description', 'rating')
RADIUS_M = 3000
TOP = 10
LOCAL_CACHE = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}


def measure(sources):
    from adventures.services.places import engine

    rows = []
    for city, (lat, lon) in POINTS.items():
        for category in CATEGORIES:
            started = time.monotonic()
            row = {'city': city, 'category': category}
            try:
                found = engine.nearby(
                    lat, lon, RADIUS_M, category, limit=TOP, language='en', only=None if sources == 'both' else sources
                )
                places = found.places
                row.update(
                    count=len(places), warnings=found.warnings, names=[place.name for place in places],
                    **{field: sum(bool(getattr(place, field)) for place in places) for field in FIELDS},
                )
            except Exception as error:  # one failed lookup must not lose the rest
                row['error'] = str(error)
            row['seconds'] = round(time.monotonic() - started, 1)
            rows.append(row)
            print(f"{city} {category}: {row.get('count', row.get('error'))} in {row['seconds']} s", file=sys.stderr)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--sources', choices=['google', 'osm', 'both'], required=True)
    parser.add_argument('--out', type=Path, help='Save every row as JSON.')
    options = parser.parse_args()

    import django
    from django.test.utils import override_settings

    django.setup()
    with override_settings(CACHES=LOCAL_CACHE):
        rows = measure(options.sources)

    print(f"{'category':12}{'places':>7}" + ''.join(f'{field:>15}' for field in FIELDS))
    for category in CATEGORIES:
        answered = [row for row in rows if row['category'] == category and 'error' not in row]
        total = sum(row['count'] for row in answered)
        shares = (f'{sum(row[field] for row in answered) / total:15.0%}' if total else f"{'-':>15}" for field in FIELDS)
        print(f'{category:12}{total:7}' + ''.join(shares))
    failed = sum('error' in row for row in rows)
    if failed:
        print(f'{failed} of {len(rows)} lookups failed and are not counted.')
    if options.out:
        options.out.write_text(json.dumps({'sources': options.sources, 'rows': rows}, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
