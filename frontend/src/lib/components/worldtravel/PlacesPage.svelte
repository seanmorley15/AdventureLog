<!-- The regions of a country, or the cities of a region: the same page, with a tick on each row. -->
<script lang="ts">
	import type { Component } from 'svelte';
	import { SvelteSet } from 'svelte/reactivity';
	import { goto } from '$app/navigation';
	import { t } from 'svelte-i18n';
	import { normalizeBasemapType } from '#lib';
	import { addToast } from '#lib/toasts.js';
	import { localName, matchesName, toPoints, toastVisitFailure } from '#lib/worldtravel.js';
	import type { City, Location, Region, User } from '#lib/types.js';
	import ClusterMap from '#lib/components/ClusterMap.svelte';
	import LocationCard from '#lib/components/cards/LocationCard.svelte';
	import EmptyState from '#lib/components/shared/EmptyState.svelte';
	import ListPage from '#lib/components/shared/ListPage.svelte';
	import ListControls from './ListControls.svelte';
	import ShowMore, { ROWS } from '#lib/components/shared/ShowMore.svelte';
	import Check from '~icons/mdi/check-circle';
	import ChevronRight from '~icons/mdi/chevron-right';
	import Circle from '~icons/mdi/circle-outline';
	import Info from '~icons/mdi/information-outline';
	import Map from '~icons/mdi/map';
	import MapMarker from '~icons/mdi/map-marker';

	interface Props {
		kind: 'region' | 'city';
		places: (Region | City)[];
		/** The ids of those already visited. */
		visitedIds: string[];
		title: string;
		/** The title in the place's own language, when it differs. */
		localTitle: string | null;
		trail: { label: string; href: string }[];
		icon: Component<any>;
		image?: string | null;
		description?: string | null;
		user: User | null;
		locations: Location[];
		locationsCount: number;
		/** All of your locations here. */
		locationsHref: string;
	}

	let {
		kind,
		places,
		visitedIds,
		title,
		localTitle,
		trail,
		icon,
		image,
		description,
		user,
		locations,
		locationsCount,
		locationsHref
	}: Props = $props();

	const words = $derived(
		kind === 'region'
			? {
					count: 'worldtravel.n_regions',
					search: 'worldtravel.search_regions',
					none: 'worldtravel.no_regions_found',
					completed: 'worldtravel.country_completed'
				}
			: {
					count: 'worldtravel.n_cities',
					search: 'worldtravel.search_cities',
					none: 'worldtravel.no_cities_found',
					completed: 'worldtravel.region_completed'
				}
	);
	const api = $derived(kind === 'region' ? '/api/visited-regions/' : '/api/visited-cities/');

	let query = $state('');
	let tab = $state('all');
	let limit = $state(ROWS);
	let showMap = $state(false);

	// Changed here as rows are ticked, until the page's data is loaded again.
	let visited = $derived(new Set(visitedIds));
	const saving = new SvelteSet<string>();

	// Visited first, as it was when the page opened: a row stays put when it is ticked.
	const ordered = $derived.by(() => {
		const before = new Set(visitedIds);
		return [
			...places.filter((place) => before.has(place.id)),
			...places.filter((place) => !before.has(place.id))
		];
	});
	const shown = $derived(
		ordered.filter(
			(place) =>
				(tab === 'all' || visited.has(place.id) === (tab === 'visited')) &&
				(!query.trim() || matchesName(query.trim(), place.name, nativeName(place)))
		)
	);
	const visitedCount = $derived(places.filter((place) => visited.has(place.id)).length);

	// Another search or tab starts at the top again.
	$effect(() => {
		void [query, tab];
		limit = ROWS;
	});

	const points = $derived(
		toPoints(places, (place) => ({
			id: place.id,
			name: place.name,
			visitStatus: visited.has(place.id) ? 'visited' : 'not_visited'
		}))
	);

	function nativeName(place: Region | City) {
		return 'native_name' in place ? place.native_name : null;
	}

	/** The page a row opens. A region that is also a country of its own opens that country. */
	function hrefOf(place: Region | City): string | null {
		if (!('num_cities' in place)) return null;
		if (place.territory_country_code) return `/worldtravel/${place.territory_country_code}`;
		return place.num_cities > 0 ? `/worldtravel/${place.id.split('-')[0]}/${place.id}` : null;
	}

	/** Whether visits are marked on another country's page instead of here. */
	function isTerritory(place: Region | City): boolean {
		return 'territory_country_code' in place && Boolean(place.territory_country_code);
	}

	async function toggle(place: Region | City) {
		const href = hrefOf(place);
		if (isTerritory(place) && href) return goto(href);
		if (saving.has(place.id)) return;
		const marking = !visited.has(place.id);
		const failed = `${$t(marking ? 'worldtravel.failed_to_mark_visit' : 'worldtravel.failed_to_remove_visit')} ${place.name}`;
		saving.add(place.id);
		try {
			const res = marking
				? await fetch(api, {
						method: 'POST',
						headers: { 'Content-Type': 'application/json' },
						body: JSON.stringify({ [kind]: place.id })
					})
				: await fetch(`${api}${place.id}/`, { method: 'DELETE' });
			if (!res.ok) return await toastVisitFailure(res, failed, $t);
			const next = new Set(visited);
			if (marking) next.add(place.id);
			else next.delete(place.id);
			visited = next;
			addToast(
				marking ? 'success' : 'info',
				`${$t('worldtravel.visit_to')} ${place.name} ${$t(marking ? 'worldtravel.marked_visited' : 'worldtravel.removed')}`
			);
		} catch {
			addToast('error', failed);
		} finally {
			saving.delete(place.id);
		}
	}

	function clearFilters() {
		query = '';
		tab = 'all';
	}
</script>

{#snippet tick(place: Region | City)}
	{#if saving.has(place.id)}
		<span class="loading loading-spinner h-5 w-5 shrink-0"></span>
	{:else if visited.has(place.id)}
		<Check class="h-6 w-6 shrink-0 text-success" />
	{:else}
		<Circle class="h-6 w-6 shrink-0 text-base-content/50" />
	{/if}
{/snippet}

{#snippet name(place: Region | City)}
	{@const local = localName(place.name, nativeName(place))}
	<span class="min-w-0 flex-1 wrap-anywhere">
		<span class="font-semibold">{place.name}</span>
		{#if local}<span class="text-sm text-base-content/70">{local}</span>{/if}
	</span>
{/snippet}

<ListPage
	{title}
	{trail}
	{icon}
	{image}
	subtitle={[$t(words.count, { values: { count: places.length } }), localTitle]
		.filter(Boolean)
		.join(' · ')}
	stats={[
		{ label: $t('adventures.visited'), value: visitedCount, icon: Check, tone: 'text-success' },
		{
			label: $t('worldtravel.remaining'),
			value: places.length - visitedCount,
			icon: MapMarker,
			tone: 'text-base-content/60'
		}
	]}
	resultCount={shown.length}
	onClearFilters={clearFilters}
>
	{#snippet actions()}
		{#if points.features.length > 0}
			<button
				type="button"
				class={['btn btn-sm max-sm:px-2.5', showMap ? 'btn-primary' : 'btn-outline bg-base-100']}
				aria-label={showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
				aria-pressed={showMap}
				onclick={() => (showMap = !showMap)}
			>
				<Map class="h-5 w-5" />
				<span class="max-sm:hidden">
					{showMap ? $t('worldtravel.hide_map') : $t('worldtravel.show_map')}
				</span>
			</button>
		{/if}
	{/snippet}

	{#snippet controls()}
		<ListControls
			tabs={[
				{ id: 'all', label: $t('adventures.all') },
				{ id: 'visited', label: $t('adventures.visited') },
				{ id: 'not-visited', label: $t('adventures.not_visited') }
			]}
			bind:tab
			bind:query
			placeholder={$t(words.search)}
		/>
	{/snippet}

	<div class="space-y-4">
		{#if places.length > 0 && visitedCount === places.length}
			<p class="flex items-center gap-2 font-semibold text-success">
				<Check class="h-5 w-5" />
				{$t(words.completed)}!
			</p>
		{/if}

		{#if description}
			<details>
				<summary
					class="flex w-fit cursor-pointer list-none items-center gap-2 text-sm text-base-content/70 hover:text-primary"
				>
					<Info class="h-4 w-4" />
					{$t('worldtravel.about_name', { values: { name: title } })}
				</summary>
				<p class="mt-2 max-w-prose text-sm leading-relaxed text-base-content/80">{description}</p>
			</details>
		{/if}

		{#if showMap}
			<div class="overflow-hidden rounded-box border border-base-300 bg-base-100 shadow-sm">
				<ClusterMap
					geoJson={points}
					sourceId="worldtravel-{kind}"
					clusterOptions={{ radius: 900, maxZoom: kind === 'region' ? 8 : 12, minPoints: 2 }}
					basemapType={normalizeBasemapType(user?.map_style)}
					mapClass="h-[min(28rem,60dvh)] w-full"
					fitLevel={kind}
					on:markerSelect={(event) => {
						const place = places.find(({ id }) => id === event.detail.markerProps?.id);
						if (place) toggle(place);
					}}
				/>
			</div>
		{/if}

		{#if shown.length === 0}
			<EmptyState {icon} title={$t(words.none)}>
				<button class="btn btn-primary" onclick={clearFilters}>
					{$t('worldtravel.clear_filters')}
				</button>
			</EmptyState>
		{:else}
			<div>
				<ul
					class="grid gap-x-4 overflow-hidden rounded-box border border-base-300 bg-base-100 px-1 shadow-sm sm:px-3 lg:grid-cols-2 2xl:grid-cols-3"
				>
					{#each shown.slice(0, limit) as place (place.id)}
						{@const href = hrefOf(place)}
						{@const label = $t(
							visited.has(place.id)
								? 'worldtravel.mark_as_not_visited'
								: 'worldtravel.mark_as_visited',
							{ values: { name: place.name } }
						)}
						<li class="-mb-px flex min-h-13 items-stretch border-b border-base-300/70 py-0.5">
							{#if href}
								{#if isTerritory(place)}
									<!-- Its visits are marked on its own page, which the row opens. -->
									<span class="grid w-12 shrink-0 place-items-center">{@render tick(place)}</span>
								{:else}
									<button
										type="button"
										class="grid w-12 shrink-0 cursor-pointer place-items-center rounded-field hover:bg-base-200"
										title={label}
										aria-label={label}
										aria-busy={saving.has(place.id)}
										onclick={() => toggle(place)}
									>
										{@render tick(place)}
									</button>
								{/if}
								<a
									{href}
									class="group flex min-w-0 flex-1 items-center gap-3 rounded-field px-2 py-2 hover:bg-base-200"
								>
									{@render name(place)}
									{#if 'num_cities' in place && place.num_cities > 0}
										<span class="shrink-0 text-sm text-base-content/70 tabular-nums">
											{$t('worldtravel.n_cities', { values: { count: place.num_cities } })}
										</span>
									{/if}
									<ChevronRight
										class="h-5 w-5 shrink-0 text-base-content/50 group-hover:text-primary rtl:rotate-180"
									/>
								</a>
							{:else}
								<button
									type="button"
									class="flex min-w-0 flex-1 cursor-pointer items-center rounded-field text-start hover:bg-base-200"
									title={label}
									aria-label={label}
									aria-busy={saving.has(place.id)}
									onclick={() => toggle(place)}
								>
									<span class="grid w-12 shrink-0 place-items-center">{@render tick(place)}</span>
									<span class="flex min-w-0 flex-1 px-2 py-2">{@render name(place)}</span>
								</button>
							{/if}
						</li>
					{/each}
				</ul>
				<ShowMore bind:limit total={shown.length} />
			</div>
		{/if}

		{#if locations.length > 0}
			<section class="pt-6">
				<h2 class="mb-4 text-xl font-bold">{$t('worldtravel.your_locations_here')}</h2>
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6 xl:grid-cols-3">
					{#each locations.slice(0, 6) as location, index (location.id)}
						<div class={['grid', index >= 3 && 'max-sm:hidden']}>
							<LocationCard {user} adventure={location} readOnly />
						</div>
					{/each}
				</div>
				{#if locationsCount > 3}
					<a
						class={['btn btn-ghost btn-sm mt-4', locationsCount <= 6 && 'sm:hidden']}
						href={locationsHref}
					>
						{$t('worldtravel.see_all_locations', { values: { count: locationsCount } })}
					</a>
				{/if}
			</section>
		{/if}
	</div>
</ListPage>
