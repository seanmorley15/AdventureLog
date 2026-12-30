<!--
	Where something is, in an editor: its address, typed or found. The search and map open on request, or
	by themselves when only the point is known.
-->
<script lang="ts">
	import { onMount, untrack } from 'svelte';
	import { t } from 'svelte-i18n';
	import { Marker } from 'svelte-maplibre';
	import FullMap from '#lib/components/map/FullMap.svelte';
	import { currentPosition } from '#lib/map/currentPosition.js';
	import {
		exactAddress,
		fetchFormattedLocation,
		nameAtPoint,
		viewAround
	} from '#lib/map/places.js';
	import type { PlaceSearchResult } from '#lib/types.js';
	import ClearIcon from '~icons/mdi/close';
	import MapIcon from '~icons/mdi/map-search-outline';
	import PinIcon from '~icons/mdi/map-marker';
	import FoundPlaceMarkers from '../map/FoundPlaceMarkers.svelte';
	import PlaceSearchField from './PlaceSearchField.svelte';

	interface Props {
		label: string;
		placeholder: string;
		address: string;
		/** Named after what is found, until it gets a name of its own. */
		name: string;
		latitude: number | null;
		longitude: number | null;
		/** The name so far came from a search as well. */
		nameWasFound?: boolean;
		/** Keep the street address of what is picked, not just its area. */
		exact?: boolean;
		/** What was picked is still being looked up. */
		locating: boolean;
		basemapType?: string;
		/** Where the map opens without a point: around these. */
		near?: [lng: number, lat: number][];
		/** The address of the point it opened with has been filled in: not an edit. */
		onFilled?: () => void;
		/**
		 * Another place was picked: what is known there, if anything. `onOpen`: the field looked up
		 * the point it opened with, nobody picked it. Saving waits for what it returns.
		 */
		onPicked?: (place: PlaceSearchResult | undefined, onOpen: boolean) => void | Promise<void>;
	}

	let {
		label,
		placeholder,
		address = $bindable(),
		name = $bindable(),
		latitude = $bindable(),
		longitude = $bindable(),
		nameWasFound = false,
		exact = false,
		locating = $bindable(),
		basemapType = 'default',
		near = [],
		onFilled,
		onPicked
	}: Props = $props();

	const uid = $props.id();
	const pin = $derived(
		latitude !== null && longitude !== null
			? { lat: Number(latitude), lng: Number(longitude) }
			: null
	);
	const view = $derived(
		pin
			? { center: [pin.lng, pin.lat] as [number, number], zoom: 14 }
			: (viewAround(near) ?? { center: [-20, 30] as [number, number], zoom: 1.5 })
	);

	const onlyPoint = untrack(() => Boolean(pin && !address.trim()));
	let open = $state(onlyPoint);
	let query = $state('');
	let foundName = untrack(() => (nameWasFound ? name : ''));
	// Only the latest pick may fill the fields.
	let latest = 0;
	let searchField: PlaceSearchField | undefined = $state();
	let foundPlaces: PlaceSearchResult[] = $state.raw([]);

	async function choose(lat: number, lng: number, found?: PlaceSearchResult, onOpen = false) {
		const mine = ++latest;
		searchField?.close();
		locating = true;
		[latitude, longitude] = [lat, lng];
		const here = await fetchFormattedLocation(lat, lng);
		if (mine !== latest) return;

		const area = here?.display_name?.trim() ?? '';
		address =
			(exact ? exactAddress(found?.location || here?.address, area) : area || found?.location) ||
			`${lat.toFixed(4)}, ${lng.toFixed(4)}`;
		const next = found?.name || nameAtPoint(here, lat, lng);
		if (!name.trim() || name === foundName) name = foundName = next;
		query = '';
		try {
			await onPicked?.(found ?? here?.place, onOpen);
		} finally {
			if (mine === latest) locating = false;
		}
	}

	async function locate() {
		const here = await currentPosition();
		if (here) await choose(here.lat, here.lng);
	}

	function clear() {
		latest++;
		locating = false;
		[address, latitude, longitude] = ['', null, null];
	}

	onMount(() => {
		if (onlyPoint && pin) void choose(pin.lat, pin.lng, undefined, true).then(onFilled);
	});
</script>

<div class="rounded-box border border-base-300 bg-base-100 p-4 shadow-sm sm:p-5">
	<label class="field-label" for="address">{label}</label>
	<div class="flex flex-wrap items-center gap-2">
		<label class="input h-12 w-full min-w-0 sm:w-auto sm:flex-1">
			<PinIcon class="h-5 w-5 shrink-0 text-primary" />
			<input
				type="text"
				id="address"
				bind:value={address}
				maxlength="200"
				class="min-w-0"
				{placeholder}
			/>
			{#if locating}
				<span class="loading loading-spinner loading-sm shrink-0"></span>
			{:else if address || pin}
				<button
					type="button"
					class="btn btn-ghost btn-square btn-xs"
					aria-label={$t('adventures.clear')}
					onclick={clear}
				>
					<ClearIcon class="h-4 w-4" />
				</button>
			{/if}
		</label>
		<button
			type="button"
			class="btn btn-outline h-12 max-sm:w-full"
			aria-expanded={open}
			onclick={() => (open = !open)}
		>
			<MapIcon class="h-5 w-5" />
			{open ? $t('lodging.hide_map') : $t('lodging.find_on_map')}
		</button>
	</div>
	{#if open}
		<div class="mt-4 grid gap-4 border-t border-base-300 pt-4 lg:grid-cols-[20rem_1fr]">
			<div>
				<PlaceSearchField
					bind:this={searchField}
					onfound={(places) => (foundPlaces = places)}
					id="{uid}-search"
					bind:value={query}
					label={$t('adventures.search_location')}
					placeholder={$t('place_search.location_placeholder')}
					onpick={(place) => choose(place.lat, place.lng, place)}
					onclear={() => (query = '')}
					onlocate={locate}
					{near}
				/>
				<p class="mt-2 text-sm text-base-content/70">{$t('place_search.hint')}</p>
			</div>
			<FullMap
				{basemapType}
				mapClass="h-80 w-full rounded-field"
				center={foundPlaces.length ? undefined : view.center}
				zoom={foundPlaces.length ? undefined : view.zoom}
				on:mapClick={(event) => choose(event.detail.lngLat.lat, event.detail.lngLat.lng)}
			>
				<FoundPlaceMarkers places={foundPlaces} onpick={(place) => searchField?.pick(place)} />
				{#if pin}
					<Marker
						lngLat={[pin.lng, pin.lat]}
						class="grid h-9 w-9 place-items-center rounded-full border-2 border-white bg-primary shadow-lg"
					>
						<PinIcon class="h-5 w-5 text-primary-content" />
					</Marker>
				{/if}
			</FullMap>
		</div>
	{/if}
</div>
