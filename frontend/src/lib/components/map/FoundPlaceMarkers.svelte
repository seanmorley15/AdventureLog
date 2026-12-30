<!-- Where the places are that a search found, as long as its results are open. The map moves to show them: give it no `center` and `zoom` meanwhile, so that its own count again afterwards. -->
<script lang="ts">
	import { tick } from 'svelte';
	import { getMapContext, Marker } from 'svelte-maplibre';
	import { resultBounds } from '#lib/map/places.js';
	import type { PlaceSearchResult } from '#lib/types.js';
	import PinIcon from '~icons/mdi/map-marker';

	interface Props {
		places: PlaceSearchResult[];
		onpick: (place: PlaceSearchResult) => void;
	}

	let { places, onpick }: Props = $props();
	const { map } = $derived(getMapContext());
	const EDGE_PX = 48;

	/** How much of each side of the map is under what is marked `data-covers-map`, such as the results. */
	function coveredSides(container: HTMLElement) {
		const at = container.getBoundingClientRect();
		const sides = { left: 0, right: 0, top: 0, bottom: 0 };
		for (const element of document.querySelectorAll('[data-covers-map]')) {
			const over = element.getBoundingClientRect();
			const apart =
				over.right <= at.left ||
				over.left >= at.right ||
				over.bottom <= at.top ||
				over.top >= at.bottom;
			// The page behind a dialog covers nothing of its map.
			if (apart || element.closest('dialog') !== container.closest('dialog')) continue;
			// Leaving out the side it takes the least of.
			const [[side, pixels]] = (
				[
					['left', over.right - at.left, at.width],
					['right', at.right - over.left, at.width],
					['top', over.bottom - at.top, at.height],
					['bottom', at.bottom - over.top, at.height]
				] as const
			).toSorted((a, b) => a[1] / a[2] - b[1] / b[2]);
			sides[side] = Math.max(sides[side], pixels);
		}
		return sides;
	}

	async function showAll(bounds: NonNullable<ReturnType<typeof resultBounds>>) {
		// The list of results is part of what covers the map.
		await tick();
		if (!map) return;
		const container = map.getContainer();
		const { left, right, top, bottom } = coveredSides(container);
		// On a small map something must be left to show them in.
		const [x, y] = [container.clientWidth * 0.6, container.clientHeight * 0.6];
		const padding = {
			left: Math.min(left + EDGE_PX, x),
			right: Math.min(right + EDGE_PX, container.clientWidth * 0.3),
			top: Math.min(top + EDGE_PX, y),
			bottom: Math.min(bottom + EDGE_PX, container.clientHeight * 0.3)
		};
		// Marked, to tell it from the moves a person asks for.
		map.fitBounds(bounds, { padding, maxZoom: 14, duration: 600 }, { showsResults: true });
	}

	$effect(() => {
		const bounds = resultBounds(places);
		if (bounds) void showAll(bounds);
	});
</script>

{#each places as place (place.id)}
	<Marker lngLat={[place.lng, place.lat]} class="map-pin">
		<button
			type="button"
			class="map-pin-hit tooltip grid h-7 w-7 cursor-pointer place-items-center rounded-full border-2 border-base-100 bg-accent text-accent-content shadow-lg"
			data-tip={place.name}
			aria-label={place.name}
			onclick={() => onpick(place)}
		>
			<PinIcon class="h-4 w-4" />
		</button>
	</Marker>
{/each}
