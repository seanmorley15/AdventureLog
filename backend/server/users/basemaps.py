"""
The basemaps a user can pick as their default map.

Mirrors ``allBasemapOptions`` in ``frontend/src/lib/index.ts``; the frontend test
``basemaps.test.ts`` fails when the two differ. Adding a basemap needs no migration.
Retiring one needs a data migration for the users who saved it.
"""

BASEMAP_IDS = frozenset({
    'default',
    'terrain-3d',
    'satellite-terrain-3d',
    'topo-terrain-3d',
    'osm-standard',
    'satellite',
    'satellite-labels',
    'usgs-imagery',
    'elevation',
    'usgs-topo',
    'esri-topo',
    'opentopomap',
    'carto-light',
    'carto-dark',
    'carto-positron',
    'carto-positron-labels',
    'esri-gray',
    'carto-voyager',
    'osm-humanitarian',
    'openfreemap-bright',
    'openfreemap-dark',
    'openfreemap-liberty',
    'esri-streets',
    'esri-national-geographic',
    'esri-oceans',
    'osm-france',
})
