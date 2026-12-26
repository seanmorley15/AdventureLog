<script lang="ts" module>
	export type FullMapPointGeometry = {
		type: 'Point';
		coordinates: [number, number];
	};

	export type FullMapFeature<P = Record<string, unknown>> = {
		type: 'Feature';
		geometry: FullMapPointGeometry;
		properties: P;
	};

	export type FullMapFeatureCollection<P = Record<string, unknown>> = {
		type: 'FeatureCollection';
		features: FullMapFeature<P>[];
	};
</script>

<script lang="ts">
	import { createEventDispatcher, onMount, untrack } from 'svelte';
	import { CircleLayer, GeoJSON, MapEvents, MapLibre, MarkerLayer } from 'svelte-maplibre';
	import type { ClusterOptions, LayerClickInfo } from 'svelte-maplibre';
	import type { MapMouseEvent } from 'maplibre-gl';
	import { getBasemapUrl, getIsDarkMode } from '#lib';
	import { getMapViewportCenter } from '#lib/map/viewportCenter.js';
	import { guardMapRenderQueue } from '#lib/map/renderGuard.js';
	import { configureMapLibreWorker } from '#lib/map/maplibreWorker.js';
	import { expandCluster, toMapLibreClusterOptions } from '#lib/map/clusters.js';
	import MapFloatingControls from '#lib/components/map/MapFloatingControls.svelte';
	import { resolveThemeColor, withAlpha } from '#lib/utils/resolveThemeColor.js';

	configureMapLibreWorker();

	type Feature = FullMapFeature;
	type FeatureCollection = FullMapFeatureCollection;

	let mapRootEl: HTMLDivElement | null = $state(null);

	function getPointCoordinates(feature: unknown): [number, number] | null {
		if (!feature || typeof feature !== 'object') return null;
		const geometry = (feature as any).geometry as unknown;
		if (!geometry || typeof geometry !== 'object') return null;
		const type = (geometry as any).type;
		const coordinates = (geometry as any).coordinates;
		if (type !== 'Point' || !Array.isArray(coordinates) || coordinates.length < 2) return null;
		const lon = Number(coordinates[0]);
		const lat = Number(coordinates[1]);
		if (!Number.isFinite(lon) || !Number.isFinite(lat)) return null;
		return [lon, lat];
	}

	interface Props {
		// Generic item input (optional). If you provide `items` + `toFeature`, FullMap builds the GeoJSON.
		items?: unknown[];
		toFeature?: ((item: unknown) => Feature | null) | null;
		// Or pass prebuilt GeoJSON.
		geoJson?: FeatureCollection;
		// Map presentation
		mapClass?: string;
		/** Custom floating map controls (zoom, locate, fullscreen, basemap). */
		showMapControls?: boolean;
		/** Render controls inline (no absolute positioning) — for parent toolbars. */
		controlsEmbedded?: boolean;
		/** Element to fullscreen; defaults to the FullMap root container. */
		fullscreenTarget?: HTMLElement | null;
		zoom?: number | undefined;
		center?: [number, number] | { lng: number; lat: number };
		bounds?: [[number, number], [number, number]] | undefined;
		mapClickEnabled?: boolean;
		// Basemap
		basemapType?: string;
		mapStyle?: string | null;
		showBasemapSelector?: boolean;
		// GeoJSON source
		sourceId?: string;
		// Clustering
		clusterEnabled?: boolean;
		clusterOptions?: ClusterOptions;
		expandClusterOnClick?: boolean;
		// Optional cluster style overrides
		clusterCirclePaint?: Record<string, any> | null;
		clusterSymbolLayout?: Record<string, any> | null;
		clusterSymbolPaint?: Record<string, any> | null;
		// Marker plumbing
		getMarkerProps?: (feature: unknown) => Record<string, unknown> | null;
		getMarkerId?: (markerProps: Record<string, unknown> | null) => string | null;
		// Map instance
		map?: any;
		overlayControls?: import('svelte').Snippet<[any]>;
		marker?: import('svelte').Snippet<[any]>;
		children?: import('svelte').Snippet<[any]>;
		overlays?: import('svelte').Snippet<[any]>;
	}

	let {
		items = [],
		toFeature = null,
		geoJson = { type: 'FeatureCollection', features: [] },
		mapClass = 'w-full h-full',
		showMapControls = true,
		controlsEmbedded = false,
		fullscreenTarget = null,
		zoom = undefined,
		center = undefined,
		bounds = undefined,
		mapClickEnabled = true,
		basemapType = $bindable('default'),
		mapStyle = null,
		showBasemapSelector = true,
		sourceId = 'fullmap-source',
		clusterEnabled = true,
		clusterOptions = { radius: 300, maxZoom: 8, minPoints: 2 },
		expandClusterOnClick = true,
		clusterCirclePaint = null,
		clusterSymbolLayout = null,
		clusterSymbolPaint = null,
		getMarkerProps = (feature) =>
			feature && typeof feature === 'object' && feature !== null && 'properties' in (feature as any)
				? ((feature as any).properties as Record<string, unknown>)
				: null,
		getMarkerId = (markerProps) =>
			markerProps && typeof markerProps.id === 'string' ? markerProps.id : null,
		map = $bindable(undefined),
		overlayControls,
		marker,
		children,
		overlays
	}: Props = $props();

	// When MapLibre's style changes (basemap switch), it drops all custom sources/layers.
	// Force the GeoJSON/layer subtree to remount after the new style finishes loading.
	let styleNonce = $state(0);
	let lastStyleKey: string | null = $state(null);
	let isDarkUi = $state(false);
	let themeEpoch = $state(0);

	let effectiveGeoJson: FeatureCollection = $derived(
		toFeature && Array.isArray(items)
			? {
					type: 'FeatureCollection',
					features: items
						.map((i) => toFeature(i))
						.filter((f): f is Feature => f !== null) as Feature[]
				}
			: geoJson
	);
	let styleKey = $derived(mapStyle ?? `${basemapType}:${isDarkUi ? 'dark' : 'light'}`);
	let resolvedStyle = $derived.by(() => {
		themeEpoch;
		return mapStyle ?? getBasemapUrl(basemapType);
	});

	// Active marker tracking (used for map-level z-index + slot convenience)
	let activeMarkerId: string | null = $state(null);

	const dispatch = createEventDispatcher<{
		load: unknown;
		error: unknown;
		mapClick: { lngLat: { lng: number; lat: number } };
		markerClick: { feature: unknown; markerProps: Record<string, unknown> | null };
		clusterClick: LayerClickInfo;
		mapMove: { center: { lng: number; lat: number }; zoom: number };
	}>();

	$effect.pre(() => {
		if (map) guardMapRenderQueue(map);
	});

	function handleMapClick(e: MapMouseEvent) {
		// A click on a pin is not a click on the map. The pin cannot stop it itself: MapLibre hears it
		// before Svelte's delegated handlers run.
		const target = e.originalEvent?.target;
		if (target instanceof Element && target.closest('.maplibregl-marker')) return;
		dispatch('mapClick', e);
	}

	// On a small map the full credits cover the pins, so they fold into their (i) button after a few
	// seconds, as they do by themselves once the map is dragged.
	const CREDITS_MS = 5000;
	const SMALL_MAP_PX = 640;
	$effect(() => {
		const root = mapRootEl;
		if (!map || !root) return;
		const timer = setTimeout(() => {
			if (root.clientWidth > SMALL_MAP_PX) return;
			root.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show');
		}, CREDITS_MS);
		return () => clearTimeout(timer);
	});

	function handleMapMove() {
		if (!map) return;
		const mapZoom = map.getZoom();
		if (typeof mapZoom === 'number') {
			dispatch('mapMove', {
				center: getMapViewportCenter(map),
				zoom: mapZoom
			});
		}
	}

	function setBasemapType(next: string) {
		basemapType = next;
	}

	// Saturated cluster fills that stay readable on light and dark basemaps.
	// Theme tokens (especially `--color-info`) are often too pale at map scale.
	const CLUSTER_SMALL_FALLBACK = '#2563eb';
	const CLUSTER_MEDIUM_FALLBACK = '#d97706';
	const CLUSTER_LARGE_FALLBACK = '#dc2626';

	let clusterSmall = $state(CLUSTER_SMALL_FALLBACK);
	let clusterMedium = $state(CLUSTER_MEDIUM_FALLBACK);
	let clusterLarge = $state(CLUSTER_LARGE_FALLBACK);

	function relativeLuminance(color: string): number | null {
		const rgbMatch = color.match(/^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})/i);
		if (!rgbMatch) return null;
		const r = Number(rgbMatch[1]) / 255;
		const g = Number(rgbMatch[2]) / 255;
		const b = Number(rgbMatch[3]) / 255;
		return 0.2126 * r + 0.7152 * g + 0.0722 * b;
	}

	function pickVisibleClusterColor(color: string, fallback: string): string {
		const luminance = relativeLuminance(color);
		if (luminance === null || luminance > 0.62) return fallback;
		return color;
	}

	onMount(() => {
		const syncTheme = () => {
			isDarkUi = getIsDarkMode();
			themeEpoch += 1;
			clusterSmall = pickVisibleClusterColor(
				resolveThemeColor('--color-primary', CLUSTER_SMALL_FALLBACK),
				CLUSTER_SMALL_FALLBACK
			);
			clusterMedium = pickVisibleClusterColor(
				resolveThemeColor('--color-warning', CLUSTER_MEDIUM_FALLBACK),
				CLUSTER_MEDIUM_FALLBACK
			);
			clusterLarge = pickVisibleClusterColor(
				resolveThemeColor('--color-error', CLUSTER_LARGE_FALLBACK),
				CLUSTER_LARGE_FALLBACK
			);
		};

		syncTheme();

		const observer = new MutationObserver(syncTheme);
		observer.observe(document.documentElement, {
			attributes: true,
			attributeFilter: ['data-theme']
		});
		const mq = window.matchMedia('(prefers-color-scheme: dark)');
		mq.addEventListener('change', syncTheme);

		return () => {
			observer.disconnect();
			mq.removeEventListener('change', syncTheme);
		};
	});

	let resolvedClusterCirclePaint: Record<string, any> = $derived({
		'circle-color': '#000000',
		'circle-radius':
			clusterCirclePaint?.['circle-radius'] ??
			(['step', ['get', 'point_count'], 22, 20, 32, 60, 44] as const),
		'circle-opacity': 0.01,
		'circle-stroke-width': 0,
		'circle-stroke-opacity': 0
	});
	let resolvedClusterSymbolLayout: Record<string, any> = $derived(
		clusterSymbolLayout ?? {
			'text-field': '{point_count_abbreviated}',
			'text-font': ['Open Sans Semibold', 'Open Sans Regular', 'Arial Unicode MS Regular'],
			'text-size': 13
		}
	);
	let resolvedClusterSymbolPaint: Record<string, any> = $derived(
		clusterSymbolPaint ?? {
			'text-color': '#ffffff',
			'text-halo-color': 'rgba(0, 0, 0, 0.45)',
			'text-halo-width': 1.25,
			'text-halo-blur': 0
		}
	);

	function clusterPointCount(clusterProps: Record<string, unknown> | null): number {
		const value = Number(clusterProps && clusterProps['point_count']);
		return Number.isFinite(value) ? value : 0;
	}

	function clusterBadgeDiameterPx(pointCount: number): number {
		if (pointCount >= 60) return 88;
		if (pointCount >= 20) return 64;
		return 44;
	}

	function clusterBadgeColor(pointCount: number): string {
		if (pointCount >= 80) return clusterLarge;
		if (pointCount >= 25) return clusterMedium;
		return clusterSmall;
	}

	function handleClusterClick(info: LayerClickInfo) {
		dispatch('clusterClick', info);

		if (!expandClusterOnClick) return;
		const { clusterId, features, map: eventMap, source } = info ?? ({} as any);
		if (!clusterId || !features?.length || !eventMap || !source) return;

		const center = getPointCoordinates(features[0]);
		if (!center) return;

		expandCluster(eventMap, source, clusterId, center).catch((error: unknown) =>
			console.error('Failed to expand cluster', error)
		);
	}

	function handleMarkerLayerClick(info: { feature?: unknown }) {
		const feature = info?.feature;
		const markerProps = getMarkerProps(feature);
		dispatch('markerClick', { feature, markerProps });
	}

	function setMarkerActiveByProps(markerProps: Record<string, unknown> | null, active: boolean) {
		const markerId = getMarkerId(markerProps);
		if (!markerId) return;
		activeMarkerId = active ? markerId : activeMarkerId === markerId ? null : activeMarkerId;
	}

	function makeSetActive(markerProps: Record<string, unknown> | null) {
		return (active: boolean) => setMarkerActiveByProps(markerProps, active);
	}

	$effect(() => {
		if (!map) return;
		const key = styleKey;
		if (untrack(() => lastStyleKey) === key) return;
		lastStyleKey = key;

		const m = map as any;
		const bump = () => {
			styleNonce += 1;
		};

		if (typeof m?.once === 'function') {
			m.once('style.load', bump);
		} else if (typeof m?.on === 'function' && typeof m?.off === 'function') {
			const handler = () => {
				m.off('style.load', handler);
				bump();
			};
			m.on('style.load', handler);
		} else {
			bump();
		}
	});
</script>

<div
	class={['fullmap-root relative h-full w-full min-h-[inherit]', isDarkUi && 'fullmap-dark']}
	bind:this={mapRootEl}
>
	<MapLibre
		bind:map
		style={resolvedStyle}
		class="{mapClass} fullmap-map"
		standardControls={false}
		zoomLevelsToOverscale={null}
		{zoom}
		{center}
		{bounds}
		onload={(loadedMap) => dispatch('load', loadedMap)}
		onerror={(error) => dispatch('error', error)}
	>
		<!-- Features are keyed by ``properties.id``, not ``generateId``: that numbers the first one 0,
			which MarkerLayer reads as no id and draws once per map tile holding it. -->
		{#key styleNonce}
			{#if effectiveGeoJson && Array.isArray(effectiveGeoJson.features) && effectiveGeoJson.features.length > 0}
				{#if clusterEnabled}
					<GeoJSON
						id={sourceId}
						data={effectiveGeoJson}
						cluster={toMapLibreClusterOptions(clusterOptions)}
						promoteId="id"
					>
						<CircleLayer
							id={`${sourceId}-clusters`}
							applyToClusters
							hoverCursor="pointer"
							paint={resolvedClusterCirclePaint}
							onclick={handleClusterClick}
						/>
						<!-- Render cluster counts as HTML so they don't depend on map glyph/font availability -->
						<MarkerLayer applyToClusters>
							{#snippet children({ feature: clusterFeature }: { feature: unknown })}
								{@const clusterProps = getMarkerProps(clusterFeature)}
								{@const abbreviated = clusterProps && clusterProps['point_count_abbreviated']}
								{@const count = abbreviated ?? (clusterProps && clusterProps['point_count'])}
								{@const pointCount = clusterPointCount(clusterProps)}
								{#if typeof count !== 'undefined' && count !== null}
									<div
										class="pointer-events-none grid place-items-center rounded-full border-2 border-white font-sans text-xs font-bold text-white shadow-md"
										style:width="{clusterBadgeDiameterPx(pointCount)}px"
										style:height="{clusterBadgeDiameterPx(pointCount)}px"
										style:background-color={clusterBadgeColor(pointCount)}
									>
										{count}
									</div>
								{/if}
							{/snippet}
						</MarkerLayer>
						<MarkerLayer applyToClusters={false} onclick={handleMarkerLayerClick}>
							{#snippet children({ feature: featureData }: { feature: unknown })}
								{@const markerProps = getMarkerProps(featureData)}
								{@const markerLngLat = getPointCoordinates(featureData)}
								{@const markerId = getMarkerId(markerProps)}
								{@const isActive = markerId !== null && activeMarkerId === markerId}
								{@render marker?.({
									featureData,
									markerProps,
									markerLngLat,
									isActive,
									setActive: makeSetActive(markerProps)
								})}
							{/snippet}
						</MarkerLayer>
					</GeoJSON>
				{:else}
					<GeoJSON id={sourceId} data={effectiveGeoJson} promoteId="id">
						<MarkerLayer applyToClusters={false} onclick={handleMarkerLayerClick}>
							{#snippet children({ feature: featureData }: { feature: unknown })}
								{@const markerProps = getMarkerProps(featureData)}
								{@const markerLngLat = getPointCoordinates(featureData)}
								{@const markerId = getMarkerId(markerProps)}
								{@const isActive = markerId !== null && activeMarkerId === markerId}
								{@render marker?.({
									featureData,
									markerProps,
									markerLngLat,
									isActive,
									setActive: makeSetActive(markerProps)
								})}
							{/snippet}
						</MarkerLayer>
					</GeoJSON>
				{/if}
			{/if}
		{/key}

		{#if mapClickEnabled}
			<MapEvents onclick={handleMapClick} onmoveend={handleMapMove} />
		{:else}
			<MapEvents onmoveend={handleMapMove} />
		{/if}
		{@render children?.({ map })}
		{@render overlays?.({ map })}
	</MapLibre>

	{#if showMapControls}
		{#if overlayControls}
			{@render overlayControls?.({
				basemapType,
				setBasemapType,
				map,
				mapRootEl,
				fullscreenTarget: fullscreenTarget ?? mapRootEl
			})}
		{:else}
			<MapFloatingControls
				{map}
				bind:basemapType
				{showBasemapSelector}
				embedded={controlsEmbedded}
				fullscreenTarget={fullscreenTarget ?? mapRootEl}
			/>
		{/if}
	{/if}
</div>

<style>
	/* Ensure map popups render above HTML markers/pins */
	:global(.maplibregl-popup),
	:global(.mapboxgl-popup) {
		z-index: 2147483647 !important;
	}

	/* Markers can be assigned z-index by the map library; keep them below popups by default */
	:global(.maplibregl-marker),
	:global(.mapboxgl-marker) {
		z-index: 1 !important;
	}

	/* But raise the actively hovered/focused marker above other markers */
	:global(.maplibregl-marker.map-pin-active),
	:global(.mapboxgl-marker.map-pin-active) {
		z-index: 2147483000 !important;
	}

	/* The credits follow the theme, not a white box on a dark page. */
	:global(.fullmap-root .maplibregl-ctrl-attrib) {
		background-color: color-mix(in oklab, var(--color-base-100) 85%, transparent);
		color: var(--color-base-content);
	}

	:global(.fullmap-root .maplibregl-ctrl-attrib a) {
		color: inherit;
	}

	:global(.fullmap-dark .maplibregl-ctrl-attrib-button) {
		filter: invert(1);
	}

	:global(.fullmap-root .fullmap-map),
	:global(.fullmap-root .maplibregl-map) {
		position: relative;
		z-index: 0;
	}

	:global(.fullmap-root:fullscreen) {
		height: 100%;
		width: 100%;
		max-height: none;
		min-height: 100%;
		background-color: var(--color-base-100, #1a1a1a);
	}

	:global(.fullmap-root:fullscreen .fullmap-map),
	:global(.fullmap-root:fullscreen .fullmap-map .maplibregl-map),
	:global(.fullmap-root:fullscreen .fullmap-map .maplibregl-canvas-container) {
		height: 100% !important;
		width: 100% !important;
		min-height: 100% !important;
	}
</style>
