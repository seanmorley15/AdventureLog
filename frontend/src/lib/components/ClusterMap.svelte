<script lang="ts">
	import { run } from 'svelte/legacy';

	import { createEventDispatcher } from 'svelte';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import type { ClusterOptions, LayerClickInfo } from 'svelte-maplibre';

	type PointGeometry = {
		type: 'Point';
		coordinates: [number, number];
	};

	type MarkerProps = {
		name?: string;
		visitStatus?: string;
		country_code?: string;
		[key: string]: unknown;
	} | null;

	type ClusterFeature<P = Record<string, unknown>> = {
		type: 'Feature';
		geometry: PointGeometry;
		properties: P;
	};

	type ClusterFeatureCollection<P = Record<string, unknown>> = {
		type: 'FeatureCollection';
		features: ClusterFeature<P>[];
	};

	// Optional level context (e.g. 'country' | 'region' | 'city'). When provided,
	// `fitMaxZooms` can supply level-specific maximum zoom values used when
	// fitting bounds. This lets callers choose different fit zooms for country,

	// Effective fit max zoom (prefers level-specific value if available)
	let effectiveFitMaxZoom: number = $state(8);

	interface Props {
		geoJson?: ClusterFeatureCollection;
		clusterOptions?: ClusterOptions;
		sourceId?: string;
		basemapType?: string;
		mapStyle?: string | null;
		showBasemapSelector?: boolean;
		showMapControls?: boolean;
		mapClass?: string;
		zoom?: number;
		fitToBounds?: boolean;
		fitPadding?: number;
		fitMaxZoom?: number;
		// region, and city views.
		fitLevel?: string;
		fitMaxZooms?: Record<string, number>;
		getMarkerProps?: (feature: unknown) => MarkerProps;
		markerBaseClass?: string;
		markerClass?: (props: MarkerProps) => string;
		markerTitle?: (props: MarkerProps) => string;
		markerLabel?: (props: MarkerProps) => string;
		marker?: import('svelte').Snippet<[any]>;
	}

	let {
		geoJson = { type: 'FeatureCollection', features: [] },
		clusterOptions = { radius: 300, maxZoom: 5, minPoints: 2 },
		sourceId = 'cluster-source',
		basemapType = 'default',
		mapStyle = null,
		showBasemapSelector = true,
		showMapControls = true,
		mapClass = '',
		zoom = 2,
		fitToBounds = true,
		fitPadding = 40,
		fitMaxZoom = 8,
		fitLevel = '',
		fitMaxZooms = { country: 4, region: 7, city: 12 },
		getMarkerProps = (feature) =>
			feature && typeof feature === 'object' && feature !== null && 'properties' in (feature as any)
				? ((feature as any).properties as MarkerProps)
				: null,
		markerBaseClass = 'grid cursor-pointer place-items-center rounded-full border px-2 py-1 whitespace-nowrap shadow-sm',
		markerClass = (props) =>
			props?.visitStatus === 'visited'
				? 'border-primary bg-primary text-primary-content'
				: 'border-base-300 bg-base-100 text-base-content',
		markerTitle = (props) => (props && typeof props.name === 'string' ? props.name : ''),
		markerLabel = markerTitle,
		marker
	}: Props = $props();

	const dispatch = createEventDispatcher<{
		markerSelect: { feature: unknown; markerProps: MarkerProps; countryCode?: string };
		clusterClick: LayerClickInfo;
	}>();

	// Map instance (bound from FullMap) and bounding state
	let map: any = $state(undefined);
	let _lastBoundsKey: string | null = $state(null);

	function handleClusterClick(event: CustomEvent<LayerClickInfo>) {
		dispatch('clusterClick', event.detail);
	}

	function handleMarkerClick(event: CustomEvent<{ feature: unknown; markerProps: MarkerProps }>) {
		const feature = event.detail?.feature;
		const markerProps = event.detail?.markerProps ?? getMarkerProps(feature);
		const countryCode =
			markerProps && typeof markerProps.country_code === 'string'
				? markerProps.country_code
				: undefined;

		dispatch('markerSelect', { feature, markerProps, countryCode });
	}
	run(() => {
		effectiveFitMaxZoom =
			fitLevel && fitMaxZooms && fitMaxZooms[fitLevel] !== undefined
				? fitMaxZooms[fitLevel]
				: fitMaxZoom;
	});
	// When `geoJson` changes, compute bounding box and fit map to bounds (only when changed)
	run(() => {
		if (
			map &&
			fitToBounds &&
			geoJson &&
			Array.isArray(geoJson.features) &&
			geoJson.features.length > 0
		) {
			let minLon = 180;
			let minLat = 90;
			let maxLon = -180;
			let maxLat = -90;

			for (const f of geoJson.features) {
				const coords = (f && f.geometry && f.geometry.coordinates) || null;
				if (!coords || !Array.isArray(coords) || coords.length < 2) continue;
				const lon = Number(coords[0]);
				const lat = Number(coords[1]);
				if (!Number.isFinite(lon) || !Number.isFinite(lat)) continue;
				minLon = Math.min(minLon, lon);
				minLat = Math.min(minLat, lat);
				maxLon = Math.max(maxLon, lon);
				maxLat = Math.max(maxLat, lat);
			}

			if (minLon <= maxLon && minLat <= maxLat) {
				const boundsKey = `${minLon},${minLat},${maxLon},${maxLat}`;
				if (boundsKey !== _lastBoundsKey) {
					_lastBoundsKey = boundsKey;

					// If bounds represent effectively a single point, use easeTo with a sensible zoom
					const lonDelta = Math.abs(maxLon - minLon);
					const latDelta = Math.abs(maxLat - minLat);
					const isSinglePoint = lonDelta < 1e-6 && latDelta < 1e-6;

					try {
						if (isSinglePoint) {
							const center = [(minLon + maxLon) / 2, (minLat + maxLat) / 2];
							map.easeTo({ center, zoom: Math.max(zoom, effectiveFitMaxZoom), duration: 1000 });
						} else {
							const bounds: [[number, number], [number, number]] = [
								[minLon, minLat],
								[maxLon, maxLat]
							];
							// Use fitBounds to contain all points with padding and a max zoom
							if (typeof map.fitBounds === 'function') {
								map.fitBounds(bounds, {
									padding: fitPadding,
									maxZoom: effectiveFitMaxZoom,
									duration: 1000
								});
							} else {
								// Fallback: center and set zoom if fitBounds not available
								const center = [(minLon + maxLon) / 2, (minLat + maxLat) / 2];
								map.easeTo({ center, duration: 1000 });
							}
						}
					} catch (err) {
						// If something fails (map not ready), ignore — it will re-run when map is available.
						console.error('ClusterMap: fitBounds failed', err);
					}
				}
			}
		}
	});

	const marker_render = $derived(marker);
</script>

<FullMap
	bind:map
	{mapStyle}
	{basemapType}
	{mapClass}
	{showBasemapSelector}
	{showMapControls}
	{zoom}
	{geoJson}
	{sourceId}
	{clusterOptions}
	{getMarkerProps}
	on:clusterClick={handleClusterClick}
	on:markerClick={handleMarkerClick}
>
	{#snippet marker({ featureData, markerProps, markerLngLat, isActive, setActive })}
		{#if marker_render}{@render marker_render({
				featureData,
				markerProps,
				markerLngLat,
				isActive,
				setActive
			})}{:else if markerProps}
			<button
				type="button"
				class={`${markerBaseClass} ${markerClass(markerProps)}`.trim()}
				title={markerTitle(markerProps)}
				aria-label={markerLabel(markerProps)}
			>
				<span class="text-xs font-medium">{markerLabel(markerProps)}</span>
			</button>
		{/if}
	{/snippet}
</FullMap>

<style>
	:global(.mapboxgl-canvas) {
		border-radius: inherit;
	}
</style>
