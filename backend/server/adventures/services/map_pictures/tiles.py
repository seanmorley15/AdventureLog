"""
The map data behind a map picture: vector tiles (roads, water) and elevation tiles.

The vector tiles come from ``MAP_PICTURE_SOURCE_URL``, the address of a map style or of a TileJSON
file. Both common layouts are read: OpenMapTiles (OpenFreeMap) and Protomaps.
"""

import gzip
import io
from html import unescape
from typing import Dict, Iterator, List, NamedTuple, Tuple
from urllib.parse import urljoin, urlsplit

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils.html import strip_tags
from PIL import Image, ImageMath

from core import http
from core.cache import endpoint_cache_key

ELEVATION_URL = 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png'
# The part of its credit that OpenFreeMap requires. Its full one is too long for a small picture.
OPENFREEMAP_CREDIT = '© OpenMapTiles © OpenStreetMap'
SOURCE_CACHE_SECONDS = 60 * 60 * 24
TIMEOUT = (3, 10)
# The layer holding the roads: OpenMapTiles, Protomaps.
ROAD_LAYERS = ('transportation', 'roads')
LINE, POLYGON = 2, 3
# What reading a damaged tile raises.
BROKEN = (AttributeError, EOFError, LookupError, OSError, TypeError, ValueError)


class MapSourceError(Exception):
    """A map server could not be used. Names only its host: the rest of the address can hold a key."""


class Shape(NamedTuple):
    type: int
    tags: Dict
    parts: List[List[Tuple[float, float]]]  # in tiles: 0 to 1 is this tile


def _get(url: str) -> requests.Response:
    try:
        response = http.get(url, headers={'User-Agent': settings.EXTERNAL_USER_AGENT}, timeout=TIMEOUT)
        response.raise_for_status()
        return response
    except requests.RequestException as exc:
        status = getattr(exc.response, 'status_code', None)
        raise MapSourceError(f'{urlsplit(url).hostname}: {status or type(exc).__name__}') from None


def _get_json(url: str) -> Dict:
    try:
        found = _get(url).json()
    except ValueError:
        found = None
    if not isinstance(found, dict):
        raise MapSourceError(f'{urlsplit(url).hostname}: not a map style or TileJSON')
    return found


def is_openfreemap() -> bool:
    """Whether the maps come from the free public server, whose terms are its own."""
    return urlsplit(settings.MAP_PICTURE_SOURCE_URL).hostname == 'tiles.openfreemap.org'


def map_source() -> Dict:
    """``{'tiles': address with {z} {x} {y}, 'credit': text}`` of the vector tiles."""
    url = settings.MAP_PICTURE_SOURCE_URL
    key = f'map_picture_source:{endpoint_cache_key(url)}'
    source = cache.get(key)
    if source is None:
        found = _get_json(url)
        if 'sources' in found:
            found = _road_source(found, url)
        if not found.get('tiles'):
            raise MapSourceError(f'{urlsplit(url).hostname}: no vector tiles with roads')
        credit = ' '.join(unescape(strip_tags(found.get('attribution') or '')).split())
        if is_openfreemap():
            credit = OPENFREEMAP_CREDIT
        source = {'tiles': found['tiles'][0], 'credit': credit}
        cache.set(key, source, SOURCE_CACHE_SECONDS)
    return source


def _road_source(style: Dict, url: str) -> Dict:
    """The TileJSON of the source a style draws its roads from."""
    names = [layer.get('source') for layer in style.get('layers', []) if layer.get('source-layer') in ROAD_LAYERS]
    source = style['sources'].get(names[0], {}) if names else {}
    if source.get('url'):
        return {**_get_json(urljoin(url, source['url'])), **{k: v for k, v in source.items() if k == 'attribution'}}
    return source


def vector_tile(template: str, z: int, x: int, y: int) -> Dict[str, List[Shape]]:
    url = template.format(z=z, x=x % 2 ** z, y=y)
    data = _get(url).content
    try:
        return read_vector_tile(gzip.decompress(data) if data[:2] == b'\x1f\x8b' else data)
    except BROKEN:
        raise MapSourceError(f'{urlsplit(url).hostname}: a broken map tile') from None


def elevation_tile(z: int, x: int, y: int) -> Image.Image:
    """Meters above the sea, one number per pixel."""
    data = _get(ELEVATION_URL.format(z=z, x=x % 2 ** z, y=y)).content
    try:
        with Image.open(io.BytesIO(data)) as tile:
            red, green, blue = (band.convert('F') for band in tile.convert('RGB').split())
    except BROKEN:
        raise MapSourceError(f'{urlsplit(ELEVATION_URL).hostname}: a broken elevation tile') from None
    return ImageMath.lambda_eval(lambda b: b['r'] * 256 + b['g'] + b['b'] / 256 - 32768, r=red, g=green, b=blue)


# --- The vector tile format (https://github.com/mapbox/vector-tile-spec), as far as it is needed. ---

def _number(data: bytes, at: int) -> Tuple[int, int]:
    value = shift = 0
    while True:
        byte = data[at]
        at += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, at
        shift += 7


def _fields(data: bytes) -> Iterator[Tuple[int, object]]:
    at = 0
    while at < len(data):
        key, at = _number(data, at)
        kind = key & 7
        if kind == 0:
            value, at = _number(data, at)
        else:
            size = {1: 8, 5: 4}.get(kind)
            if size is None:
                size, at = _number(data, at)
            value = data[at:at + size]
            at += size
        yield key >> 3, value


def _numbers(data: bytes) -> List[int]:
    at, found = 0, []
    while at < len(data):
        value, at = _number(data, at)
        found.append(value)
    return found


def _signed(value: int) -> int:
    return (value >> 1) ^ -(value & 1)


def _parts(commands: List[int], extent: int) -> List[List[Tuple[float, float]]]:
    x = y = at = 0
    parts = []
    while at < len(commands):
        command, count = commands[at] & 7, commands[at] >> 3
        at += 1
        if command == 7:  # close the ring
            continue
        for _ in range(count):
            x += _signed(commands[at])
            y += _signed(commands[at + 1])
            at += 2
            if command == 1:
                parts.append([])
            parts[-1].append((x / extent, y / extent))
    return parts


def _layer(data: bytes) -> Tuple[str, List[Shape]]:
    name, extent, features, keys, values = '', 4096, [], [], []
    for field, value in _fields(data):
        if field == 1:
            name = value.decode()
        elif field == 2:
            features.append(dict(_fields(value)))
        elif field == 3:
            keys.append(value.decode())
        elif field == 4:
            values.append(next((v.decode() if kind == 1 else v for kind, v in _fields(value)), None))
        elif field == 5:
            extent = value
    shapes = []
    for feature in features:
        tags = _numbers(feature.get(2, b''))
        shapes.append(Shape(
            feature.get(3, 0),
            {keys[k]: values[v] for k, v in zip(tags[::2], tags[1::2])},
            _parts(_numbers(feature.get(4, b'')), extent),
        ))
    return name, shapes


def read_vector_tile(data: bytes) -> Dict[str, List[Shape]]:
    return dict(_layer(value) for field, value in _fields(data) if field == 3)
