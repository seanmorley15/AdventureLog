<!-- A search box for a place, with what it finds listed below. The text stays with the parent. -->
<script lang="ts">
	import { onDestroy, type Component, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import { MIN_PLACE_QUERY, PlaceSearch } from '#lib/map/place-search.svelte.js';
	import { providerLabel, searchArea, viewAround } from '#lib/map/places.js';
	import SearchPlacesButton from './SearchPlacesButton.svelte';
	import type { PlaceSearchResult } from '#lib/types.js';
	import SearchIcon from '~icons/mdi/magnify';
	import ClearIcon from '~icons/mdi/close';
	import LocateIcon from '~icons/mdi/crosshairs-gps';
	import PinIcon from '~icons/mdi/map-marker';
	import StarIcon from '~icons/mdi/star';

	interface Props {
		id: string;
		value: string;
		label: string;
		/** Shown in the box, before the text: "From". */
		prefix?: string;
		placeholder?: string;
		icon?: Component<any>;
		/** Where to look first: the points of the trip. */
		near?: [lng: number, lat: number][];
		/** Work is under way on what was picked. */
		busy?: boolean;
		/** What to search for, given the text. */
		query?: (text: string) => string;
		onpick: (place: PlaceSearchResult, typed: string) => void;
		onclear: () => void;
		/** The places in the results, to show them on a map beside the box. */
		onfound?: (places: PlaceSearchResult[]) => void;
		/** Offers the current location while the box is empty. */
		onlocate?: () => void;
		/** Below the box as long as nothing is found. */
		empty?: Snippet;
	}

	let {
		id,
		value = $bindable(),
		label,
		prefix,
		placeholder,
		near = [],
		icon: Icon = SearchIcon,
		busy = false,
		query = (text) => text,
		onpick,
		onclear,
		onfound,
		onlocate,
		empty
	}: Props = $props();

	const search = new PlaceSearch(() => searchArea(viewAround(near)));
	// What was typed is long enough, not what is made of it ("J Airport").
	const wanted = $derived(value.trim().length < MIN_PLACE_QUERY ? '' : query(value.trim()));
	const provider = $derived(providerLabel(search.provider));

	$effect(() => {
		onfound?.(search.results);
		// The box may go away once something is picked.
		return () => onfound?.([]);
	});

	export function pick(place: PlaceSearchResult) {
		search.reset();
		onpick(place, value);
	}

	export function close() {
		search.reset();
	}

	// Moving on to another field keeps the text as typed. On the map are the results themselves.
	function handleFocusOut(event: FocusEvent) {
		const next = event.relatedTarget as Element | null;
		if (!next || next.closest('.maplibregl-map')) return;
		if (!(event.currentTarget as HTMLElement).contains(next)) close();
	}

	onDestroy(() => search.reset());
</script>

<div onfocusout={handleFocusOut}>
	<label class="input h-12 w-full">
		<Icon class="h-5 w-5 shrink-0 {prefix ? 'text-primary' : 'text-base-content/70'}" />
		{#if prefix}<span class="shrink-0 text-sm text-base-content/70">{prefix}</span>{/if}
		<input
			type="text"
			{id}
			bind:value
			oninput={() => search.type(wanted)}
			onkeydown={(event) => search.enter(event, wanted)}
			enterkeyhint="search"
			autocomplete="off"
			maxlength="200"
			aria-label={label}
			{placeholder}
			class="min-w-0"
		/>
		{#if search.searching || busy}
			<span class="loading loading-spinner loading-sm shrink-0"></span>
		{:else if value}
			<button
				type="button"
				class="btn btn-ghost btn-square btn-xs"
				aria-label={$t('adventures.clear')}
				onclick={() => {
					search.reset();
					onclear();
				}}
			>
				<ClearIcon class="h-4 w-4" />
			</button>
		{:else if onlocate}
			<button
				type="button"
				class="btn btn-ghost btn-square btn-xs text-primary"
				aria-label={$t('adventures.use_current_location')}
				title={$t('adventures.use_current_location')}
				onclick={onlocate}
			>
				<LocateIcon class="h-4 w-4" />
			</button>
		{/if}
	</label>

	{#if search.waiting}
		<div class="mt-2"><SearchPlacesButton {search} /></div>
	{/if}
	{#if search.error}
		<p class="mt-2 text-sm text-error" role="alert">{search.error}</p>
	{/if}
	{#if search.results.length > 0}
		<ul class="mt-2 max-h-72 divide-y divide-base-300/60 overflow-y-auto sm:max-h-80">
			{#each search.results as result, index (index)}
				<li>
					<button
						type="button"
						class="flex w-full items-start gap-3 rounded-field px-2 py-2.5 text-start hover:bg-base-200"
						onclick={() => pick(result)}
					>
						<PinIcon class="mt-0.5 h-5 w-5 shrink-0 text-primary" />
						<span class="min-w-0 flex-1">
							<span class="block text-sm font-semibold wrap-anywhere">{result.name}</span>
							<span class="block text-xs text-base-content/70 wrap-anywhere">{result.location}</span
							>
						</span>
						{#if result.rating}
							<span class="flex shrink-0 items-center gap-1 text-xs">
								<StarIcon class="h-3.5 w-3.5 text-warning" />{result.rating}
							</span>
						{/if}
					</button>
				</li>
			{/each}
		</ul>
		{#if provider}<p class="mt-2 text-xs text-base-content/70">{provider}</p>{/if}
	{:else if search.searched && !search.error}
		<p class="mt-2 text-sm text-base-content/70" role="status">{$t('map.no_results')}</p>
	{:else if !search.waiting && !search.error}
		{@render empty?.()}
	{/if}
</div>
