import io
import logging

import geojson
import gpxpy

logger = logging.getLogger(__name__)

# Most points a GPX file sends to a map, across all its segments.
MAX_TRACK_POINTS = 5000

# What a failed conversion returns. Story readers receive it, so the cause (which can name a
# storage path) goes to the log only.
GPX_ERROR = {'error': 'conversion_failed', 'message': 'Failed to convert GPX to GeoJSON'}


def _simplify_lines(lines):
    """
    Reduce ``lines`` (lists of (lon, lat) or (lon, lat, ele)) to at most MAX_TRACK_POINTS points in total.

    A watch records a point every second or so, which is far more than a map can show: a
    long hike is tens of thousands of points and megabytes of JSON in every page that
    draws it (#1164). Douglas-Peucker drops the points that lie on a nearly straight
    line, starting at about 10 cm and doubling the tolerance until the file fits, so a
    short track keeps every point and a long one keeps its corners, start and end.
    """
    if sum(len(line) for line in lines) <= MAX_TRACK_POINTS:
        return lines

    from django.contrib.gis.geos import LineString

    geometries = [LineString(line) if len(line) > 1 else None for line in lines]
    tolerance = 1e-6  # degrees, about 10 cm
    while True:
        reduced = [
            list(geometry.simplify(tolerance).coords) if geometry is not None else line
            for geometry, line in zip(geometries, lines)
        ]
        if sum(len(line) for line in reduced) <= MAX_TRACK_POINTS or tolerance >= 1:
            return reduced
        tolerance *= 2


def _line_coords(points):
    """``(lon, lat, ele)`` when every point has an elevation, so a map can draw a profile; else ``(lon, lat)``."""
    if points and all(point.elevation is not None for point in points):
        return [(point.longitude, point.latitude, round(point.elevation, 1)) for point in points]
    return [(point.longitude, point.latitude) for point in points]


def _gpx_to_feature_collection(gpx):
    named_lines = []
    for track in gpx.tracks:
        track_name = track.name or 'GPX Track'
        for segment in track.segments:
            coords = _line_coords(segment.points)
            if coords:
                named_lines.append((track_name, coords))
    if not named_lines:
        # A route (planned path) has no recording but still draws.
        for route in gpx.routes:
            coords = _line_coords(route.points)
            if coords:
                named_lines.append((route.name or 'GPX Route', coords))

    lines = _simplify_lines([coords for _, coords in named_lines])
    features = [
        geojson.Feature(geometry=geojson.LineString(coords), properties={'name': name})
        for (name, _), coords in zip(named_lines, lines)
    ]
    return geojson.FeatureCollection(features)


def gpx_bytes_to_geojson(gpx_content: bytes):
    """
    Convert raw GPX bytes to GeoJSON FeatureCollection.

    Returns None if content is empty, FeatureCollection if successful,
    or an error dict on parse failure.
    """
    if not gpx_content:
        return None

    try:
        gpx = gpxpy.parse(io.BytesIO(gpx_content))
        return _gpx_to_feature_collection(gpx)
    except Exception as exc:
        logger.warning('Could not convert GPX data to GeoJSON: %s', exc)
        return dict(GPX_ERROR)


def gpx_to_geojson(gpx_file):
    """
    Convert a GPX file to GeoJSON format.

    Args:
        gpx_file: Django FileField or file-like object containing GPX data

    Returns:
        dict: GeoJSON FeatureCollection, None, or error dict
    """
    if not gpx_file:
        return None

    try:
        with gpx_file.open('r') as f:
            gpx = gpxpy.parse(f)
        return _gpx_to_feature_collection(gpx)
    except Exception as exc:
        logger.warning('Could not convert GPX file %s to GeoJSON: %s', getattr(gpx_file, 'name', None), exc)
        return dict(GPX_ERROR)


# v3: coordinates carry elevation and routes draw; v2 entries are 2D, v1 hold full recordings.
GPX_GEOJSON_CACHE_PREFIX = 'gpx_geojson_v3'
GPX_GEOJSON_CACHE_TIMEOUT = 60 * 60 * 24 * 7


def cached_gpx_geojson(gpx_file):
    """
    ``gpx_to_geojson`` with a cache keyed by the stored file name.

    Upload names are random (see ``PathAndRename``), so a name never points at
    different content and nothing needs invalidating. Only the derived GeoJSON is
    cached; access to the file itself is still decided by the caller. Errors are
    not cached, and a cache failure (including an item too large for memcached)
    just means the file is parsed again next time.
    """
    if not gpx_file:
        return None
    name = getattr(gpx_file, 'name', None)
    if not name:
        return gpx_to_geojson(gpx_file)

    from core.cache import build_cache_key
    from django.core.cache import cache

    key = build_cache_key(GPX_GEOJSON_CACHE_PREFIX, name)
    try:
        cached = cache.get(key)
        if cached is not None:
            return cached
    except Exception:
        cached = None

    result = gpx_to_geojson(gpx_file)
    if result is not None and not (isinstance(result, dict) and result.get('error')):
        try:
            cache.set(key, result, GPX_GEOJSON_CACHE_TIMEOUT)
        except Exception:
            pass
    return result


GPX_DISTANCE_CACHE_PREFIX = 'gpx_distance_v1'


def cached_gpx_distance_km(gpx_file, compute):
    """
    ``compute(gpx_file)`` (a distance in km, or None) cached by the stored file name.

    Same reasoning as ``cached_gpx_geojson``: upload names are random, so a name never
    points at different content. A failed parse (None) is not cached.
    """
    name = getattr(gpx_file, 'name', None)
    if not name:
        return compute(gpx_file)

    from core.cache import build_cache_key
    from django.core.cache import cache

    key = build_cache_key(GPX_DISTANCE_CACHE_PREFIX, name)
    try:
        cached = cache.get(key)
        if cached is not None:
            return cached
    except Exception:
        pass

    result = compute(gpx_file)
    if result is not None:
        try:
            cache.set(key, result, GPX_GEOJSON_CACHE_TIMEOUT)
        except Exception:
            pass
    return result
