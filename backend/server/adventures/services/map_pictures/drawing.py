"""
Draws the map around a spot: its real contour lines, woods, water, roads and paths.

The picture holds no color, only how strongly each point is tinted, so a card gives it the color
of its category in the light and the dark theme alike.
"""

import io
import math
from typing import Callable, Dict, List, Tuple

from PIL import Image, ImageChops, ImageDraw, ImageFont

from .tiles import LINE, POLYGON, Shape, elevation_tile, map_source, vector_tile

# The part of the map shown, in points of 512 to a tile at zoom 14 (about 2 km wide at 45 degrees).
WIDTH, HEIGHT = 640, 400
ZOOM, TILE = 14, 512
ELEVATION_ZOOM = 13
# Points of the map under one pixel of an elevation tile.
ELEVATION_POINTS = 4
# Pixels per point: while drawing, and in the stored picture.
SCALE, STORED_SCALE = 3, 2

# How strongly each part is tinted, from 0 to 1.
LAND, WOOD, WATER, CONTOUR, CONTOUR_BOLD, RAIL, PATH, ROAD = 0.20, 0.27, 0.42, 0.42, 0.58, 0.40, 0.07, 0.03
CREDIT = 1

# Line widths in points, by OpenMapTiles class and Protomaps kind.
ROADS = {
    'motorway': 3.8, 'trunk': 3.6, 'primary': 3.3, 'secondary': 2.8, 'tertiary': 2.3, 'minor': 1.6,
    'highway': 3.8, 'major_road': 3.0, 'medium_road': 2.3, 'minor_road': 1.6,
}
# Driveways and alleys are 'service', which Protomaps gives as a detail of its minor roads.
PATHS = {'path': 0.9, 'track': 1.1, 'service': 0.9}
RAILS = {'rail': 1.2}
WOODS = ('wood', 'forest')
STREAMS = {'river': 5, 'canal': 3.5, 'stream': 1.6}
CONTOUR_STEPS = (5, 10, 20, 25, 50, 100, 200)
MOST_CONTOURS = 28

Tiles = List[Tuple[float, float, Dict[str, List[Shape]]]]


def _world(lat: float, lon: float) -> Tuple[float, float]:
    """Web Mercator, in points at ``ZOOM``."""
    lat = max(-85.0, min(85.0, lat))
    size = TILE * 2 ** ZOOM
    sine = math.sin(math.radians(lat))
    return (lon + 180) / 360 * size, (0.5 - math.log((1 + sine) / (1 - sine)) / (4 * math.pi)) * size


def _span(start: float, length: float, tile: float) -> range:
    return range(int(start // tile), int((start + length) // tile) + 1)


def _canvas() -> Image.Image:
    return Image.new('L', (WIDTH * SCALE, HEIGHT * SCALE), 0)


def _shapes(tiles: Tiles, layers: Tuple[str, ...], kind: int):
    """The shapes of one kind in these layers, with their points on the canvas."""
    for left, top, content in tiles:
        for layer in layers:
            for shape in content.get(layer, ()):
                if shape.type == kind:
                    yield shape.tags, [
                        [((left + x * TILE) * SCALE, (top + y * TILE) * SCALE) for x, y in part] for part in shape.parts
                    ]


def _is_outer(ring) -> bool:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) > 0


def _kind(tags: Dict) -> str:
    return tags.get('class') or tags.get('kind')


def _areas(tiles: Tiles, layers: Tuple[str, ...], kinds: Tuple[str, ...] = ()) -> Image.Image:
    """The areas in these layers, all of them or only some kinds."""
    mask = _canvas()
    draw = ImageDraw.Draw(mask)
    for tags, rings in _shapes(tiles, layers, POLYGON):
        if kinds and _kind(tags) not in kinds:
            continue
        # The rings after the outer one are holes: islands.
        for ring in rings:
            if len(ring) > 2:
                draw.polygon(ring, fill=255 if _is_outer(ring) else 0)
    return mask


def _lines(tiles: Tiles, layers: Tuple[str, ...], width_of: Callable) -> Image.Image:
    mask = _canvas()
    draw = ImageDraw.Draw(mask)
    for tags, parts in _shapes(tiles, layers, LINE):
        kind = 'service' if tags.get('kind_detail') == 'service' else _kind(tags)
        width = (width_of(kind) or 0) * SCALE
        if not width or tags.get('brunnel') == 'tunnel' or tags.get('is_tunnel'):
            continue
        for part in parts:
            draw.line(part, fill=255, width=round(width), joint='curve')
            for x, y in (part[0], part[-1]):
                draw.ellipse([x - width / 2, y - width / 2, x + width / 2, y + width / 2], fill=255)
    return mask


def _elevation(left: float, top: float) -> Image.Image:
    """Meters above the sea for each pixel of the canvas."""
    # A few pixels more on each side, so that the smoothing has neighbors at the edges.
    spare = 4
    x, y = left / ELEVATION_POINTS, top / ELEVATION_POINTS
    x0, y0 = math.floor(x) - spare, math.floor(y) - spare
    width, height = WIDTH // ELEVATION_POINTS + 2 * spare + 1, HEIGHT // ELEVATION_POINTS + 2 * spare + 1
    ground = Image.new('F', (width, height))
    for column in _span(x0, width - 1, 256):
        for row in _span(y0, height - 1, 256):
            if 0 <= row < 2 ** ELEVATION_ZOOM:
                ground.paste(elevation_tile(ELEVATION_ZOOM, column, row), (column * 256 - x0, row * 256 - y0))
    size = (WIDTH * SCALE, HEIGHT * SCALE)
    box = (x - x0, y - y0, x - x0 + WIDTH / ELEVATION_POINTS, y - y0 + HEIGHT / ELEVATION_POINTS)
    return ground.resize(size, Image.BICUBIC, box=box)


def _contours(ground: Image.Image, step: float, width: int) -> Image.Image:
    """Lines where the height passes a multiple of ``step``."""
    base = math.floor(ground.getextrema()[0] / step)
    bands = ground.point(lambda v: v * (1 / step) - base).convert('L')
    lines = _canvas()
    for dx, dy in ((width, 0), (0, width), (width, width)):
        moved = bands.transform(bands.size, Image.AFFINE, (1, 0, dx, 0, 1, dy))
        # Past the edge there is nothing to compare with.
        moved.paste(bands.crop((bands.width - dx, 0, bands.width, bands.height)), (bands.width - dx, 0))
        moved.paste(bands.crop((0, bands.height - dy, bands.width, bands.height)), (0, bands.height - dy))
        lines = ImageChops.lighter(lines, ImageChops.difference(bands, moved).point(lambda v: 255 if v else 0))
    return lines


def _tint(picture: Image.Image, strength: float, mask: Image.Image) -> None:
    picture.paste(round(strength * 255), (0, 0), mask)


def _write_credit(picture: Image.Image, text: str) -> None:
    draw = ImageDraw.Draw(picture)
    size, room = 30, picture.width - 60
    width = draw.textlength(text, font=ImageFont.load_default(size=size))
    # A long credit is written smaller, never cut.
    font = ImageFont.load_default(size=min(size, size * room / width))
    x, y = picture.width - 14, picture.height - 12
    left, top, right, bottom = draw.textbbox((x, y), text, font=font, anchor='rb')
    draw.rounded_rectangle([left - 12, top - 8, picture.width + 20, picture.height + 20], 14, fill=round(ROAD * 255))
    draw.text((x, y), text, font=font, anchor='rb', fill=round(CREDIT * 255))


def draw_map(lat: float, lon: float) -> bytes:
    """The map around a spot as a WebP picture. Raises ``MapSourceError`` when its data cannot be had."""
    source = map_source()
    x, y = _world(lat, lon)
    left, top = x - WIDTH / 2, y - HEIGHT / 2
    tiles: Tiles = [
        (column * TILE - left, row * TILE - top, vector_tile(source['tiles'], ZOOM, column, row))
        for column in _span(left, WIDTH, TILE) for row in _span(top, HEIGHT, TILE) if 0 <= row < 2 ** ZOOM
    ]
    ground = _elevation(left, top)
    low, high = ground.getextrema()
    step = next((s for s in CONTOUR_STEPS if (high - low) / s <= MOST_CONTOURS), CONTOUR_STEPS[-1])

    picture = Image.new('L', (WIDTH * SCALE, HEIGHT * SCALE), round(LAND * 255))
    _tint(picture, WOOD, _areas(tiles, ('landcover', 'landuse'), WOODS))
    _tint(picture, CONTOUR, _contours(ground, step, 2))
    _tint(picture, CONTOUR_BOLD, _contours(ground, step * 5, 4))
    _tint(picture, WATER, _areas(tiles, ('water',)))
    _tint(picture, WATER, _lines(tiles, ('waterway', 'water'), STREAMS.get))
    for strength, widths in ((RAIL, RAILS), (PATH, PATHS), (ROAD, ROADS)):
        _tint(picture, strength, _lines(tiles, ('transportation', 'roads'), widths.get))
    picture = picture.resize((WIDTH * STORED_SCALE, HEIGHT * STORED_SCALE), Image.LANCZOS)
    # The elevation is credited in the About window, whose sources are too many for a small picture.
    _write_credit(picture, source['credit'] or '© OpenStreetMap')

    stored = Image.new('RGBA', picture.size)
    stored.putalpha(picture)
    out = io.BytesIO()
    stored.save(out, 'WEBP', quality=1, alpha_quality=70, method=4)
    return out.getvalue()
