<script lang="ts">
	import { run } from 'svelte/legacy';

	import { createEventDispatcher, onDestroy, type Snippet } from 'svelte';
	import { t } from 'svelte-i18n';
	import type { MapSearchMode, Pin, PlaceSearchResult } from '#lib/types.js';
	import { PlaceSearch } from '#lib/map/place-search.svelte.js';
	import SearchPlacesButton from '#lib/components/shared/SearchPlacesButton.svelte';
	import DiceIcon from '~icons/mdi/dice-5';
	import SearchIcon from '~icons/mdi/magnify';
	import ClearIcon from '~icons/mdi/close';
	import MapMarkerIcon from '~icons/mdi/map-marker';
	import PlaceIcon from '~icons/mdi/map-search';
	import NearbyIcon from '~icons/mdi/compass-outline';

	interface Props {
		mode?: MapSearchMode;
		query?: string;
		filteredPins?: Pin[];
		randomDisabled?: boolean;
		/** What to look for and how far, in place of the search field. */
		nearby: Snippet;
		/** Where the map is, to look for places there first. */
		area?: () => { lat: number; lng: number } | null;
		/** The places in the open results, to show them on the map. */
		onfound?: (places: PlaceSearchResult[]) => void;
	}

	let {
		mode = 'my',
		query = $bindable(''),
		filteredPins = [],
		randomDisabled = false,
		nearby,
		area = () => null,
		onfound
	}: Props = $props();

	const dispatch = createEventDispatcher<{
		modeChange: MapSearchMode;
		queryChange: string;
		selectPin: { pinId: string };
		selectPlace: { place: PlaceSearchResult };
		random: void;
	}>();

	const search = new PlaceSearch(() => area());
	let showDropdown = $state(false);

	const modes: {
		id: MapSearchMode;
		labelKey: string;
		icon: typeof MapMarkerIcon;
	}[] = [
		{ id: 'my', labelKey: 'map.search_mode_my', icon: MapMarkerIcon },
		{ id: 'places', labelKey: 'map.search_mode_places', icon: PlaceIcon },
		{ id: 'nearby', labelKey: 'map.search_mode_nearby', icon: NearbyIcon }
	];

	let myResults = $derived(
		mode === 'my' && query.trim()
			? filteredPins
					.filter((pin) => {
						const q = query.toLowerCase().trim();
						return (
							pin.name?.toLowerCase().includes(q) ||
							pin.category?.display_name?.toLowerCase().includes(q)
						);
					})
					.slice(0, 8)
			: []
	);

	run(() => {
		showDropdown = Boolean(
			(mode === 'my' && myResults.length > 0 && query.trim().length > 0) ||
			(mode === 'places' &&
				(search.waiting || search.searching || search.searched || search.results.length > 0))
		);
	});

	$effect(() => onfound?.(showDropdown && mode === 'places' ? search.results : []));

	function handleModeChange(newMode: MapSearchMode) {
		if (newMode === mode) return;
		search.reset();
		showDropdown = false;
		dispatch('modeChange', newMode);
	}

	function handleInput() {
		dispatch('queryChange', query);
		if (mode === 'places') search.type(query);
	}

	function clearQuery() {
		query = '';
		search.reset();
		dispatch('queryChange', '');
	}

	function selectPin(pin: Pin) {
		showDropdown = false;
		dispatch('selectPin', { pinId: pin.id });
	}

	export function selectPlace(place: PlaceSearchResult) {
		search.reset();
		showDropdown = false;
		query = place.name;
		dispatch('selectPlace', { place });
	}

	onDestroy(() => search.reset());
</script>

<div class="flex flex-col gap-1.5 sm:gap-2 w-full min-w-0">
	<div
		class="flex w-full min-w-0 gap-0.5 rounded-lg bg-base-200/60 p-0.5 sm:gap-1 sm:p-1"
		role="tablist"
		aria-label={$t('map.search_locations')}
	>
		{#each modes as m}
			<button
				type="button"
				role="tab"
				aria-selected={mode === m.id}
				class={[
					'btn btn-sm h-auto min-h-9 min-w-0 flex-auto gap-1.5 px-2 py-1 text-xs leading-tight sm:text-sm',
					mode === m.id ? 'btn-primary' : 'btn-ghost'
				]}
				onclick={() => handleModeChange(m.id)}
			>
				<m.icon class="hidden h-4 w-4 shrink-0 min-[420px]:block" />
				{$t(m.labelKey)}
			</button>
		{/each}
	</div>

	{#if mode === 'nearby'}
		{@render nearby()}
	{:else}
		<div class="relative w-full flex items-center gap-1.5">
			<div class="relative flex-1 min-w-0">
				<label
					class="input input-sm flex items-center gap-2 w-full min-w-0 bg-base-100/95 shadow-xs"
				>
					<SearchIcon class="h-4 w-4 opacity-70 shrink-0" />
					<input
						type="text"
						class="grow min-w-0"
						placeholder={mode === 'my'
							? $t('map.search_locations')
							: $t('map.search_places_placeholder')}
						bind:value={query}
						oninput={handleInput}
						onkeydown={(event) => {
							if (mode === 'places') search.enter(event, query);
						}}
						enterkeyhint="search"
						onfocus={() => {
							if (mode === 'places' && search.results.length) showDropdown = true;
						}}
					/>
					{#if search.searching}
						<span class="loading loading-spinner loading-xs shrink-0"></span>
					{/if}
					{#if query}
						<button
							type="button"
							class="btn btn-ghost btn-xs btn-circle shrink-0"
							onclick={clearQuery}
							aria-label={$t('map.clear_search')}
						>
							<ClearIcon class="w-4 h-4" />
						</button>
					{/if}
				</label>

				{#if showDropdown}
					<ul
						class="absolute top-full start-0 end-0 z-50 mt-1 menu w-full flex-nowrap bg-base-100 rounded-box shadow-xl border border-base-300 scrollbar-slim max-h-64 overflow-y-auto p-1 [&>li]:w-full"
						role="listbox"
						data-covers-map
					>
						{#if mode === 'my'}
							{#each myResults as pin (pin.id)}
								<li>
									<button type="button" onclick={() => selectPin(pin)}>
										<span class="truncate">{pin.name}</span>
										{#if pin.category?.icon}
											<span class="badge badge-ghost badge-xs">{pin.category.icon}</span>
										{/if}
									</button>
								</li>
							{/each}
						{:else if mode === 'places'}
							{#if search.waiting}
								<li><SearchPlacesButton {search} /></li>
							{/if}
							{#if search.searching && search.results.length === 0}
								<li class="px-3 py-2 text-sm text-base-content/70">
									{$t('map.searching')}
								</li>
							{:else if search.error}
								<li class="px-3 py-2 text-sm text-error">{search.error}</li>
							{:else if search.searched && search.results.length === 0}
								<li class="px-3 py-2 text-sm text-base-content/70">{$t('map.no_results')}</li>
							{/if}
							{#each search.results as place (place.id)}
								<li>
									<button type="button" onclick={() => selectPlace(place)}>
										<div class="flex flex-col items-start min-w-0">
											<span class="font-medium truncate w-full">{place.name}</span>
											<span class="text-xs text-base-content/70 truncate w-full"
												>{place.location}</span
											>
										</div>
									</button>
								</li>
							{/each}
						{/if}
					</ul>
				{/if}
			</div>
			{#if mode === 'my'}
				<button
					type="button"
					class="tooltip tooltip-left btn btn-square btn-sm shrink-0"
					data-tip={$t('map.random_location')}
					aria-label={$t('map.random_location')}
					disabled={randomDisabled}
					onclick={() => dispatch('random')}
				>
					<DiceIcon class="h-5 w-5 text-primary" />
				</button>
			{/if}
		</div>
	{/if}
</div>
