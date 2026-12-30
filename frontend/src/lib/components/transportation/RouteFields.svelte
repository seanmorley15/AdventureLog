<!-- From and To: each searched for, or just typed. -->
<script lang="ts">
	import { t } from 'svelte-i18n';
	import { currentPosition } from '#lib/map/currentPosition.js';
	import {
		emptyEnd,
		endAt,
		endHint,
		endQuery,
		pickedEnd,
		pinOf,
		type Route
	} from '#lib/transportation.js';
	import PlaceSearchField from '../shared/PlaceSearchField.svelte';
	import CircleIcon from '~icons/mdi/circle-slice-8';
	import PinIcon from '~icons/mdi/map-marker';
	import SwapIcon from '~icons/mdi/swap-vertical';

	interface Props {
		route: Route;
		/** The points of the trip, to look there first. */
		near?: [lng: number, lat: number][];
	}

	let { route = $bindable(), near = [] }: Props = $props();
	let locating: 'from' | 'to' | null = $state(null);

	async function place(
		side: 'from' | 'to',
		at: () => Promise<{ lat: number; lng: number } | null>
	) {
		locating = side;
		const point = await at();
		if (point) route[side] = await endAt(point.lat, point.lng);
		locating = null;
	}

	/** Puts a point of the map in the first end without a place, else moves where you arrive. */
	export function drop(lat: number, lng: number) {
		if (!locating) void place(pinOf(route.from) ? 'to' : 'from', async () => ({ lat, lng }));
	}
</script>

{#snippet end(side: 'from' | 'to')}
	<PlaceSearchField
		id="route-{side}"
		bind:value={route[side].name}
		label={$t(`transportation.${side}`)}
		prefix={$t(`transportation.${side}`)}
		placeholder={$t(endHint(route.type))}
		icon={side === 'from' ? CircleIcon : PinIcon}
		busy={locating === side}
		{near}
		query={(text) => endQuery(route.type, text)}
		onpick={(found, typed) => (route[side] = pickedEnd(route.type, typed, found))}
		onclear={() => (route[side] = emptyEnd())}
		onlocate={() => place(side, currentPosition)}
	/>
{/snippet}

<div class="flex items-center gap-2">
	<div class="min-w-0 flex-1 space-y-2">
		{@render end('from')}
		{@render end('to')}
	</div>
	<button
		type="button"
		class="btn btn-square btn-ghost"
		aria-label={$t('transportation.swap')}
		title={$t('transportation.swap')}
		onclick={() => ([route.from, route.to] = [route.to, route.from])}
	>
		<SwapIcon class="h-5 w-5" />
	</button>
</div>
