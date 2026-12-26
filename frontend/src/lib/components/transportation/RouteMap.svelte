<!-- The two ends of a journey on a map, and the line between them. A tap offers a point for an end. -->
<script lang="ts">
	import { GeoJSON, LineLayer, Marker } from 'svelte-maplibre';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import { viewAround } from '#lib/map/places.js';
	import { routeLine, type LngLat } from '#lib/map/routeArc.js';
	import { pinOf, type Route } from '#lib/transportation.js';
	import CircleIcon from '~icons/mdi/circle-slice-8';
	import PinIcon from '~icons/mdi/map-marker';

	interface Props {
		route: Route;
		/** Where it opens without an end: around these points. */
		near?: LngLat[];
		basemapType?: string;
		mapClass: string;
		/** A card covers its left side on wide screens. */
		covered?: boolean;
		ontap: (lat: number, lng: number) => void;
	}

	let {
		route,
		near = [],
		basemapType = 'default',
		mapClass,
		covered = false,
		ontap
	}: Props = $props();

	const from = $derived(pinOf(route.from));
	const to = $derived(pinOf(route.to));
	const line = $derived(
		from && to ? routeLine([from.lng, from.lat], [to.lng, to.lat], route.type === 'plane') : null
	);
	// Across the date line the far end is drawn where the line arrives.
	const ends = $derived.by((): { side: 'from' | 'to'; at: LngLat }[] => [
		...(from ? [{ side: 'from' as const, at: [from.lng, from.lat] as LngLat }] : []),
		...(to
			? [
					{
						side: 'to' as const,
						at: (line?.geometry.coordinates.at(-1) as LngLat) ?? [to.lng, to.lat]
					}
				]
			: [])
	]);

	const bounds = $derived.by((): [LngLat, LngLat] | undefined => {
		if (!line) return undefined;
		const points = line.geometry.coordinates;
		const [lngs, lats] = [points.map((p) => p[0]), points.map((p) => p[1])];
		const [west, east] = [Math.min(...lngs), Math.max(...lngs)];
		const [south, north] = [Math.min(...lats), Math.max(...lats)];
		// Room for the pins, and for the card.
		const pad = Math.max(east - west, north - south, 0.01) * 0.2;
		const card =
			covered && window.matchMedia('(min-width: 640px)').matches
				? (east - west) * 0.6 + pad * 2
				: 0;
		return [
			[west - pad - card, Math.max(south - pad, -85)],
			[east + pad, Math.min(north + pad, 85)]
		];
	});
	const view = $derived(
		ends.length === 1
			? { center: ends[0].at, zoom: 11 }
			: (viewAround(near) ?? { center: [-20, 30] as LngLat, zoom: 1.5 })
	);
</script>

<FullMap
	{basemapType}
	{mapClass}
	center={bounds ? undefined : view.center}
	zoom={bounds ? undefined : view.zoom}
	{bounds}
	on:mapClick={(event) => ontap(event.detail.lngLat.lat, event.detail.lngLat.lng)}
>
	{#if line}
		<GeoJSON data={line}>
			<LineLayer
				id="route-sketch"
				layout={{ 'line-cap': 'round', 'line-join': 'round' }}
				paint={{
					'line-color': '#f59e0b',
					'line-width': 3,
					'line-opacity': 0.9,
					...(route.type === 'plane' ? {} : { 'line-dasharray': [2, 2] })
				}}
			/>
		</GeoJSON>
	{/if}
	{#each ends as { side, at } (side)}
		<Marker
			lngLat={at}
			class="grid h-9 w-9 place-items-center rounded-full border-2 border-white bg-primary shadow-lg"
		>
			{#if side === 'from'}
				<CircleIcon class="h-5 w-5 text-primary-content" />
			{:else}
				<PinIcon class="h-5 w-5 text-primary-content" />
			{/if}
		</Marker>
	{/each}
</FullMap>
