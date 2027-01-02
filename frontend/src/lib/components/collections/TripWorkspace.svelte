<script lang="ts">
	import { prefersReducedMotion } from 'svelte/motion';
	import { onMount, tick, untrack, type Snippet } from 'svelte';
	import { page } from '$app/state';
	import { replaceState } from '$app/navigation';
	import type { Collection } from '#lib/types.js';
	import {
		defaultPlanDay,
		indexedDays,
		initialPlanDay,
		pinCoversDay,
		planPins
	} from '#lib/collections/plan.js';
	import { CatalogFilters, catalogStateFromParams } from '#lib/collections/catalog.svelte.js';
	import MapSheet from '#lib/components/shared/MapSheet.svelte';
	import CollectionMap from './CollectionMap.svelte';
	import TripDayPlanner from './TripDayPlanner.svelte';
	import type { LinkScope } from './LinkItemsModal.svelte';

	interface Props {
		collection: Collection;
		user: any;
		canModify?: boolean;
		readMode?: boolean;
		/** Someone who can edit switches between editing and viewing the plan. */
		onReadMode?: (read: boolean) => void;
		/** Folders show the catalog beside a clustered, auto-framed map. */
		folder?: boolean;
		onOpenLink?: (scope: LinkScope) => void;
		/** The map saved a location whose ``trip_visit`` may be out of date. */
		onstale?: () => void;
		/** Its locations are still being read: one that is not here yet is not missing. */
		locationsPending?: boolean;
		children?: Snippet<[CatalogFilters, pickedItem: string | null]>;
	}

	let {
		collection = $bindable(),
		user,
		canModify = false,
		readMode = false,
		onReadMode,
		folder = false,
		onOpenLink,
		onstale,
		locationsPending = false,
		children
	}: Props = $props();

	const catalogFilters = new CatalogFilters();
	// Search and sort live in the URL so back-navigation and reloads keep them. The bar is
	// written with replaceState (shallow routing), so after Back `page.url` is the entry's
	// original URL without them; `location` is what the person sees.
	{
		const state = catalogStateFromParams(
			typeof window !== 'undefined' ? new URLSearchParams(location.search) : page.url.searchParams
		);
		catalogFilters.search = state.search;
		if (state.sort) catalogFilters.sort = state.sort;
	}

	let paneEl = $state<HTMLElement | null>(null);
	let mounted = $state(false);
	onMount(() => {
		mounted = true;
	});

	export function getScrollTop(): number {
		return paneEl?.scrollTop ?? 0;
	}

	/** The pane fills in after the collection renders, so retry for a few frames. */
	export function setScrollTop(top: number) {
		let frames = 0;
		const apply = () => {
			if (paneEl && paneEl.scrollHeight - paneEl.clientHeight >= top) {
				paneEl.scrollTop = top;
				return;
			}
			if (++frames < 30) requestAnimationFrame(apply);
			else if (paneEl) paneEl.scrollTop = top;
		};
		apply();
	}

	$effect(() => {
		if (!children || !mounted) return;
		const search = catalogFilters.search.trim();
		const sort = catalogFilters.sort;
		const timer = setTimeout(() => {
			// `page.url` never sees these shallow writes, so work from what the bar shows.
			const url = new URL(location.href);
			if (search) url.searchParams.set('q', search);
			else url.searchParams.delete('q');
			if (sort !== 'name-asc') url.searchParams.set('sort', sort);
			else url.searchParams.delete('sort');
			if (url.href === location.href) return;
			try {
				replaceState(url, page.state);
			} catch {
				// The router is not ready yet; the next change will retry.
			}
		}, 300);
		return () => clearTimeout(timer);
	});

	const pins = $derived(planPins(collection));

	// The map opens on the day a link names (?day= or ?date=), even when it holds nothing. With no
	// link it opens on today's day while the trip is on and today has pins, else on all days.
	function openingDay(): number | null {
		const linked = initialPlanDay(indexedDays(collection), page.url.searchParams, '');
		if (linked != null) return linked;
		const today = defaultPlanDay(collection);
		const todayHasPins = today != null && pins.some((pin) => pinCoversDay(pin, today));
		return todayHasPins ? today : null;
	}
	let selectedDay = $state<number | null>(untrack(() => (children ? null : openingDay())));
	let highlightedDay = $state<number | null>(null);

	let ideasOpen = $state(false);
	/** A folder on a phone: the map is over the list. */
	let showMap = $state(false);

	/** The item last picked on the map: a long list draws its card if it had not yet. */
	let pickedItem = $state<string | null>(null);

	async function scrollToPin(type: string, objectId: string, dayIndex: number | null) {
		showMap = false;
		pickedItem = objectId;
		await tick();
		if (dayIndex === null) {
			ideasOpen = true;
			await tick();
		}
		const ids = [
			`plan-${type}-${objectId}-day-${dayIndex ?? 'ideas'}`,
			`catalog-${type}-${objectId}`
		];
		for (const id of ids) {
			const el = document.getElementById(id);
			if (el) {
				el.scrollIntoView({
					behavior: prefersReducedMotion.current ? 'auto' : 'smooth',
					block: 'center'
				});
				return;
			}
		}
	}
</script>

<!-- During the trip the plan opens over the whole phone screen: what is next comes first. A folder
     is a list first, with a button for its map. -->
<MapSheet
	bind:scroller={paneEl}
	startFull={!children && collection.status === 'in_progress'}
	switchable={folder}
	bind:showMap
>
	{#snippet mapPane()}
		<CollectionMap
			bind:collection
			{user}
			canModify={canModify && !readMode}
			embedded
			mapClass="h-full w-full"
			planPins={pins}
			{selectedDay}
			{highlightedDay}
			onPinSelect={scrollToPin}
			filters={children ? catalogFilters : undefined}
			numberedPins={!children}
			pinStyleToggle={Boolean(children) && !folder}
			clusterEnabled={folder}
			clusterOptions={{ radius: 300, maxZoom: 8, minPoints: 2 }}
			autoFit
			dayPicker={!children}
			{onstale}
		/>
	{/snippet}

	{#if children}
		{@render children(catalogFilters, pickedItem)}
	{:else}
		<TripDayPlanner
			bind:collection
			{user}
			{canModify}
			{readMode}
			{onReadMode}
			{selectedDay}
			onSelectDay={(day) => (selectedDay = selectedDay === day ? null : day)}
			onHighlightDay={(day) => (highlightedDay = day)}
			{onOpenLink}
			{locationsPending}
			bind:ideasOpen
		/>
	{/if}
</MapSheet>
