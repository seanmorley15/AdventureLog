<script lang="ts">
	import { onMount, type Snippet } from 'svelte';
	import { page } from '$app/state';
	import { replaceState } from '$app/navigation';
	import type { Collection } from '#lib/types.js';
	import { planPins, tripToday } from '#lib/collections/plan.js';
	import { CatalogFilters, catalogStateFromParams } from '#lib/collections/catalog.svelte.js';
	import CollectionMap from './CollectionMap.svelte';
	import TripDayPlanner from './TripDayPlanner.svelte';
	import type { LinkScope } from './LinkItemsModal.svelte';

	interface Props {
		collection: Collection;
		user: any;
		canModify?: boolean;
		readMode?: boolean;
		/** Folders show the catalog beside a clustered, auto-framed map. */
		folder?: boolean;
		onOpenLink?: (scope: LinkScope) => void;
		children?: Snippet<[CatalogFilters]>;
	}

	let {
		collection = $bindable(),
		user,
		canModify = false,
		readMode = false,
		folder = false,
		onOpenLink,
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

	let selectedDay = $state<number | null>(null);
	let highlightedDay = $state<number | null>(null);

	// "Visited" pins are your own visits; the rest of what is logged reads as logged.
	const currentUserUuid = $derived<string | null>(
		user?.uuid ??
			(collection.collaborators ?? []).find((person) => person.is_current_user)?.uuid ??
			null
	);
	const pins = $derived(planPins(collection, currentUserUuid, tripToday(collection.timezone)));

	function scrollToPin(type: string, objectId: string, dayIndex: number | null) {
		const ids = [
			`plan-${type}-${objectId}-day-${dayIndex ?? 'ideas'}`,
			`catalog-${type}-${objectId}`
		];
		for (const id of ids) {
			const el = document.getElementById(id);
			if (el) {
				el.scrollIntoView({ behavior: 'smooth', block: 'center' });
				return;
			}
		}
	}
</script>

<div class="relative h-full min-h-0 lg:grid lg:grid-cols-2 lg:gap-4">
	<div
		class="h-[42%] overflow-hidden rounded-box lg:col-start-2 lg:row-start-1 lg:h-full lg:min-h-0"
	>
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
			autoFit={folder}
			dayPicker={!children}
		/>
	</div>

	<div
		bind:this={paneEl}
		class="planner-pane absolute inset-x-0 bottom-0 top-[34%] z-10 overflow-x-hidden overflow-y-auto overscroll-contain rounded-t-3xl bg-base-100 px-2 pb-8 shadow-2xl lg:static lg:z-auto lg:col-start-1 lg:row-start-1 lg:h-full lg:min-h-0 lg:overflow-y-auto lg:rounded-none lg:bg-transparent lg:px-0 lg:pb-2 lg:shadow-none"
	>
		<div class="mx-auto mb-3 mt-2 h-1.5 w-12 rounded-full bg-base-300 lg:hidden"></div>
		{#if children}
			{@render children(catalogFilters)}
		{:else}
			<TripDayPlanner
				bind:collection
				{user}
				{canModify}
				{readMode}
				{selectedDay}
				onSelectDay={(day) => (selectedDay = selectedDay === day ? null : day)}
				onHighlightDay={(day) => (highlightedDay = day)}
				{onOpenLink}
			/>
		{/if}
	</div>
</div>

<style>
	.planner-pane {
		scrollbar-width: none;
	}
	.planner-pane::-webkit-scrollbar {
		display: none;
	}
</style>
